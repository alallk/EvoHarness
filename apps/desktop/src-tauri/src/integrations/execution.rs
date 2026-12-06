use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    io,
    path::{Path, PathBuf},
    process::{Child, Command},
    thread,
    time::{Duration, Instant},
};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

#[derive(Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct ExecutionStatus {
    project_id: String,
    run_id: Option<String>,
    state: &'static str,
    current_task: Option<Value>,
    current_phase: Option<String>,
    attempts: Option<Vec<AttemptEvidence>>,
    results: Option<Vec<ResultEvidence>>,
    evidence_source: &'static str,
}

#[derive(Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase"))]
struct AttemptEvidence {
    attempt: u64,
    passed: bool,
    phase: Option<String>,
    stage_failed: Option<String>,
}

#[derive(Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase"))]
struct ResultEvidence {
    task_id: String,
    status: TaskOutcome,
}

#[derive(Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
enum TaskOutcome {
    Passed,
    Failed,
    Blocked,
    Partial,
    Skipped,
    Interrupted,
}

#[derive(Deserialize)]
struct RunReport {
    schema_version: u32,
    run_id: String,
    timestamp_utc: String,
    summary: RunSummary,
    results: Vec<ReportedTask>,
}

#[derive(Deserialize)]
struct RunSummary {
    total_tasks: usize,
    passed_tasks: usize,
    total_attempts: usize,
}

#[derive(Deserialize)]
struct ReportedTask {
    #[serde(flatten)]
    result: ResultEvidence,
    attempts: Vec<AttemptEvidence>,
}

impl RunReport {
    fn read(path: &Path, started_at: OffsetDateTime) -> Option<Self> {
        let report: Self = serde_json::from_slice(&std::fs::read(path).ok()?).ok()?;
        let recorded_at = OffsetDateTime::parse(&report.timestamp_utc, &Rfc3339).ok()?;
        if report.schema_version != 1
            || report.run_id.trim().is_empty()
            || recorded_at < started_at
            || recorded_at > OffsetDateTime::now_utc()
            || report.summary.total_tasks != report.results.len()
            || report.summary.passed_tasks
                != report
                    .results
                    .iter()
                    .filter(|task| task.result.status == TaskOutcome::Passed)
                    .count()
            || report.summary.total_attempts
                != report
                    .results
                    .iter()
                    .map(|task| task.attempts.len())
                    .sum::<usize>()
        {
            return None;
        }
        Some(report)
    }
}

/// Observes one execution and emits changes through the caller's event sink.
pub(crate) struct ExecutionMonitor {
    project_id: String,
    log_path: PathBuf,
    started_at: OffsetDateTime,
    previous: Option<ExecutionStatus>,
}

impl ExecutionMonitor {
    pub(crate) fn new(project_id: &str, project_path: &Path, started_at: OffsetDateTime) -> Self {
        Self {
            project_id: project_id.to_owned(),
            log_path: project_path.join(".harness").join("run_log.json"),
            started_at,
            previous: None,
        }
    }

    pub(crate) fn poll(
        &mut self,
        process: Option<&mut ExecutionProcess>,
        emit: &mut impl FnMut(&str, Value),
    ) -> io::Result<ExecutionStatus> {
        let (state, evidence_source) = match process.map(|process| process.exit_code()) {
            Some(Ok(None)) => ("active", "process"),
            Some(Ok(Some(0))) => ("completed", "exit_code"),
            Some(Ok(Some(130))) => ("interrupted", "exit_code"),
            Some(Ok(Some(_))) => ("failed", "exit_code"),
            _ => ("unavailable", "unavailable"),
        };
        let report = RunReport::read(&self.log_path, self.started_at);
        let mut status = ExecutionStatus {
            project_id: self.project_id.clone(),
            run_id: None,
            state,
            // Schema 1 reports historical attempts and results, without live task or phase.
            current_task: None,
            current_phase: None,
            attempts: None,
            results: None,
            evidence_source,
        };
        if let Some(report) = report {
            status.run_id = Some(report.run_id);
            let (results, attempts): (Vec<_>, Vec<_>) = report
                .results
                .into_iter()
                .map(|task| (task.result, task.attempts))
                .unzip();
            status.results = Some(results);
            status.attempts = Some(attempts.into_iter().flatten().collect());
        }

        let previous = self.previous.as_ref();
        if previous.is_none_or(|old| old.state != status.state || old.run_id != status.run_id) {
            emit(
                "desktop://execution-state",
                json!({
                    "projectId": status.project_id,
                    "runId": status.run_id,
                    "state": status.state,
                }),
            );
        }
        if (status.run_id.is_some() || previous.is_some_and(|old| old.run_id.is_some()))
            && previous.is_none_or(|old| {
                old.run_id != status.run_id
                    || old.attempts != status.attempts
                    || old.results != status.results
            })
        {
            emit(
                "desktop://execution-progress",
                json!({
                    "projectId": status.project_id,
                    "runId": status.run_id,
                    "task": status.current_task,
                    "phase": status.current_phase,
                    "attempts": status.attempts,
                    "results": status.results,
                }),
            );
        }
        self.previous = Some(status.clone());
        Ok(status)
    }
}

pub(crate) fn running_since(pid: u32) -> Option<String> {
    process_created_at(pid)?.format(&Rfc3339).ok()
}

#[cfg(target_os = "linux")]
fn process_created_at(pid: u32) -> Option<OffsetDateTime> {
    let stat = std::fs::read_to_string(format!("/proc/{pid}/stat")).ok()?;
    let mut fields = stat.rsplit_once(')')?.1.split_whitespace();
    if matches!(fields.next()?, "Z" | "X" | "x") {
        return None;
    }
    // The remaining fields start at field 4. Field 22 is start time in ticks.
    let ticks: i128 = fields.nth(18)?.parse().ok()?;
    let ticks_per_second = unsafe { nix::libc::sysconf(nix::libc::_SC_CLK_TCK) };
    if ticks_per_second <= 0 {
        return None;
    }
    let boot: i128 = std::fs::read_to_string("/proc/stat")
        .ok()?
        .lines()
        .find_map(|line| line.strip_prefix("btime "))?
        .parse()
        .ok()?;
    OffsetDateTime::from_unix_timestamp_nanos(
        boot * 1_000_000_000 + ticks * 1_000_000_000 / i128::from(ticks_per_second),
    )
    .ok()
}

#[cfg(windows)]
fn process_created_at(pid: u32) -> Option<OffsetDateTime> {
    use std::os::windows::io::{AsRawHandle, FromRawHandle, OwnedHandle};
    use windows_sys::Win32::{
        Foundation::{FILETIME, WAIT_TIMEOUT},
        Storage::FileSystem::SYNCHRONIZE,
        System::Threading::{
            GetProcessTimes, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, WaitForSingleObject,
        },
    };

    let handle = unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, 0, pid) };
    if handle.is_null() {
        return None;
    }
    let handle = unsafe { OwnedHandle::from_raw_handle(handle) };
    let [mut created, mut exited, mut kernel, mut user] = [FILETIME::default(); 4];
    let read = unsafe {
        GetProcessTimes(
            handle.as_raw_handle(),
            &mut created,
            &mut exited,
            &mut kernel,
            &mut user,
        )
    };
    if read == 0 || unsafe { WaitForSingleObject(handle.as_raw_handle(), 0) } != WAIT_TIMEOUT {
        return None;
    }
    let ticks = (i128::from(created.dwHighDateTime) << 32) | i128::from(created.dwLowDateTime);
    OffsetDateTime::from_unix_timestamp_nanos((ticks - 116_444_736_000_000_000) * 100).ok()
}

/// Owns the execution tree. Dropping it terminates the tree.
pub struct ExecutionProcess {
    #[cfg(windows)]
    _job: std::os::windows::io::OwnedHandle,
    child: Child,
    interrupt_requested: bool,
}

impl ExecutionProcess {
    pub(crate) fn id(&self) -> u32 {
        self.child.id()
    }

    #[cfg(target_os = "linux")]
    pub fn spawn(mut command: Command) -> io::Result<Self> {
        use std::os::unix::process::CommandExt;

        command.process_group(0);
        Ok(Self {
            child: command.spawn()?,
            interrupt_requested: false,
        })
    }

    #[cfg(windows)]
    pub fn spawn(command: Command) -> io::Result<Self> {
        let (child, job) = windows::spawn(command)?;
        Ok(Self {
            _job: job,
            child,
            interrupt_requested: false,
        })
    }

    pub(crate) fn request_interrupt(&mut self) -> io::Result<()> {
        if !self.interrupt_requested {
            self.interrupt_tree()?;
            self.interrupt_requested = true;
        }
        Ok(())
    }

    #[cfg(target_os = "linux")]
    fn interrupt_tree(&self) -> io::Result<()> {
        use nix::sys::signal::{Signal, killpg};

        if self.exit_code()?.is_some() {
            return Err(io::ErrorKind::NotFound.into());
        }
        Ok(killpg(self.group_id(), Signal::SIGINT)?)
    }

    #[cfg(windows)]
    fn interrupt_tree(&self) -> io::Result<()> {
        windows::interrupt(self.id())
    }

    /// Waits up to the given duration for the root process to exit.
    pub fn wait_timeout(&mut self, timeout: Duration) -> io::Result<Option<i32>> {
        let start = Instant::now();
        loop {
            if let Some(code) = self.exit_code()? {
                return Ok(Some(code));
            }
            let remaining = timeout.saturating_sub(start.elapsed());
            if remaining.is_zero() {
                return Ok(None);
            }
            thread::sleep(remaining.min(Duration::from_millis(5)));
        }
    }

    #[cfg(target_os = "linux")]
    fn exit_code(&self) -> io::Result<Option<i32>> {
        use nix::sys::wait::{Id, WaitPidFlag, WaitStatus, waitid};

        // Keep the leader unreaped until drop so the group ID cannot be reused.
        let status = waitid(
            Id::Pid(self.group_id()),
            WaitPidFlag::WEXITED | WaitPidFlag::WNOHANG | WaitPidFlag::WNOWAIT,
        )?;
        match status {
            WaitStatus::Exited(_, code) => Ok(Some(code)),
            WaitStatus::Signaled(_, signal, _) => Ok(Some(128 + signal as i32)),
            _ => Ok(None),
        }
    }

    #[cfg(target_os = "linux")]
    fn group_id(&self) -> nix::unistd::Pid {
        nix::unistd::Pid::from_raw(self.child.id() as i32)
    }

    #[cfg(windows)]
    fn exit_code(&mut self) -> io::Result<Option<i32>> {
        Ok(self.child.try_wait()?.and_then(|status| status.code()))
    }
}

#[cfg(target_os = "linux")]
impl Drop for ExecutionProcess {
    fn drop(&mut self) {
        use nix::sys::signal::{Signal, killpg};

        let _ = killpg(self.group_id(), Signal::SIGKILL);
        let _ = self.child.wait();
    }
}

#[cfg(windows)]
mod windows {
    use std::{
        io, mem,
        os::windows::{
            io::{AsRawHandle, FromRawHandle, OwnedHandle},
            process::CommandExt,
        },
        process::{Child, Command},
        ptr,
        sync::{
            Mutex,
            atomic::{AtomicBool, Ordering},
        },
        thread,
        time::{Duration, Instant},
    };
    use windows_sys::Win32::{
        Foundation::INVALID_HANDLE_VALUE,
        System::{
            Console::{
                AttachConsole, CTRL_C_EVENT, FreeConsole, GenerateConsoleCtrlEvent,
                GetConsoleProcessList, SetConsoleCtrlHandler,
            },
            Diagnostics::ToolHelp::{
                CreateToolhelp32Snapshot, TH32CS_SNAPTHREAD, THREADENTRY32, Thread32First,
                Thread32Next,
            },
            JobObjects::{
                AssignProcessToJobObject, CreateJobObjectW, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
                JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JobObjectExtendedLimitInformation,
                SetInformationJobObject,
            },
            Threading::{
                CREATE_NEW_CONSOLE, CREATE_SUSPENDED, OpenThread, ResumeThread,
                THREAD_SUSPEND_RESUME,
            },
        },
    };

    static CONSOLE: Mutex<()> = Mutex::new(());

    pub(super) fn spawn(mut command: Command) -> io::Result<(Child, OwnedHandle)> {
        let job = create_job()?;
        // Assign the child before its first instruction can spawn descendants.
        let mut child = {
            let _guard = CONSOLE
                .lock()
                .map_err(|_| io::Error::other("console lock poisoned"))?;
            // A child inherits the caller's Ctrl+C ignore flag even with a new console.
            if unsafe { SetConsoleCtrlHandler(None, 0) } == 0 {
                return Err(io::Error::last_os_error());
            }
            command
                .creation_flags(CREATE_SUSPENDED | CREATE_NEW_CONSOLE)
                .spawn()?
        };
        let attached =
            unsafe { AssignProcessToJobObject(job.as_raw_handle(), child.as_raw_handle()) };
        let result = if attached == 0 {
            Err(io::Error::last_os_error())
        } else {
            resume_primary_thread(child.id())
        };
        if let Err(error) = result {
            let _ = child.kill();
            drop(job);
            let _ = child.wait();
            return Err(error);
        }
        Ok((child, job))
    }

    pub(super) fn interrupt(pid: u32) -> io::Result<()> {
        let _guard = CONSOLE
            .lock()
            .map_err(|_| io::Error::other("console lock poisoned"))?;
        let mut peers = vec![0; 16];
        let count = loop {
            let count = unsafe { GetConsoleProcessList(peers.as_mut_ptr(), peers.len() as u32) };
            if count as usize <= peers.len() {
                break count as usize;
            }
            peers.resize(count as usize, 0);
        };
        let original = peers[..count]
            .iter()
            .copied()
            .find(|&peer| peer != std::process::id());
        if count != 0 && original.is_none() {
            return Err(io::Error::other("cannot restore the current console"));
        }
        unsafe {
            if original.is_some() && FreeConsole() == 0 {
                return Err(io::Error::last_os_error());
            }
            let result = if AttachConsole(pid) == 0 {
                Err(io::Error::last_os_error())
            } else {
                // Ctrl+C can only be broadcast. The execution has a private console.
                INTERRUPT_RECEIVED.store(false, Ordering::Relaxed);
                let sent = if SetConsoleCtrlHandler(Some(receive_interrupt), 1) == 0
                    || GenerateConsoleCtrlEvent(CTRL_C_EVENT, 0) == 0
                {
                    Err(io::Error::last_os_error())
                } else {
                    // Keep the handler installed until the asynchronous broadcast reaches us.
                    let sent_at = Instant::now();
                    while !INTERRUPT_RECEIVED.load(Ordering::Relaxed)
                        && sent_at.elapsed() < Duration::from_millis(100)
                    {
                        thread::sleep(Duration::from_millis(1));
                    }
                    Ok(())
                };
                FreeConsole();
                sent
            };
            if let Some(peer) = original {
                AttachConsole(peer);
            }
            result
        }
    }

    static INTERRUPT_RECEIVED: AtomicBool = AtomicBool::new(false);

    unsafe extern "system" fn receive_interrupt(event: u32) -> i32 {
        if event == CTRL_C_EVENT {
            INTERRUPT_RECEIVED.store(true, Ordering::Relaxed);
            return 1;
        }
        0
    }

    fn create_job() -> io::Result<OwnedHandle> {
        let raw_job = unsafe { CreateJobObjectW(ptr::null(), ptr::null()) };
        if raw_job.is_null() {
            return Err(io::Error::last_os_error());
        }
        let job = unsafe { OwnedHandle::from_raw_handle(raw_job) };
        let mut limits = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        let configured = unsafe {
            SetInformationJobObject(
                job.as_raw_handle(),
                JobObjectExtendedLimitInformation,
                ptr::from_ref(&limits).cast(),
                mem::size_of_val(&limits) as u32,
            )
        };
        if configured == 0 {
            return Err(io::Error::last_os_error());
        }
        Ok(job)
    }

    fn resume_primary_thread(pid: u32) -> io::Result<()> {
        // Command retains the process handle, so locate its suspended thread by PID.
        let snapshot = unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0) };
        if snapshot == INVALID_HANDLE_VALUE {
            return Err(io::Error::last_os_error());
        }
        let snapshot = unsafe { OwnedHandle::from_raw_handle(snapshot) };
        let mut entry = THREADENTRY32 {
            dwSize: mem::size_of::<THREADENTRY32>() as u32,
            ..Default::default()
        };
        let mut found = unsafe { Thread32First(snapshot.as_raw_handle(), &mut entry) };
        while found != 0 {
            if entry.th32OwnerProcessID == pid {
                let thread = unsafe { OpenThread(THREAD_SUSPEND_RESUME, 0, entry.th32ThreadID) };
                if thread.is_null() {
                    return Err(io::Error::last_os_error());
                }
                let thread = unsafe { OwnedHandle::from_raw_handle(thread) };
                if unsafe { ResumeThread(thread.as_raw_handle()) } == u32::MAX {
                    return Err(io::Error::last_os_error());
                }
                return Ok(());
            }
            entry.dwSize = mem::size_of::<THREADENTRY32>() as u32;
            found = unsafe { Thread32Next(snapshot.as_raw_handle(), &mut entry) };
        }
        Err(io::Error::last_os_error())
    }
}
