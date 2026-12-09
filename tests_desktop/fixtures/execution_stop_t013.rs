use crate::{
    domain::onboarding::{Desktop, project_target},
    storage::documents::{Document, Mode, ProfileValues},
};
use serde_json::{Value, json};
use std::{
    fs,
    path::{Path, PathBuf},
    process::Command,
    thread,
    time::{Duration, Instant},
};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

const WAIT: Duration = Duration::from_secs(5);
const TASKS: &str = "- [x] T001 Approved\n- [ ] T002 Pending\n- [ ] T003 Next\n";

struct Scenario {
    desktop: Desktop,
    project: String,
    repository: PathBuf,
    _scratch: tempfile::TempDir,
}

impl Scenario {
    fn start(mode: &str) -> Self {
        let scratch = tempfile::tempdir().unwrap();
        let repository = scratch.path().join("project");
        assert!(
            Command::new("git")
                .args(["init", "--quiet"])
                .arg(&repository)
                .status()
                .unwrap()
                .success()
        );
        fs::create_dir(repository.join(".harness")).unwrap();
        fs::write(repository.join("mode"), mode).unwrap();
        fs::write(repository.join("tasks.md"), TASKS).unwrap();

        let desktop = Desktop::new(Some(scratch.path().join("config")));
        let (mut settings, _) = desktop.settings().unwrap();
        settings.cli_path = Some(std::env::var_os("T013_CLI").unwrap().into());
        desktop.save_settings(settings, None).unwrap();
        let (mut project, revision) = desktop
            .register("project", Mode::Skill, &repository)
            .unwrap();
        // Model an already initialized CLI project, as in the execution-start acceptance.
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

        let explicit = ProfileValues {
            task_delay_sec: (mode == "pause").then_some(60),
            ..ProfileValues::default()
        };
        let prepared = desktop
            .prepare_with_installed_cli(&project.id, &explicit, &["--speckit"])
            .unwrap();
        assert!(prepared.block_reason.is_none());
        desktop
            .start_execution(&project.id, &prepared.preparation_id)
            .unwrap();

        let scenario = Self {
            desktop,
            project: project.id,
            repository,
            _scratch: scratch,
        };
        wait_for(&scenario.repository.join("ready"));

        let mut results = vec![json!({
            "task_id": "T001", "task_title": "Approved", "status": "PASSED", "attempts": []
        })];
        let interrupted = mode != "pause";
        if interrupted {
            results.push(json!({
                "task_id": "T002", "task_title": "Pending", "status": "INTERRUPTED", "attempts": []
            }));
        }
        let timestamp = OffsetDateTime::now_utc();
        let run_format = time::format_description::parse_borrowed::<2>(
            "[year][month][day]T[hour][minute][second][subsecond digits:6]Z",
        )
        .unwrap();
        let run_timestamp = timestamp.format(&run_format).unwrap();
        let report = json!({
            "schema_version": 1,
            "run_id": format!("{}-{}", run_timestamp, uuid::Uuid::new_v4().simple()),
            "timestamp_utc": timestamp.format(&Rfc3339).unwrap(),
            "config": {},
            "summary": {
                "total_tasks": results.len(),
                "passed_tasks": 1,
                "interrupted_tasks": usize::from(interrupted)
            },
            "results": results
        });
        fs::write(
            scenario.repository.join("terminal-report.json"),
            report.to_string(),
        )
        .unwrap();
        scenario
    }

    fn log(&self) -> Value {
        serde_json::from_slice(&fs::read(self.repository.join(".harness/run_log.json")).unwrap())
            .unwrap()
    }

    fn assert_source_preserved(&self) {
        assert_eq!(
            fs::read_to_string(self.repository.join("tasks.md")).unwrap(),
            TASKS
        );
    }
}

impl Drop for Scenario {
    fn drop(&mut self) {
        let _ = fs::write(self.repository.join("release"), b"");
    }
}

fn wait_for(path: &Path) {
    let deadline = Instant::now() + WAIT;
    while !path.is_file() {
        assert!(
            Instant::now() < deadline,
            "fixture did not publish {}",
            path.display()
        );
        thread::sleep(Duration::from_millis(5));
    }
}

#[test]
fn b14_interrupts_the_cli_and_descendant_and_verifies_the_active_task() {
    use crate::domain::execution_control::StopOutcome;

    let scenario = Scenario::start("active");
    let stop = scenario
        .desktop
        .stop_execution(&scenario.project, WAIT)
        .unwrap();
    assert!(stop.verified);
    assert!(matches!(stop.outcome, StopOutcome::TaskInterrupted));
    assert!(scenario.repository.join("cli-interrupted").is_file());
    assert!(scenario.repository.join("descendant-interrupted").is_file());
    assert_eq!(scenario.log()["results"][0]["status"], "PASSED");
    assert_eq!(scenario.log()["results"][1]["status"], "INTERRUPTED");
    scenario.assert_source_preserved();
}

#[test]
fn b15_exit_130_without_terminal_report_is_unverified() {
    use crate::domain::execution_control::StopOutcome;

    let scenario = Scenario::start("missing-log");
    let stop = scenario
        .desktop
        .stop_execution(&scenario.project, WAIT)
        .unwrap();
    assert!(scenario.repository.join("cli-interrupted").is_file());
    assert!(!scenario.repository.join(".harness/run_log.json").exists());
    assert!(!stop.verified);
    assert!(matches!(stop.outcome, StopOutcome::Unverified));
}

#[test]
fn b15_terminal_report_with_wrong_exit_code_is_unverified() {
    use crate::domain::execution_control::StopOutcome;

    let scenario = Scenario::start("wrong-exit");
    let stop = scenario
        .desktop
        .stop_execution(&scenario.project, WAIT)
        .unwrap();
    assert_eq!(scenario.log()["summary"]["interrupted_tasks"], 1);
    assert!(!stop.verified);
    assert!(matches!(stop.outcome, StopOutcome::Unverified));
}

#[test]
fn b15_wait_for_exit_is_bounded_by_the_configured_timeout() {
    use crate::domain::execution_control::StopOutcome;

    let scenario = Scenario::start("timeout");
    let timeout = Duration::from_millis(400);
    let start = Instant::now();
    let stop = scenario
        .desktop
        .stop_execution(&scenario.project, timeout)
        .unwrap();
    let elapsed = start.elapsed();
    assert!(
        elapsed >= timeout && elapsed < timeout + Duration::from_secs(1),
        "stop took {elapsed:?}"
    );
    wait_for(&scenario.repository.join("cli-interrupted"));
    assert!(!scenario.repository.join(".harness/run_log.json").exists());
    assert!(!stop.verified);
    assert!(matches!(stop.outcome, StopOutcome::Unverified));
}

#[test]
fn b16_verifies_the_batch_stopped_during_pause_before_another_task() {
    use crate::domain::execution_control::StopOutcome;

    let scenario = Scenario::start("pause");
    let stop = scenario
        .desktop
        .stop_execution(&scenario.project, WAIT)
        .unwrap();
    assert!(stop.verified);
    assert!(matches!(stop.outcome, StopOutcome::PauseInterrupted));
    assert!(scenario.repository.join("cli-interrupted").is_file());
    let log = scenario.log();
    assert_eq!(log["summary"]["interrupted_tasks"], 0);
    let results = log["results"].as_array().unwrap();
    assert_eq!(results.len(), 1);
    assert_eq!(results[0]["task_id"], "T001");
    assert_eq!(results[0]["status"], "PASSED");
    scenario.assert_source_preserved();
}
