use evoharness_desktop::storage::execution_documents::{
    ExecutionLock, ExecutionState, validate_active_locks,
};

// Wire format and invariants: specs/002-execucao-segura-bandeja/data-model.md.
const ACTIVE: &str = "kind: execution-state
schema_version: 1
project_id: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
run_id: run-a
status: active
started_at: 2026-12-06T10:00:00Z
finished_at: null
exit_code: null
lock:
  pid: 100
  cli_pid: 200
  cli_started_at: 2026-12-06T10:00:01Z
  project_id: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
  run_id: run-a
  started_at: 2026-12-06T10:00:00Z
";

const LOCK: &str = "kind: execution-lock
schema_version: 1
app_pid: 100
project_id: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
run_id: run-a
cli_pid: 200
cli_started_at: 2026-12-06T10:00:01Z
started_at: 2026-12-06T10:00:00Z
";

fn terminal(status: &str, exit_code: &str) -> String {
    ACTIVE
        .split_once("lock:")
        .unwrap()
        .0
        .replace("status: active", &format!("status: {status}"))
        .replace("finished_at: null", "finished_at: 2026-12-06T10:01:00Z")
        .replace("exit_code: null", &format!("exit_code: {exit_code}"))
        + "lock: null\n"
}

fn yaml(bytes: &[u8]) -> serde_yaml::Value {
    serde_yaml::from_slice(bytes).unwrap()
}

#[test]
fn yaml_round_trip_preserves_fields() {
    for source in [ACTIVE, &terminal("completed", "0"), &terminal("interrupted", "null")] {
        let state = ExecutionState::decode(source.as_bytes()).unwrap();
        assert_eq!(yaml(&state.encode().unwrap()), yaml(source.as_bytes()));
    }
    let lock = ExecutionLock::decode(LOCK.as_bytes()).unwrap();
    assert_eq!(yaml(&lock.encode().unwrap()), yaml(LOCK.as_bytes()));
}

#[test]
fn rejects_invalid_lock() {
    let no_lock = ACTIVE.split_once("lock:").unwrap().0.to_owned() + "lock: null\n";
    for invalid in [
        no_lock,
        ACTIVE.replace("pid: 100", "pid: null"),
        ACTIVE.replace("cli_started_at: 2026-12-06T10:00:01Z", "cli_started_at: null"),
    ] {
        assert!(ExecutionState::decode(invalid.as_bytes()).is_err(), "{invalid}");
    }
    let invalid = LOCK.replace("cli_pid: 200", "cli_pid: null");
    assert!(ExecutionLock::decode(invalid.as_bytes()).is_err());
}

#[test]
fn rejects_active_locks_across_projects() {
    let first = ExecutionState::decode(ACTIVE.as_bytes()).unwrap();
    let second_source = ACTIVE
        .replace("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb")
        .replace("run-a", "run-b");
    let second = ExecutionState::decode(second_source.as_bytes()).unwrap();
    let finished = ExecutionState::decode(terminal("completed", "0").as_bytes()).unwrap();
    assert!(validate_active_locks(&[&first]).is_ok());
    assert!(validate_active_locks(&[&finished, &second]).is_ok());
    assert!(validate_active_locks(&[&first, &second]).is_err());
}

#[test]
fn validates_state_transitions() {
    let active = ExecutionState::decode(ACTIVE.as_bytes()).unwrap();
    for (status, exit_code) in [("completed", "0"), ("failed", "1"), ("interrupted", "null")] {
        let source = terminal(status, exit_code);
        let finished = ExecutionState::decode(source.as_bytes()).unwrap();
        assert!(active.validate_transition(&finished).is_ok(), "{status}");
        assert!(finished.validate_transition(&active).is_err(), "{status}");
        let unverified = source.replace("finished_at: 2026-12-06T10:01:00Z", "finished_at: null");
        assert!(ExecutionState::decode(unverified.as_bytes()).is_err(), "{status}");
    }
}
