use crate::integrations::execution::{ExecutionMonitor, ExecutionProcess};
use serde_json::{Value, json, to_value};
use std::{fs, process::Command, time::Duration};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

const STATE_EVENT: &str = "desktop://execution-state";
const PROGRESS_EVENT: &str = "desktop://execution-progress";

fn assert_progress_unavailable(status: &Value) {
    for field in ["currentTask", "currentPhase", "attempts", "results"] {
        assert!(status[field].is_null(), "{field} has no evidence: {status}");
    }
}

#[test]
fn b13_tracks_process_and_report_changes() {
    let project = tempfile::tempdir().unwrap();
    let harness = project.path().join(".harness");
    fs::create_dir(&harness).unwrap();
    let log = harness.join("run_log.json");
    let started_at = OffsetDateTime::now_utc();
    let mut command = Command::new(std::env::var_os("T015_CLI").unwrap());
    command.current_dir(project.path()).arg("run");
    let mut process = ExecutionProcess::spawn(command).unwrap();
    let mut monitor = ExecutionMonitor::new("project-b13", project.path(), started_at);

    let mut events = Vec::new();
    let mut emit = |name: &str, payload: Value| events.push((name.to_owned(), payload));
    let status = to_value(monitor.poll(None, &mut emit).unwrap()).unwrap();
    assert_eq!(status["state"], "unavailable");
    assert_progress_unavailable(&status);

    let status = to_value(monitor.poll(Some(&mut process), &mut emit).unwrap()).unwrap();
    assert_eq!(status["state"], "active");
    assert_progress_unavailable(&status);

    fs::write(&log, b"{ invalid JSON").unwrap();
    let status = to_value(monitor.poll(Some(&mut process), &mut emit).unwrap()).unwrap();
    assert_eq!(status["state"], "active");
    assert_progress_unavailable(&status);
    assert_eq!(
        events.iter().filter(|(name, _)| name == STATE_EVENT).last().unwrap().1["state"],
        "active"
    );
    assert!(events.iter().all(|(name, _)| name != PROGRESS_EVENT));
    events.clear();

    let now = OffsetDateTime::now_utc();
    let run_format = time::format_description::parse_borrowed::<2>(
        "[year][month][day]T[hour][minute][second][subsecond digits:6]Z",
    )
    .unwrap();
    let run_id = format!(
        "{}-{}",
        now.format(&run_format).unwrap(),
        uuid::Uuid::new_v4().simple(),
    );
    fs::write(
        &log,
        json!({
            "schema_version": 1,
            "run_id": run_id,
            "timestamp_utc": now.format(&Rfc3339).unwrap(),
            "config": {},
            "summary": {"total_tasks": 1, "passed_tasks": 1, "total_attempts": 2},
            "results": [{
                "task_id": "T021",
                "title": "Verified task",
                "status": "PASSED",
                "attempts": [
                    {"attempt": 1, "passed": false, "phase": "implementation", "stage_failed": "acceptance"},
                    {"attempt": 2, "passed": true, "phase": "implementation"}
                ]
            }]
        })
        .to_string(),
    )
    .unwrap();
    fs::write(project.path().join("finish"), b"").unwrap();
    assert_eq!(process.wait_timeout(Duration::from_secs(5)).unwrap(), Some(0));

    let mut emit = |name: &str, payload: Value| events.push((name.to_owned(), payload));
    let status = to_value(monitor.poll(Some(&mut process), &mut emit).unwrap()).unwrap();
    assert_eq!(status["state"], "completed");
    assert_eq!(status["runId"], run_id);
    assert!(status["currentTask"].is_null());
    assert!(status["currentPhase"].is_null());
    assert_eq!(status["results"][0]["taskId"], "T021");
    assert_eq!(status["results"][0]["status"], "PASSED");
    assert_eq!(status["attempts"][0]["passed"], false);
    assert_eq!(status["attempts"][1]["attempt"], 2);
    assert_eq!(status["attempts"][1]["passed"], true);
    assert_eq!(to_value(monitor.poll(Some(&mut process), &mut emit).unwrap()).unwrap(), status);

    for expected in [STATE_EVENT, PROGRESS_EVENT] {
        let matching: Vec<_> = events.iter().filter(|(name, _)| name == expected).collect();
        assert_eq!(matching.len(), 1, "{expected}: {events:?}");
        assert_eq!(matching[0].1["projectId"], "project-b13");
        assert_eq!(matching[0].1["runId"], run_id);
    }
    let completed = events.iter().find(|(name, _)| name == STATE_EVENT).unwrap();
    assert_eq!(completed.1["state"], "completed");
}
