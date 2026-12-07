use super::onboarding::{Desktop, OnboardingError, catalog_target, read_project};
use crate::integrations::{
    execution::{
        ExecutionProcess, ExecutionStatus as QueryStatus, ResultEvidence, TaskOutcome,
        running_since, terminal_reports,
    },
    project_path::ProjectPath,
    skill::{self, RunState, SkillActivity},
};
use crate::storage::{
    atomic::{Revision, Storage, StorageError, Transaction},
    documents::{Catalog, CatalogState, Document, Mode, RepositoryIdentity},
    execution_documents::{
        EXECUTION_STATE_FILENAME, ExecutionLock, ExecutionState, ExecutionStateLock,
        ExecutionStatus,
    },
    root::StorageRoot,
};
use std::{
    ffi::OsString,
    fs,
    path::{Path, PathBuf},
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

const LOCK_FILE: &str = "execution.lock";

#[derive(Debug)]
pub enum StartError {
    Active(ActiveExecution),
    Unverified,
    Preparation(OnboardingError),
    Spawn,
    Storage(StorageError),
}

#[derive(Debug, serde::Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ExecutionStarted {
    pub run_id: String,
    pub pid: u32,
}

#[derive(Debug, PartialEq, Eq, serde::Serialize)]
pub enum StopOutcome {
    TaskInterrupted,
    PauseInterrupted,
    Unverified,
}

#[derive(Debug, serde::Serialize)]
pub struct StopResult {
    pub verified: bool,
    pub outcome: StopOutcome,
    pub details: Option<String>,
}

#[derive(Debug, serde::Serialize)]
pub struct ResumeResult {
    pub verified: bool,
}

pub(super) struct ExecutionInvocation {
    executable: PathBuf,
    project_path: PathBuf,
    identity: RepositoryIdentity,
    args: Vec<OsString>,
    run_id: String,
    interrupted: Option<StopReport>,
}

impl From<StopOutcome> for StopResult {
    fn from(outcome: StopOutcome) -> Self {
        Self {
            verified: outcome != StopOutcome::Unverified,
            outcome,
            details: None,
        }
    }
}

impl Desktop {
    pub fn start_execution(
        &self,
        project_id: &str,
        preparation_id: &str,
    ) -> Result<ExecutionStarted, StartError> {
        let transaction = self.transaction().map_err(StartError::Preparation)?;
        check_slot(&transaction, running_since)?;
        let now = OffsetDateTime::now_utc();
        let (prepared, project_path) = self
            .confirm_execution_preparation(&transaction, project_id, preparation_id, now)
            .map_err(StartError::Preparation)?;
        let project = read_project(&transaction, project_id).map_err(StartError::Preparation)?;
        let mut args = vec![
            "run".into(),
            "--project".into(),
            project_path.clone().into(),
        ];
        for option in prepared.forwarded_summary {
            args.push(option.flag.into());
            if option.name != "auto_calibration" {
                args.push(option.value.into());
            }
        }
        args.extend(prepared.task_source_args.into_iter().map(OsString::from));
        let invocation = ExecutionInvocation {
            executable: prepared.executable.ok_or(StartError::Spawn)?,
            project_path,
            identity: project.identity,
            args,
            run_id: uuid::Uuid::new_v4().to_string(),
            interrupted: None,
        };
        let mut invocations = self
            .execution_invocations
            .lock()
            .map_err(|_| StartError::Unverified)?;
        let lock = self.launch_execution(&transaction, project_id, &invocation)?;
        invocations.insert(project_id.to_owned(), invocation);
        publish_active(&transaction, &lock)?;
        Ok(ExecutionStarted {
            run_id: lock.run_id,
            pid: lock.cli_pid.ok_or(StartError::Unverified)?,
        })
    }

    fn launch_execution(
        &self,
        transaction: &Transaction<'_>,
        project_id: &str,
        invocation: &ExecutionInvocation,
    ) -> Result<ExecutionLock, StartError> {
        let mut command = Command::new(&invocation.executable);
        command
            .current_dir(&invocation.project_path)
            .args(&invocation.args)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());

        let mut process_slot = self
            .execution_process
            .lock()
            .map_err(|_| StartError::Unverified)?;
        let mut lock = ExecutionLock::new(
            std::process::id(),
            project_id.to_owned(),
            invocation.run_id.clone(),
            OffsetDateTime::now_utc()
                .format(&Rfc3339)
                .map_err(|_| StartError::Unverified)?,
        );
        let path = Path::new(LOCK_FILE);
        let pending = lock.encode().map_err(StorageError::from)?;
        transaction.preserve(path, &pending)?;
        let launch = || {
            let process = ExecutionProcess::spawn(command).map_err(|_| StartError::Spawn)?;
            lock.cli_pid = Some(process.id());
            lock.cli_started_at = Some(running_since(process.id()).ok_or(StartError::Unverified)?);
            let bytes = lock.encode().map_err(StorageError::from)?;
            publish_index(transaction, path, Some(Revision::of(&pending)), &bytes)?;
            Ok::<_, StartError>(process)
        };
        let process = match launch() {
            Ok(process) => process,
            Err(error) => {
                transaction.remove(path)?;
                return Err(error);
            }
        };
        *process_slot = Some(process);
        Ok(lock)
    }

    pub fn stop_execution(
        &self,
        project_id: &str,
        timeout: Duration,
    ) -> Result<StopResult, OnboardingError> {
        let unverified = || Ok(StopOutcome::Unverified.into());
        let transaction = self.transaction()?;
        let Some(lock) = transaction
            .read(Path::new(LOCK_FILE))?
            .and_then(|bytes| ExecutionLock::decode(&bytes).ok())
            .filter(|lock| lock.project_id == project_id && lock.app_pid == std::process::id())
        else {
            return unverified();
        };
        let project = read_project(&transaction, project_id)?;
        let Ok(mut slot) = self.execution_process.try_lock() else {
            return unverified();
        };
        drop(transaction);
        let Some(process) = slot
            .as_mut()
            .filter(|process| Some(process.id()) == lock.cli_pid)
        else {
            return unverified();
        };
        if process.request_interrupt().is_err()
            || !matches!(process.wait_timeout(timeout), Ok(Some(130)))
        {
            return unverified();
        }
        let Ok(path) = ProjectPath::inspect(&project.path) else {
            return unverified();
        };
        if !path.matches(&project.identity) {
            return unverified();
        }
        let Some(report) = StopReport::read(path.path(), &lock) else {
            return unverified();
        };
        let Some(outcome) = report.stop_outcome() else {
            return unverified();
        };
        let mut state = ExecutionState::new(lock.project_id);
        state.run_id = Some(lock.run_id);
        state.status = ExecutionStatus::Interrupted;
        state.started_at = Some(lock.started_at);
        state.finished_at = OffsetDateTime::now_utc().format(&Rfc3339).ok();
        state.exit_code = Some(130);
        drop(slot);
        let transaction = self.transaction()?;
        confirm_completion(&transaction, &state)?;
        if let Ok(mut invocations) = self.execution_invocations.lock() {
            if let Some(invocation) = invocations.get_mut(project_id).filter(|invocation| {
                Some(invocation.run_id.as_str()) == state.run_id.as_deref()
                    && path.matches(&invocation.identity)
            }) {
                invocation.interrupted = Some(report);
            }
        }
        if let Ok(mut slot) = self.execution_process.lock() {
            *slot = None;
        }
        Ok(outcome.into())
    }

    pub fn resume_execution(
        &self,
        project_id: &str,
        timeout: Duration,
    ) -> Result<ResumeResult, StartError> {
        let unverified = Ok(ResumeResult { verified: false });
        let transaction = self.transaction().map_err(StartError::Preparation)?;
        check_slot(&transaction, running_since)?;
        let project = read_project(&transaction, project_id).map_err(StartError::Preparation)?;
        let mut invocations = self
            .execution_invocations
            .lock()
            .map_err(|_| StartError::Unverified)?;
        let Some(invocation) = invocations.get_mut(project_id) else {
            return unverified;
        };
        let Some(previous) = invocation.interrupted.as_ref() else {
            return unverified;
        };
        let state = transaction
            .read(&index_path(project_id))?
            .and_then(|bytes| ExecutionState::decode(&bytes).ok());
        if !state.is_some_and(|state| {
            state.project_id == project_id
                && state.status == ExecutionStatus::Interrupted
                && state.run_id.as_deref() == Some(invocation.run_id.as_str())
        }) || project.mode != Mode::Cli
            || project.path != invocation.project_path
            || project.identity != invocation.identity
            || !ProjectPath::inspect(&project.path)
                .is_ok_and(|path| path.matches(&project.identity))
            || StopReport::read_current(&project.path).as_ref() != Some(previous)
        {
            return unverified;
        }

        let interrupted_run_id =
            std::mem::replace(&mut invocation.run_id, uuid::Uuid::new_v4().to_string());
        let lock = match self.launch_execution(&transaction, project_id, invocation) {
            Ok(lock) => lock,
            Err(error) => {
                invocation.run_id = interrupted_run_id;
                return Err(error);
            }
        };
        let previous = invocation
            .interrupted
            .take()
            .ok_or(StartError::Unverified)?;
        publish_active(&transaction, &lock)?;
        drop(invocations);
        drop(transaction);

        let pid = lock.cli_pid.ok_or(StartError::Unverified)?;
        let started = Instant::now();
        loop {
            if running_since(pid) != lock.cli_started_at {
                return unverified;
            }
            if StopReport::read(&project.path, &lock)
                .is_some_and(|report| report.continues(&previous))
                && running_since(pid) == lock.cli_started_at
            {
                return Ok(ResumeResult { verified: true });
            }
            let remaining = timeout.saturating_sub(started.elapsed());
            if remaining.is_zero() {
                return unverified;
            }
            thread::sleep(remaining.min(Duration::from_millis(20)));
        }
    }
}

#[derive(PartialEq, serde::Deserialize)]
struct StopReport {
    schema_version: u32,
    run_id: String,
    timestamp_utc: String,
    summary: StopSummary,
    results: Vec<StopTask>,
}

#[derive(PartialEq, serde::Deserialize)]
struct StopSummary {
    total_tasks: usize,
    passed_tasks: usize,
    interrupted_tasks: usize,
}

#[derive(PartialEq, serde::Deserialize)]
struct StopTask {
    status: TaskOutcome,
    task_id: Option<String>,
    attempts: Option<Vec<serde_json::Value>>,
}

impl StopReport {
    fn read_current(project_path: &Path) -> Option<Self> {
        let bytes = fs::read(project_path.join(".harness").join("run_log.json")).ok()?;
        serde_json::from_slice(&bytes).ok()
    }

    fn read(project_path: &Path, lock: &ExecutionLock) -> Option<Self> {
        let report = Self::read_current(project_path)?;
        let recorded = timestamp(&report.timestamp_utc)?;
        let started = timestamp(&lock.started_at)?;
        if report.schema_version != 1
            || report.run_id.trim().is_empty()
            || recorded < started
            || recorded > OffsetDateTime::now_utc()
            || report.summary.total_tasks != report.results.len()
            || report.summary.passed_tasks
                != report
                    .results
                    .iter()
                    .filter(|task| task.status == TaskOutcome::Passed)
                    .count()
            || report.summary.interrupted_tasks
                != report
                    .results
                    .iter()
                    .filter(|task| task.status == TaskOutcome::Interrupted)
                    .count()
        {
            return None;
        }
        Some(report)
    }

    fn stop_outcome(&self) -> Option<StopOutcome> {
        match self.summary.interrupted_tasks {
            1 if self.results.last()?.status == TaskOutcome::Interrupted => {
                Some(StopOutcome::TaskInterrupted)
            }
            0 if !self.results.is_empty() => Some(StopOutcome::PauseInterrupted),
            _ => None,
        }
    }

    fn continues(&self, previous: &Self) -> bool {
        if self.run_id == previous.run_id
            || timestamp(&self.timestamp_utc) <= timestamp(&previous.timestamp_utc)
            || self.results.iter().any(|task| {
                task.task_id
                    .as_deref()
                    .is_none_or(|id| id.trim().is_empty())
                    || task.attempts.is_none()
            })
        {
            return false;
        }
        match previous.stop_outcome() {
            Some(StopOutcome::PauseInterrupted) => {
                self.results.len() > previous.results.len()
                    && self.results.starts_with(&previous.results)
            }
            Some(StopOutcome::TaskInterrupted) => {
                let Some((interrupted, completed)) = previous.results.split_last() else {
                    return false;
                };
                self.results.starts_with(completed)
                    && self.results.get(completed.len()).is_some_and(|next| {
                        next.task_id == interrupted.task_id
                            && matches!((&next.attempts, &interrupted.attempts),
                                (Some(next_attempts), Some(prior_attempts))
                                    if next_attempts.starts_with(prior_attempts)
                                        && (next.status != interrupted.status
                                            || next_attempts.len() > prior_attempts.len()))
                    })
            }
            _ => false,
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
pub struct ActiveExecution {
    pub project_id: String,
    pub run_id: String,
    pub cli_lock: Option<ExecutionLock>,
}

impl From<ExecutionLock> for ActiveExecution {
    fn from(lock: ExecutionLock) -> Self {
        Self {
            project_id: lock.project_id.clone(),
            run_id: lock.run_id.clone(),
            cli_lock: Some(lock),
        }
    }
}

impl PartialEq<ExecutionLock> for ActiveExecution {
    fn eq(&self, lock: &ExecutionLock) -> bool {
        self.cli_lock.as_ref() == Some(lock)
    }
}

enum SkillSlot {
    Empty,
    Active(ActiveExecution),
    Ambiguous,
}

impl From<StorageError> for StartError {
    fn from(error: StorageError) -> Self {
        Self::Storage(error)
    }
}

impl Desktop {
    pub(super) fn can_exit_without_confirmation(&self) -> bool {
        self.active_execution_status().is_ok_and(|active| active.is_none())
    }

    fn reconcile_natural_exit(&self, transaction: &Transaction<'_>) -> Result<bool, StorageError> {
        let Some(lock) = transaction
            .read(Path::new(LOCK_FILE))?
            .and_then(|bytes| ExecutionLock::decode(&bytes).ok())
            .filter(|lock| lock.app_pid == std::process::id())
        else {
            return Ok(false);
        };
        let Ok(mut slot) = self.execution_process.try_lock() else {
            return Ok(false);
        };
        let Some(process) = slot
            .as_mut()
            .filter(|process| Some(process.id()) == lock.cli_pid)
        else {
            return Ok(false);
        };
        // A requested stop still requires its own terminal report.
        let Ok(Some(code)) = process.natural_exit_code() else {
            return Ok(false);
        };
        let mut state = ExecutionState::new(lock.project_id);
        state.run_id = Some(lock.run_id);
        state.status = if code == 0 {
            ExecutionStatus::Completed
        } else {
            ExecutionStatus::Failed
        };
        state.started_at = Some(lock.started_at);
        state.finished_at = OffsetDateTime::now_utc().format(&Rfc3339).ok();
        state.exit_code = Some(code);
        confirm_completion(transaction, &state)?;
        *slot = None;
        Ok(true)
    }

    pub(super) fn leave_execution_running(&self) -> bool {
        self.execution_process.try_lock().is_ok_and(|mut slot| {
            slot.as_mut()
                .is_none_or(|process| process.leave_running().is_ok())
        })
    }

    pub(crate) fn active_execution_status(&self) -> Result<Option<QueryStatus>, StartError> {
        let transaction = self.transaction().map_err(StartError::Preparation)?;
        let observed = active_execution(&transaction, running_since);
        let active = if self.reconcile_natural_exit(&transaction)? {
            active_execution(&transaction, running_since)
        } else {
            observed
        };
        let Some(active) = active? else {
            return Ok(None);
        };
        if active.cli_lock.is_some() {
            let project =
                read_project(&transaction, &active.project_id).map_err(StartError::Preparation)?;
            if !ProjectPath::inspect(&project.path)
                .is_ok_and(|path| path.matches(&project.identity))
            {
                return Err(StartError::Unverified);
            }
        }
        Ok(Some(active_status(active)))
    }

    pub(crate) fn execution_status(
        &self,
        project_id: &str,
    ) -> Result<QueryStatus, OnboardingError> {
        let transaction = self.transaction()?;
        let project = read_project(&transaction, project_id)?;
        let unavailable = || QueryStatus::new(project_id, None, "unavailable", "unavailable");
        let Ok(path) = ProjectPath::inspect(&project.path) else {
            return Ok(unavailable());
        };
        if !path.matches(&project.identity) {
            return Ok(unavailable());
        }
        if project.mode == Mode::Skill {
            return Ok(
                match skill::inspect(path.path(), path.identity(), OffsetDateTime::now_utc()) {
                    SkillActivity::Active { run_id } => {
                        QueryStatus::new(project_id, Some(run_id), "active", "skill")
                    }
                    SkillActivity::Historical { run_id, state } => terminal_reports(
                        project_id,
                        path.path(),
                        None,
                        Some((&run_id, terminal_skill_state(state))),
                    )
                    .into_iter()
                    .find(|status| status.is_run(&run_id))
                    .unwrap_or_else(unavailable),
                    SkillActivity::Unavailable => unavailable(),
                },
            );
        }
        let observed = cli_execution(&transaction, running_since);
        if !self.reconcile_natural_exit(&transaction)?
            && let Ok(Some(active)) = observed
            && active.project_id == project_id
        {
            return Ok(active_status(active));
        }
        let stored = transaction.read(&index_path(project_id))?;
        let Some(state) = stored
            .as_deref()
            .and_then(|bytes| ExecutionState::decode(bytes).ok())
        else {
            return Ok(unavailable());
        };
        let terminal = match state.status {
            ExecutionStatus::Completed => "completed",
            ExecutionStatus::Failed => "failed",
            ExecutionStatus::Interrupted => "interrupted",
            _ => return Ok(unavailable()),
        };
        if state.project_id != project_id
            || !state
                .run_id
                .as_deref()
                .is_some_and(|id| uuid::Uuid::parse_str(id).is_ok())
            || state.finished_at.as_deref().and_then(timestamp) > Some(OffsetDateTime::now_utc())
        {
            return Ok(unavailable());
        }
        let mut status = QueryStatus::new(
            project_id,
            state.run_id.clone(),
            terminal,
            "execution_state",
        );
        if state.status == ExecutionStatus::Interrupted
            && let Ok(invocations) = self.execution_invocations.lock()
            && let Some(invocation) = invocations.get(project_id)
            && Some(invocation.run_id.as_str()) == state.run_id.as_deref()
            && path.matches(&invocation.identity)
            && let Some(report) = &invocation.interrupted
        {
            status = status.with_results(
                report
                    .results
                    .iter()
                    .filter_map(|task| {
                        Some(ResultEvidence {
                            task_id: task.task_id.clone().filter(|id| !id.trim().is_empty())?,
                            status: task.status.clone(),
                        })
                    })
                    .collect(),
            );
        }
        Ok(status)
    }

    pub(crate) fn execution_history(
        &self,
        project_id: &str,
        limit: Option<usize>,
    ) -> Result<Vec<QueryStatus>, OnboardingError> {
        let transaction = self.transaction()?;
        let project = read_project(&transaction, project_id)?;
        let Ok(path) = ProjectPath::inspect(&project.path) else {
            return Ok(Vec::new());
        };
        if !path.matches(&project.identity) || limit == Some(0) {
            return Ok(Vec::new());
        }
        let (active, terminal) = if project.mode == Mode::Skill {
            match skill::inspect(path.path(), path.identity(), OffsetDateTime::now_utc()) {
                SkillActivity::Active { run_id } => (Some(run_id), None),
                SkillActivity::Historical { run_id, state } => {
                    (None, Some((run_id, terminal_skill_state(state))))
                }
                SkillActivity::Unavailable => (None, None),
            }
        } else {
            (None, None)
        };
        let mut reports = terminal_reports(
            project_id,
            path.path(),
            active.as_deref(),
            terminal.as_ref().map(|(id, state)| (id.as_str(), *state)),
        );
        if let Some(limit) = limit {
            reports.truncate(limit);
        }
        Ok(reports)
    }
}

fn terminal_skill_state(state: RunState) -> &'static str {
    match state {
        RunState::Completed => "completed",
        RunState::Failed => "failed",
        RunState::Interrupted => "interrupted",
        RunState::Running => "unavailable",
    }
}

fn active_status(active: ActiveExecution) -> QueryStatus {
    let source = if active.cli_lock.is_some() {
        "process"
    } else {
        "skill"
    };
    QueryStatus::new(&active.project_id, Some(active.run_id), "active", source)
}

pub struct ExecutionControl {
    storage: Result<Storage, StorageError>,
}

impl ExecutionControl {
    /// Use the app's local storage directory.
    pub fn new(root: &Path) -> Self {
        Self {
            storage: StorageRoot::at_path(root)
                .map(Storage::new)
                .map_err(Into::into),
        }
    }

    /// Reserve the global slot under the same transaction lock used by storage.
    /// The probe returns the observed start time of a currently running PID.
    pub fn reserve(
        &self,
        reservation: &ExecutionLock,
        probe: impl FnOnce(u32) -> Option<String>,
    ) -> Result<(), StartError> {
        let transaction = self
            .storage
            .as_ref()
            .map_err(|error| *error)?
            .transaction()?;
        let path = Path::new(LOCK_FILE);
        check_slot(&transaction, probe)?;
        let lock_bytes = reservation.encode().map_err(StorageError::from)?;
        transaction.preserve(path, &lock_bytes)?;
        // Keep the durable reservation if publishing the index fails. Reconciliation
        // can still identify the run from the lock.
        publish_active(&transaction, reservation)
    }

    pub fn get_active_execution(
        &self,
        probe: impl FnOnce(u32) -> Option<String>,
    ) -> Result<Option<ActiveExecution>, StartError> {
        let transaction = self
            .storage
            .as_ref()
            .map_err(|error| *error)?
            .transaction()?;
        active_execution(&transaction, probe)
    }

    /// Release the slot using independently verified terminal evidence.
    pub fn confirm_completion(&self, terminal: &ExecutionState) -> Result<(), StorageError> {
        let transaction = self
            .storage
            .as_ref()
            .map_err(|error| *error)?
            .transaction()?;
        confirm_completion(&transaction, terminal)
    }
}

fn active_execution(
    transaction: &Transaction<'_>,
    probe: impl FnOnce(u32) -> Option<String>,
) -> Result<Option<ActiveExecution>, StartError> {
    let cli = cli_execution(transaction, probe)?;
    match (cli, skill_slot(transaction)?) {
        (None, SkillSlot::Active(active)) => Ok(Some(active)),
        (cli, SkillSlot::Empty) => Ok(cli),
        _ => Err(StartError::Unverified),
    }
}

fn confirm_completion(
    transaction: &Transaction<'_>,
    terminal: &ExecutionState,
) -> Result<(), StorageError> {
    let bytes = terminal.encode()?;
    let path = Path::new(LOCK_FILE);
    let current = transaction.read(path)?.ok_or(StorageError::Conflict)?;
    let lock = ExecutionLock::decode(&current)?;
    let started = timestamp(&lock.started_at);
    if !matches!(
        terminal.status,
        ExecutionStatus::Completed | ExecutionStatus::Failed | ExecutionStatus::Interrupted
    ) || terminal.project_id != lock.project_id
        || terminal.run_id.as_deref() != Some(lock.run_id.as_str())
        || terminal
            .started_at
            .as_deref()
            .is_some_and(|value| timestamp(value) != started)
        || terminal.finished_at.as_deref().and_then(timestamp) < started
    {
        return Err(StorageError::Conflict);
    }

    let index = index_path(&terminal.project_id);
    let previous = transaction.read(&index)?;
    if previous.as_deref() != Some(bytes.as_slice()) {
        publish_index(
            transaction,
            &index,
            previous.as_deref().map(Revision::of),
            &bytes,
        )?;
    }
    transaction.remove(path)
}

fn check_slot(
    transaction: &Transaction<'_>,
    probe: impl FnOnce(u32) -> Option<String>,
) -> Result<(), StartError> {
    if let Some(active) = cli_execution(transaction, probe)? {
        return Err(StartError::Active(active));
    }
    match skill_slot(transaction)? {
        SkillSlot::Empty => Ok(()),
        SkillSlot::Active(active) => Err(StartError::Active(active)),
        SkillSlot::Ambiguous => Err(StartError::Unverified),
    }
}

fn publish_active(transaction: &Transaction<'_>, lock: &ExecutionLock) -> Result<(), StartError> {
    let mut state = ExecutionState::new(lock.project_id.clone());
    state.run_id = Some(lock.run_id.clone());
    state.status = ExecutionStatus::Active;
    state.started_at = Some(lock.started_at.clone());
    state.lock = Some(ExecutionStateLock {
        pid: Some(lock.app_pid),
        cli_pid: lock.cli_pid,
        cli_started_at: lock.cli_started_at.clone(),
        project_id: lock.project_id.clone(),
        run_id: lock.run_id.clone(),
        started_at: lock.started_at.clone(),
    });
    let index = index_path(&state.project_id);
    let bytes = state.encode().map_err(StorageError::from)?;
    let previous = transaction.read(&index)?.as_deref().map(Revision::of);
    publish_index(transaction, &index, previous, &bytes)?;
    Ok(())
}

fn cli_execution(
    transaction: &Transaction<'_>,
    probe: impl FnOnce(u32) -> Option<String>,
) -> Result<Option<ActiveExecution>, StartError> {
    let Some(bytes) = transaction.read(Path::new(LOCK_FILE))? else {
        return Ok(None);
    };
    let lock = ExecutionLock::decode(&bytes).map_err(|_| StartError::Unverified)?;
    let observed = lock.cli_pid.and_then(probe);
    let expected = lock.cli_started_at.as_deref().and_then(timestamp);
    if expected.is_some() && expected == observed.as_deref().and_then(timestamp) {
        Ok(Some(lock.into()))
    } else {
        Err(StartError::Unverified)
    }
}

fn skill_slot(transaction: &Transaction<'_>) -> Result<SkillSlot, StartError> {
    let Some(bytes) = transaction.read(catalog_target().path())? else {
        return Ok(SkillSlot::Empty);
    };
    let catalog = Document::<Catalog>::decode(&bytes).map_err(|_| StartError::Unverified)?;
    let now = OffsetDateTime::now_utc();
    let mut active = None;
    for (id, state) in catalog.data.projects {
        if state != CatalogState::Registered {
            continue;
        }
        let Ok(project) = read_project(transaction, &id) else {
            continue;
        };
        if project.mode != Mode::Skill {
            continue;
        }
        let Ok(path) = ProjectPath::inspect(&project.path) else {
            continue;
        };
        if !path.matches(&project.identity) {
            continue;
        }
        if let SkillActivity::Active { run_id } = skill::inspect(path.path(), path.identity(), now)
        {
            if active.is_some() {
                return Ok(SkillSlot::Ambiguous);
            }
            active = Some(ActiveExecution {
                project_id: id,
                run_id,
                cli_lock: None,
            });
        }
    }
    Ok(active.map_or(SkillSlot::Empty, SkillSlot::Active))
}

fn index_path(project_id: &str) -> PathBuf {
    Path::new("projects")
        .join(project_id)
        .join(EXECUTION_STATE_FILENAME)
}

fn publish_index(
    transaction: &Transaction<'_>,
    path: &Path,
    previous: Option<Revision>,
    bytes: &[u8],
) -> Result<(), StorageError> {
    transaction.publish(
        path,
        path,
        previous,
        bytes,
        OffsetDateTime::now_utc(),
        |_| Ok(()),
    )?;
    Ok(())
}

fn timestamp(value: &str) -> Option<OffsetDateTime> {
    OffsetDateTime::parse(value, &Rfc3339).ok()
}
