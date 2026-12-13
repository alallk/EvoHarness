use crate::{
    domain::{
        execution_control::ExecutionControl,
        onboarding::{Desktop, project_target},
    },
    integrations::execution::running_since,
    storage::{
        documents::{Document, Mode},
        execution_documents::{EXECUTION_STATE_FILENAME, ExecutionLock, ExecutionState},
    },
};
use serde_json::{Value, json, to_value};
use std::{
    fs,
    path::PathBuf,
    process::{Child, Command},
};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

struct Cli(Child);

impl Drop for Cli {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

struct Scenario {
    scratch: tempfile::TempDir,
    project_id: String,
    repository: PathBuf,
    run_id: String,
}

fn report_id() -> String {
    let format = time::format_description::parse_borrowed::<2>(
        "[year][month][day]T[hour][minute][second][subsecond digits:6]Z",
    )
    .unwrap();
    let stamp = OffsetDateTime::now_utc().format(&format).unwrap();
    format!("{stamp}-{}", uuid::Uuid::new_v4().simple())
}

impl Scenario {
    fn new() -> Self {
        let scratch = tempfile::tempdir().unwrap();
        let repository = scratch.path().join("repository");
        assert!(
            Command::new("git")
                .args(["init", "--quiet"])
                .arg(&repository)
                .status()
                .unwrap()
                .success()
        );
        let desktop = Desktop::new(Some(scratch.path().to_owned()));
        let (mut project, revision) = desktop.register("T021", Mode::Skill, &repository).unwrap();
        project.mode = Mode::Cli;
        let target = project_target(&project.id).unwrap();
        desktop
            .transaction()
            .unwrap()
            .commit(
                target.path(),
                &target.backup_group(),
                Some(revision),
                &Document::new(project.clone()),
                OffsetDateTime::now_utc(),
            )
            .unwrap();
        fs::create_dir_all(repository.join(".harness")).unwrap();
        Self {
            scratch,
            project_id: project.id,
            repository,
            run_id: report_id(),
        }
    }

    fn root(&self) -> PathBuf {
        self.scratch.path().join("EvoHarness").join("Desktop")
    }

    fn launch_and_record(&self, stale_identity: bool) -> Cli {
        let mut lock = ExecutionLock::new(
            std::process::id(),
            self.project_id.clone(),
            self.run_id.clone(),
            OffsetDateTime::now_utc().format(&Rfc3339).unwrap(),
        );
        let cli = Cli(Command::new(std::env::var_os("T021_CLI").unwrap())
            .current_dir(&self.repository)
            .arg("run")
            .spawn()
            .unwrap());
        lock.cli_pid = Some(cli.0.id());
        let actual_start = running_since(cli.0.id()).expect("fixture CLI process must be live");
        lock.cli_started_at = Some(if stale_identity {
            "2000-01-01T00:00:00Z".into()
        } else {
            actual_start
        });
        ExecutionControl::new(&self.root())
            .reserve(&lock, running_since)
            .unwrap();
        cli
    }

    fn status_on_reopen(&self) -> Value {
        // Recreate the domain service so the query has no in-memory process or exit code.
        let reopened = Desktop::new(Some(self.scratch.path().to_owned()));
        to_value(reopened.execution_status(&self.project_id).unwrap()).unwrap()
    }

    fn write_report(&self, run_id: &str, outcome: &str) {
        let report = json!({
            "schema_version": 1,
            "run_id": run_id,
            "timestamp_utc": OffsetDateTime::now_utc().format(&Rfc3339).unwrap(),
            "summary": {
                "total_tasks": 1,
                "passed_tasks": usize::from(outcome == "PASSED"),
                "total_attempts": 0
            },
            "results": [{"task_id": "T021", "status": outcome, "attempts": []}]
        });
        fs::write(
            self.repository.join(".harness/run_log.json"),
            report.to_string(),
        )
        .unwrap();
    }

    fn assert_status(&self, status: &Value, expected: &str, criterion: &str) {
        assert_eq!(status["state"], expected, "{criterion}: {status}");
        assert_eq!(
            status["projectId"], self.project_id,
            "{criterion}: {status}"
        );
        assert_eq!(status["runId"], self.run_id, "{criterion}: {status}");
    }
}

#[test]
fn b22_recovers_live_round() {
    let scenario = Scenario::new();
    let _cli = scenario.launch_and_record(false);
    let status = scenario.status_on_reopen();
    scenario.assert_status(&status, "active", "B22");
    assert_eq!(status["evidenceSource"], "process");
}

#[test]
fn b23_recovers_terminal_report() {
    for (outcome, expected) in [
        ("PASSED", "completed"),
        ("FAILED", "failed"),
        ("INTERRUPTED", "interrupted"),
    ] {
        let scenario = Scenario::new();
        drop(scenario.launch_and_record(false));
        let index = scenario
            .root()
            .join("projects")
            .join(&scenario.project_id)
            .join(EXECUTION_STATE_FILENAME);
        let stored = ExecutionState::decode(&fs::read(index).unwrap()).unwrap();
        assert!(
            stored.exit_code.is_none(),
            "B23: fixture must have no recorded exit code"
        );
        scenario.write_report(&scenario.run_id, outcome);

        let status = scenario.status_on_reopen();
        scenario.assert_status(&status, expected, "B23");
        assert_eq!(status["results"][0]["taskId"], "T021", "B23: {status}");
        assert_eq!(status["results"][0]["status"], outcome, "B23: {status}");
    }
}

#[test]
fn b24_rejects_unverified_evidence() {
    let scenario = Scenario::new();
    let _cli = scenario.launch_and_record(true);
    let assert_unavailable = |input: &str| {
        let status = scenario.status_on_reopen();
        assert_eq!(status["state"], "unavailable", "B24 ({input}): {status}");
        assert!(status["results"].is_null(), "B24 ({input}): {status}");
    };
    assert_unavailable("PID with a different creation time");

    let log = scenario.repository.join(".harness/run_log.json");
    fs::write(log, "{ malformed").unwrap();
    assert_unavailable("unreadable report");

    scenario.write_report(&report_id(), "PASSED");
    assert_unavailable("terminal report from another round");
}
