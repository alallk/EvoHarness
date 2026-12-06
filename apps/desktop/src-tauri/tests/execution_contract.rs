use evoharness_desktop::integrations::cli::{CapabilityStatus, classify_capabilities};
use serde_json::{Value, json};
use std::{
    env, fs,
    path::Path,
    process,
    process::{Child, Command, Output, Stdio},
    thread,
    time::{Duration, Instant},
};

const TIMEOUT: Duration = Duration::from_secs(10);
const TASK_DELAY: Duration = Duration::from_millis(150);
const PASSWORD: &str = "fixture-password-value";
const TOKEN: &str = "fixture-token-value";

fn fixture(mode: &str) -> Command {
    let mut command = Command::new(env::current_exe().unwrap());
    command
        .args(["--exact", "fixture_process", "--ignored", "--nocapture"])
        .env("EVOHARNESS_EXECUTION_FIXTURE", mode)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    command
}

fn wait_until(mut ready: impl FnMut() -> bool) -> bool {
    let start = Instant::now();
    while !ready() {
        if start.elapsed() >= TIMEOUT {
            return false;
        }
        thread::sleep(Duration::from_millis(10));
    }
    true
}

struct FixtureChild(Child);

impl FixtureChild {
    fn spawn(command: &mut Command) -> Self {
        Self(command.spawn().expect("spawn fixture"))
    }

    fn finish(&mut self) -> Output {
        assert!(
            wait_until(|| self.0.try_wait().unwrap().is_some()),
            "fixture timed out"
        );
        let status = self.0.wait().unwrap();
        let mut output = Output {
            status,
            stdout: Vec::new(),
            stderr: Vec::new(),
        };
        use std::io::Read;
        self.0
            .stdout
            .take()
            .unwrap()
            .read_to_end(&mut output.stdout)
            .unwrap();
        self.0
            .stderr
            .take()
            .unwrap()
            .read_to_end(&mut output.stderr)
            .unwrap();
        output
    }
}

impl Drop for FixtureChild {
    fn drop(&mut self) {
        if matches!(self.0.try_wait(), Ok(None)) {
            let _ = self.0.kill();
            let _ = self.0.wait();
        }
    }
}

fn json_line(bytes: &[u8]) -> Value {
    let mut records = std::str::from_utf8(bytes)
        .unwrap()
        .lines()
        .filter(|line| line.starts_with('{'));
    let record = serde_json::from_str(records.next().expect("missing fixture output")).unwrap();
    assert!(records.next().is_none());
    record
}

fn assert_capabilities(mode: &str, version: &str, capabilities: &[&str]) {
    let output = FixtureChild::spawn(&mut fixture(mode)).finish();
    assert!(output.status.success());
    let manifest = json_line(&output.stdout);
    assert_eq!(
        classify_capabilities(Ok(&serde_json::to_vec(&manifest).unwrap())),
        CapabilityStatus::Usable {
            version: version.into(),
            capabilities: capabilities
                .iter()
                .map(|&identifier| identifier.into())
                .collect(),
        }
    );
    assert_eq!(manifest["capabilities"], json!(capabilities));
}

#[test]
fn cli_with_auto_calibration_and_task_delay_exposes_capabilities() {
    assert_capabilities(
        "current",
        "0.5.0",
        &["init-repo:1", "auto-calibration:1", "task-delay:1"],
    );
}

#[test]
fn cli_040_has_only_the_baseline_capability() {
    assert_capabilities("legacy", "0.4.0", &["init-repo:1"]);
}

#[cfg(any(unix, windows))]
fn exercise_interrupt(mode: &str) -> Output {
    let scratch = tempfile::tempdir().unwrap();
    let mut command = fixture(mode);
    command.env("EVOHARNESS_EXECUTION_FIXTURE_DIR", scratch.path());
    interrupt::configure(&mut command);
    let mut child = FixtureChild::spawn(&mut command);
    assert!(
        wait_until(|| scratch.path().join("ready").is_file()),
        "handler never became ready"
    );
    assert!(child.0.try_wait().unwrap().is_none());
    interrupt::send(child.0.id());
    fs::write(scratch.path().join("release"), b"").unwrap();
    child.finish()
}

#[test]
#[cfg(any(unix, windows))]
fn process_handles_sigint_with_code_130() {
    let output = exercise_interrupt("handle");
    assert_eq!(
        output.status.code(),
        Some(130),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
}

#[test]
#[cfg(any(unix, windows))]
fn process_ignores_sigint_and_continues_execution() {
    let output = exercise_interrupt("ignore");
    assert!(output.status.success());
    assert_eq!(json_line(&output.stdout), json!({"state": "completed"}));
}

#[test]
fn process_exits_before_signal_is_needed() {
    let mut child = FixtureChild::spawn(&mut fixture("exit"));
    assert!(child.finish().status.success());
    assert!(child.0.try_wait().unwrap().unwrap().success());
}

#[test]
fn cli_pauses_between_tasks_and_exposes_sanitized_output() {
    let output = FixtureChild::spawn(
        fixture("pause")
            .env("FIXTURE_PASSWORD", PASSWORD)
            .env("FIXTURE_TOKEN", TOKEN),
    )
    .finish();
    assert!(output.status.success());
    let stdout = json_line(&output.stdout);
    assert_eq!(stdout["tasks"], json!(["first", "second"]));
    assert!(stdout["gapMs"].as_u64().unwrap() >= TASK_DELAY.as_millis() as u64);
    assert_eq!(
        json_line(&output.stderr),
        json!({"message": "task delay applied"})
    );
    for bytes in [&output.stdout, &output.stderr] {
        let text = std::str::from_utf8(bytes).unwrap();
        assert!(
            !text.contains(PASSWORD) && !text.contains(TOKEN),
            "fixture leaked a secret"
        );
    }
}

// The test binary also serves as the CLI fixture, without shell or interpreter dependencies.
#[test]
#[ignore = "subprocess fixture, invoked explicitly by the contract cases"]
fn fixture_process() {
    let mode = env::var("EVOHARNESS_EXECUTION_FIXTURE").unwrap();
    match mode.as_str() {
        "current" | "legacy" => {
            let current = mode == "current";
            let mut capabilities = vec!["init-repo:1"];
            if current {
                capabilities.extend(["auto-calibration:1", "task-delay:1"]);
            }
            println!(
                "{}",
                json!({
                    "contract_version": 1,
                    "product": "evoharness",
                    "version": if current { "0.5.0" } else { "0.4.0" },
                    "capabilities": capabilities,
                })
            );
        }
        #[cfg(any(unix, windows))]
        "handle" | "ignore" => {
            let directory = env::var_os("EVOHARNESS_EXECUTION_FIXTURE_DIR").unwrap();
            let directory = Path::new(&directory);
            interrupt::install(mode == "ignore");
            fs::write(directory.join("ready"), b"").unwrap();
            assert!(wait_until(|| mode == "ignore"
                && interrupt::received()
                && directory.join("release").is_file()));
            println!("{}", json!({"state": "completed"}));
        }
        #[cfg(windows)]
        "send-interrupt" => interrupt::deliver(),
        "exit" => process::exit(0),
        "pause" => {
            let first_task_finished = Instant::now();
            thread::sleep(TASK_DELAY);
            let second_task_started = Instant::now();

            let mut stdout = json!({
                "tasks": ["first", "second"],
                "gapMs": second_task_started.duration_since(first_task_finished).as_millis(),
                "password": env::var("FIXTURE_PASSWORD").unwrap(),
            });
            let mut stderr = json!({
                "message": "task delay applied",
                "token": env::var("FIXTURE_TOKEN").unwrap(),
            });
            // Model the public output of the fixture, using the fields approved for display.
            stdout
                .as_object_mut()
                .unwrap()
                .retain(|key, _| matches!(key.as_str(), "tasks" | "gapMs"));
            stderr
                .as_object_mut()
                .unwrap()
                .retain(|key, _| key == "message");
            println!("{stdout}");
            eprintln!("{stderr}");
        }
        _ => panic!("unknown fixture mode"),
    }
}

#[cfg(unix)]
mod interrupt {
    use super::*;

    use std::sync::atomic::{AtomicBool, Ordering};

    const SIGINT: i32 = 2;
    static RECEIVED: AtomicBool = AtomicBool::new(false);

    unsafe extern "C" {
        fn signal(number: i32, handler: extern "C" fn(i32)) -> usize;
        fn kill(pid: i32, number: i32) -> i32;
        fn _exit(status: i32) -> !;
    }

    extern "C" fn stop(_: i32) {
        unsafe { _exit(130) }
    }

    extern "C" fn ignore(_: i32) {
        RECEIVED.store(true, Ordering::Release);
    }

    pub(super) fn received() -> bool {
        RECEIVED.load(Ordering::Acquire)
    }

    pub(super) fn configure(_: &mut Command) {}

    pub(super) fn install(ignored: bool) {
        assert_ne!(
            unsafe { signal(SIGINT, if ignored { ignore } else { stop }) },
            usize::MAX
        );
    }

    pub(super) fn send(pid: u32) {
        assert_eq!(unsafe { kill(i32::try_from(pid).unwrap(), SIGINT) }, 0);
    }
}

#[cfg(windows)]
mod interrupt {
    use super::*;
    use std::{
        os::windows::process::CommandExt,
        sync::atomic::{AtomicBool, Ordering},
    };

    const CTRL_BREAK_EVENT: u32 = 1;
    const CREATE_NEW_CONSOLE: u32 = 0x10;
    static RECEIVED: AtomicBool = AtomicBool::new(false);

    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn AttachConsole(pid: u32) -> i32;
        fn FreeConsole() -> i32;
        fn GenerateConsoleCtrlEvent(event: u32, group: u32) -> i32;
        fn SetConsoleCtrlHandler(handler: Option<extern "system" fn(u32) -> i32>, add: i32) -> i32;
        fn ExitProcess(status: u32) -> !;
    }

    extern "system" fn stop(event: u32) -> i32 {
        if event == CTRL_BREAK_EVENT {
            unsafe { ExitProcess(130) }
        }
        0
    }

    extern "system" fn ignore(event: u32) -> i32 {
        if event == CTRL_BREAK_EVENT {
            RECEIVED.store(true, Ordering::Release);
            return 1;
        }
        0
    }

    pub(super) fn configure(command: &mut Command) {
        command.creation_flags(CREATE_NEW_CONSOLE);
    }

    pub(super) fn install(ignored: bool) {
        assert_ne!(
            unsafe { SetConsoleCtrlHandler(Some(if ignored { ignore } else { stop }), 1) },
            0
        );
    }

    pub(super) fn send(pid: u32) {
        let mut sender = fixture("send-interrupt");
        sender.env("EVOHARNESS_EXECUTION_FIXTURE_PID", pid.to_string());
        let output = FixtureChild::spawn(&mut sender).finish();
        assert!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
    }

    pub(super) fn deliver() {
        let pid = env::var("EVOHARNESS_EXECUTION_FIXTURE_PID")
            .unwrap()
            .parse()
            .unwrap();
        unsafe {
            FreeConsole();
            assert_ne!(AttachConsole(pid), 0, "{}", std::io::Error::last_os_error());
            assert_ne!(SetConsoleCtrlHandler(Some(ignore), 1), 0);
            assert_ne!(GenerateConsoleCtrlEvent(CTRL_BREAK_EVENT, 0), 0);
        }
    }

    pub(super) fn received() -> bool {
        RECEIVED.load(Ordering::Acquire)
    }
}
