use super::onboarding::{Desktop, OnboardingError, catalog_target, read_project};
use crate::integrations::{
    execution::{ExecutionProcess, running_since},
    project_path::ProjectPath,
    skill::{self, SkillActivity},
};
use crate::storage::{
    atomic::{Revision, Storage, StorageError, Transaction},
    documents::{Catalog, CatalogState, Document, Mode},
    execution_documents::{
        EXECUTION_STATE_FILENAME, ExecutionLock, ExecutionState, ExecutionStateLock,
        ExecutionStatus,
    },
    root::StorageRoot,
};
use std::{
    fs,
    path::{Path, PathBuf},
    process::{Command, Stdio},
    time::Duration,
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
        let executable = prepared.executable.ok_or(StartError::Spawn)?;
        let mut command = Command::new(executable);
        command
            .current_dir(&project_path)
            .arg("run")
            .arg("--project")
            .arg(&project_path)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        for option in prepared.forwarded_summary {
            command.arg(option.flag);
            if option.name != "auto_calibration" {
                command.arg(option.value);
            }
        }
        command.args(prepared.task_source_args);

        let mut process_slot = self
            .execution_process
            .lock()
            .map_err(|_| StartError::Unverified)?;
        let mut lock = ExecutionLock::new(
            std::process::id(),
            project_id.to_owned(),
            uuid::Uuid::new_v4().to_string(),
            now.format(&Rfc3339).map_err(|_| StartError::Unverified)?,
        );
        let path = Path::new(LOCK_FILE);
        let pending = lock.encode().map_err(StorageError::from)?;
        transaction.preserve(path, &pending)?;
        let launch = || {
            let process = ExecutionProcess::spawn(command).map_err(|_| StartError::Spawn)?;
            lock.cli_pid = Some(process.id());
            lock.cli_started_at = Some(running_since(process.id()).ok_or(StartError::Unverified)?);
            let bytes = lock.encode().map_err(StorageError::from)?;
            publish_index(&transaction, path, Some(Revision::of(&pending)), &bytes)?;
            Ok::<_, StartError>(process)
        };
        let process = match launch() {
            Ok(process) => process,
            Err(error) => {
                transaction.remove(path)?;
                return Err(error);
            }
        };
        let pid = process.id();
        *process_slot = Some(process);
        // The lock and the process remain available for reconciliation if the index fails.
        publish_active(&transaction, &lock)?;
        Ok(ExecutionStarted {
            run_id: lock.run_id,
            pid,
        })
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
        let Some(outcome) = stop_outcome(path.path(), &lock) else {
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
        if let Ok(mut slot) = self.execution_process.lock() {
            *slot = None;
        }
        Ok(outcome.into())
    }
}

#[derive(serde::Deserialize)]
struct StopReport {
    schema_version: u32,
    run_id: String,
    timestamp_utc: String,
    summary: StopSummary,
    results: Vec<StopTask>,
}

#[derive(serde::Deserialize)]
struct StopSummary {
    total_tasks: usize,
    passed_tasks: usize,
    interrupted_tasks: usize,
}

#[derive(serde::Deserialize)]
struct StopTask {
    status: String,
}

fn stop_outcome(project_path: &Path, lock: &ExecutionLock) -> Option<StopOutcome> {
    let bytes = fs::read(project_path.join(".harness").join("run_log.json")).ok()?;
    let report: StopReport = serde_json::from_slice(&bytes).ok()?;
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
                .filter(|task| task.status == "PASSED")
                .count()
        || report.results.iter().any(|task| {
            !matches!(
                task.status.as_str(),
                "PASSED" | "FAILED" | "BLOCKED" | "PARTIAL" | "SKIPPED" | "INTERRUPTED"
            )
        })
    {
        return None;
    }
    let interrupted = report
        .results
        .iter()
        .filter(|task| task.status == "INTERRUPTED")
        .count();
    match (interrupted, report.summary.interrupted_tasks) {
        (1, 1) if report.results.last()?.status == "INTERRUPTED" => {
            Some(StopOutcome::TaskInterrupted)
        }
        (0, 0) if !report.results.is_empty() => Some(StopOutcome::PauseInterrupted),
        _ => None,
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

#[derive(Debug, serde::Serialize)]
#[serde(rename_all = "camelCase")]
pub enum ResumeResult {
    /// Estado guardado não encontrado no histórico de execução.
    NoStateFound,
    
    /// Estado guardado corrompido ou inválido.
    CorruptedState,

    /// Lock do projeto não corresponde ao solicitado.
    WrongProject(String),

    /// Lock do estado guardado está corrompido.
    CorruptedLock,

    /// Estado limpo e pronto para retomar execução.
    ReadyToResume { saved_state: ExecutionState },

    /// Decisão de como retomar a execução com detalhes de reconciliação.
    WithDecision(ResumeDecision),
}

#[derive(Debug, serde::Serialize)]
#[serde(rename_all = "camelCase")]
pub enum ResumeDecision {
    /// Retomar a partir do checkpoint mais recente válido.
    Checkpoint {
        lock: ExecutionStateLock,
        saved_state: ExecutionState,
    },

    /// Continuar executando o processo de CLI ainda ativo.
    Recover {
        lock: Option<ExecutionLock>,
        saved_state: ExecutionState,
    },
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
        let cli = cli_execution(&transaction, probe)?;
        match (cli, skill_slot(&transaction)?) {
            (None, SkillSlot::Active(active)) => Ok(Some(active)),
            (cli, SkillSlot::Empty) => Ok(cli),
            _ => Err(StartError::Unverified),
        }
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

    /// Resume execution after interruption or recovery.
    /// Returns the resume decision and updated state for UI reconciliation.
    pub fn resume_execution(
        &self,
        project_id: &str,
    ) -> Result<ResumeResult, StorageError> {
        let transaction = self
            .storage
            .as_ref()
            .map_err(|error| *error)?
            .transaction()?;

        // Read the saved state from the index
        let Some(index_path) = index_path(project_id) else {
            return Ok(ResumeResult::NoStateFound);
        };

        let Some(state_bytes) = transaction.read(&index_path)? else {
            return Ok(ResumeResult::NoStateFound);
        };

        let Some(saved_state) = ExecutionState::decode(&state_bytes) else {
            return Ok(ResumeResult::CorruptedState);
        };

        // Validate consistency before allowing resume
        saved_state.validate()?;

        // Check if there's an active CLI lock that needs to be handled
        let lock_path = Path::new(LOCK_FILE);
        let Some(lock_bytes) = transaction.read(lock_path)? else {
            // No active lock, state is clean
            return Ok(ResumeResult::ReadyToResume { saved_state });
        };

        // Try to decode the lock to check its validity
        let Some(active_lock) = ExecutionLock::decode(&lock_bytes).map_err(|_| StorageError::Conflict)? else {
            return Ok(ResumeResult::CorruptedLock);
        };

        // Verify this is the same project
        if active_lock.project_id != project_id {
            return Ok(ResumeResult::WrongProject(active_lock.project_id));
        }

        // Se houver um processo de CLI, verificar seu status
        let resume_decision = if let Some(cli_pid) = active_lock.cli_pid {
            // Verificar se o processo do CLI ainda está ativo
            match running_since(cli_pid) {
                Ok(_) => {
                    // CLI ainda está vivo, oferecer opções de recuperação
                    ResumeDecision::Recover {
                        lock: Some(active_lock),
                        saved_state,
                    }
                }
                Err(_) => {
                    // CLI morreu ou não pode ser encontrado
                    ResumeDecision::Checkpoint(saved_state)
                }
            }
        } else {
            // Sem processo de CLI, retomar apenas do checkpoint
            ResumeDecision::Checkpoint(saved_state)
        };

        Ok(ResumeResult::WithDecision(resume_decision))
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
