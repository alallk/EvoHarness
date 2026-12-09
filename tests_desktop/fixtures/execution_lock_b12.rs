use evoharness_desktop::{
    domain::execution_control::{ExecutionControl, StartError},
    storage::execution_documents::{ExecutionLock, ExecutionState, ExecutionStatus},
};
use std::fs;

const PROJECT_A: &str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const PROJECT_B: &str = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
const STARTED: &str = "2026-12-06T10:00:00Z";
const CLI_STARTED: &str = "2026-12-06T10:00:01Z";
const FINISHED: &str = "2026-12-06T10:00:02Z";

fn execution(project: &str, run: &str, cli_pid: u32) -> ExecutionLock {
    let mut lock = ExecutionLock::new(100, project.into(), run.into(), STARTED.into());
    lock.cli_pid = Some(cli_pid);
    lock.cli_started_at = Some(CLI_STARTED.into());
    lock
}

#[test]
fn b12_global_lock_survives_reopen_and_only_matching_completion_releases_it() {
    let storage = tempfile::tempdir().unwrap();
    let root = storage.path();
    let lock_path = root.join("execution.lock");
    let index_path = root.join("projects").join(PROJECT_A).join("execution-state.yaml");
    let first = execution(PROJECT_A, "run-a", 200);
    let next = execution(PROJECT_B, "run-b", 201);

    {
        let control = ExecutionControl::new(root);
        control
            .reserve(&first, |_| panic!("no prior execution to probe"))
            .unwrap();
        assert_eq!(ExecutionLock::decode(&fs::read(&lock_path).unwrap()).unwrap(), first);
        let index = ExecutionState::decode(&fs::read(&index_path).unwrap()).unwrap();
        assert_eq!(index.status, ExecutionStatus::Active);
        assert_eq!(index.run_id.as_deref(), Some("run-a"));
    }

    // Dropping and reopening the controller models leaving the execution running.
    let original = fs::read(&lock_path).unwrap();
    let control = ExecutionControl::new(root);
    let active = control.reserve(&next, |pid| {
        assert_eq!(pid, 200);
        Some(CLI_STARTED.into())
    });
    assert!(matches!(active, Err(StartError::Active(lock)) if lock == first));
    assert_eq!(fs::read(&lock_path).unwrap(), original);

    let reused_pid = control.reserve(&next, |pid| {
        assert_eq!(pid, 200);
        Some(FINISHED.into())
    });
    assert!(matches!(reused_pid, Err(StartError::Unverified)));
    assert!(matches!(control.reserve(&next, |_| None), Err(StartError::Unverified)));
    assert_eq!(fs::read(&lock_path).unwrap(), original);

    // The caller supplies independently verified terminal evidence for the run.
    let mut terminal = ExecutionState::new(PROJECT_A.into());
    terminal.run_id = Some("other-run".into());
    terminal.status = ExecutionStatus::Completed;
    terminal.started_at = Some(STARTED.into());
    terminal.finished_at = Some(FINISHED.into());
    assert!(control.confirm_completion(&terminal).is_err());
    assert_eq!(fs::read(&lock_path).unwrap(), original);

    terminal.run_id = Some("run-a".into());
    control.confirm_completion(&terminal).unwrap();
    assert!(!lock_path.exists());
    assert_eq!(ExecutionState::decode(&fs::read(&index_path).unwrap()).unwrap(), terminal);

    control
        .reserve(&next, |_| panic!("the completed lock was released"))
        .unwrap();
    assert_eq!(ExecutionLock::decode(&fs::read(&lock_path).unwrap()).unwrap(), next);
}
