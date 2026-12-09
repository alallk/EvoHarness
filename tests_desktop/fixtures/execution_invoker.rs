use evoharness_desktop::integrations::execution::ExecutionProcess;
use std::fs;
use std::path::Path;
use std::process::Command;
use std::thread;
use std::time::{Duration, Instant};

// Each member of the tree appends heartbeats independently. The deadline also
// bounds the lifetime of any processes left behind by a broken invoker.
const TREE: &str = r#"
import pathlib
import subprocess
import sys
import time

level = int(sys.argv[1])
if level < 2:
    subprocess.Popen([sys.executable, "-c", sys.argv[2], str(level + 1), sys.argv[2]])
deadline = time.monotonic() + 20
while time.monotonic() < deadline and not pathlib.Path("stop").exists():
    with open(f"heartbeat-{level}", "ab") as heartbeat:
        heartbeat.write(b".")
    time.sleep(0.025)
"#;

fn python(project: &Path) -> Command {
    let mut command = Command::new(std::env::var_os("T003_PYTHON").unwrap());
    command.current_dir(project);
    command
}

fn tree(project: &Path) -> ExecutionProcess {
    let mut command = python(project);
    command.args(["-c", TREE, "0", TREE]);
    ExecutionProcess::spawn(command).unwrap()
}

fn heartbeats(project: &Path) -> [u64; 3] {
    std::array::from_fn(|level| {
        fs::metadata(project.join(format!("heartbeat-{level}")))
            .map(|metadata| metadata.len())
            .unwrap_or(0)
    })
}

fn wait_until_tree_is_running(project: &Path) -> [u64; 3] {
    let deadline = Instant::now() + Duration::from_secs(5);
    loop {
        let beats = heartbeats(project);
        if beats.iter().all(|&count| count >= 2) {
            return beats;
        }
        assert!(Instant::now() < deadline, "tree failed to start: {beats:?}");
        thread::sleep(Duration::from_millis(10));
    }
}

#[test]
fn launches_in_the_project_directory() {
    let project = tempfile::tempdir().unwrap();
    let mut command = python(project.path());
    command.args(["-c", "from pathlib import Path; Path('cwd-proof').write_bytes(b'ok')"]);
    let mut process = ExecutionProcess::spawn(command).unwrap();
    assert_eq!(process.wait_timeout(Duration::from_secs(5)).unwrap(), Some(0));
    assert_eq!(fs::read(project.path().join("cwd-proof")).unwrap(), b"ok");
}

#[test]
fn captures_the_child_exit_code() {
    let project = tempfile::tempdir().unwrap();
    let mut command = python(project.path());
    command.args(["-c", "raise SystemExit(37)"]);
    let mut process = ExecutionProcess::spawn(command).unwrap();
    assert_eq!(process.wait_timeout(Duration::from_secs(5)).unwrap(), Some(37));
}

#[test]
fn closing_the_handle_ends_the_entire_tree() {
    let project = tempfile::tempdir().unwrap();
    let process = tree(project.path());
    wait_until_tree_is_running(project.path());
    drop(process);

    thread::sleep(Duration::from_millis(250));
    let after_close = heartbeats(project.path());
    thread::sleep(Duration::from_millis(500));
    let later = heartbeats(project.path());
    fs::write(project.path().join("stop"), b"").unwrap();
    assert_eq!(after_close, later, "heartbeat continued after closing the handle");
}

#[test]
fn waiting_for_shutdown_respects_the_timeout() {
    let project = tempfile::tempdir().unwrap();
    let mut process = tree(project.path());
    wait_until_tree_is_running(project.path());

    let timeout = Duration::from_millis(200);
    let start = Instant::now();
    let status = process.wait_timeout(timeout).unwrap();
    let elapsed = start.elapsed();
    fs::write(project.path().join("stop"), b"").unwrap();

    assert_eq!(status, None);
    assert!(elapsed >= timeout, "wait returned early after {elapsed:?}");
    assert!(elapsed < Duration::from_secs(2), "wait overran: {elapsed:?}");
    assert_eq!(process.wait_timeout(Duration::from_secs(5)).unwrap(), Some(0));
}
