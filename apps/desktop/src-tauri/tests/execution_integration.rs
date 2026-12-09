#![cfg(any(target_os = "windows", target_os = "linux"))]
#![allow(dead_code)]

// Compile the application modules in this target to exercise crate-private entry
// points without exposing them in the Desktop's public API.
#[path = "../src/domain/mod.rs"]
mod domain;
#[path = "../src/integrations/mod.rs"]
mod integrations;
#[path = "../src/ipc/mod.rs"]
mod ipc;
#[path = "../src/storage/mod.rs"]
mod storage;

#[path = "../../../../tests_desktop/fixtures/execution_preparation_t009.rs"]
mod preview;
#[path = "../../../../tests_desktop/fixtures/execution_preparation_t007.rs"]
mod profiles;
#[path = "../../../../tests_desktop/fixtures/skill_execution_b12.rs"]
mod skill_lock;
#[path = "../../../../tests_desktop/fixtures/execution_preparation_t008.rs"]
mod validation;
mod start {
    use super::fixture_std as std;
    include!("../../../../tests_desktop/fixtures/execution_start_t012.rs");
}
mod monitoring {
    use super::fixture_std as std;
    include!("../../../../tests_desktop/fixtures/execution_monitor_t015.rs");
}
mod reconciliation {
    use super::fixture_std as std;
    include!("../../../../tests_desktop/fixtures/execution_reconciliation_t021.rs");
}
mod stop {
    use super::fixture_std as std;
    include!("../../../../tests_desktop/fixtures/execution_stop_t013.rs");
    include!("../../../../tests_desktop/fixtures/execution_resume_t014.rs");
    use crate::domain::tray::{ExitChoice, ExitDecision, begin_exit, resolve_exit};

    #[test]
    fn b18_tray_keeps_tracking_when_window_closes_and_reopens() {
        use crate::ipc::execution::TrayState;

        let scenario = Scenario::start("exit-continuity");
        let before =
            serde_json::to_value(scenario.desktop.active_execution_status().unwrap()).unwrap();
        assert_eq!(before["state"], "active");
        for visible in [true, false, true] {
            assert_eq!(
                serde_json::to_value(TrayState::observe(&scenario.desktop, visible)).unwrap(),
                json!({"windowVisible": visible, "activeExecution": true}),
            );
            let tracked =
                serde_json::to_value(scenario.desktop.active_execution_status().unwrap()).unwrap();
            assert_eq!(tracked["runId"], before["runId"]);
        }
    }

    #[test]
    fn b19_cancel_exit_keeps_the_execution_active() {
        let scenario = Scenario::start("exit-continuity");
        let mut pending = false;
        assert!(begin_exit(&scenario.desktop, &mut pending) == ExitDecision::ChoicePending);
        assert!(pending);
        assert!(
            resolve_exit(&scenario.desktop, &mut pending, ExitChoice::Cancel, WAIT)
                == ExitDecision::Cancelled
        );
        assert!(!pending);
        assert!(
            scenario
                .desktop
                .active_execution_status()
                .unwrap()
                .is_some()
        );
        assert!(!scenario.repository.join("cli-interrupted").exists());
    }

    #[test]
    fn b20_leave_running_preserves_the_global_lock_after_exit() {
        use crate::domain::execution_control::StartError;

        let mut scenario = Scenario::start("exit-continuity");
        let base = scenario._scratch.path().join("config");
        let lock = base.join("EvoHarness/Desktop/execution.lock");
        let original_lock = fs::read(&lock).unwrap();
        let mut pending = false;
        assert!(begin_exit(&scenario.desktop, &mut pending) == ExitDecision::ChoicePending);
        assert!(
            resolve_exit(
                &scenario.desktop,
                &mut pending,
                ExitChoice::LeaveRunning,
                WAIT
            ) == ExitDecision::Exiting
        );
        assert!(!pending);

        let reopened = Desktop::new(Some(base));
        drop(std::mem::replace(&mut scenario.desktop, reopened));
        assert_eq!(fs::read(&lock).unwrap(), original_lock);
        fs::write(scenario.repository.join("probe-cli"), "after-exit").unwrap();
        let response = scenario.repository.join("cli-response");
        wait_for(&response);
        assert_eq!(fs::read_to_string(response).unwrap(), "after-exit");

        let other = scenario._scratch.path().join("other");
        assert!(
            Command::new("git")
                .args(["init", "--quiet"])
                .arg(&other)
                .status()
                .unwrap()
                .success()
        );
        let (other, _) = scenario
            .desktop
            .register("Other project", Mode::Skill, &other)
            .unwrap();
        assert!(
            matches!(scenario.desktop.start_execution(&other.id, "unused"),
            Err(StartError::Active(active)) if active.project_id == scenario.project)
        );
        let status = serde_json::to_value(scenario.desktop.execution_on_reopen()).unwrap();
        assert_eq!(status["state"], "active");
        assert_eq!(status["projectId"], scenario.project);
    }

    #[test]
    fn b21_unverified_stop_keeps_exit_choice_pending() {
        let scenario = Scenario::start("exit-continuity");
        let mut pending = false;
        assert!(begin_exit(&scenario.desktop, &mut pending) == ExitDecision::ChoicePending);
        assert!(
            resolve_exit(
                &scenario.desktop,
                &mut pending,
                ExitChoice::StopAndWait,
                WAIT
            ) == ExitDecision::Unverified
        );
        assert!(scenario.repository.join("cli-interrupted").is_file());
        assert!(pending);
        assert!(
            resolve_exit(&scenario.desktop, &mut pending, ExitChoice::Cancel, WAIT)
                == ExitDecision::Cancelled
        );
        assert!(!pending);
    }
}

use serde_json::{Value, json, to_value};
use std::{
    fs,
    path::{Path, PathBuf},
    process::Command,
};
use tempfile::TempDir;

// Supply the executables that the standalone acceptance runners normally pass
// via environment variables, without mutating the test process environment.
mod fixture_std {
    pub use std::*;
    pub mod env {
        pub fn var_os(name: &str) -> Option<std::ffi::OsString> {
            super::super::CLI_FIXTURES.with_borrow_mut(|fixtures| {
                let (source, name) = match name {
                    "T013_CLI" => ("execution_stop_cli.rs", "stop"),
                    "T012_CLI" | "T015_CLI" | "T021_CLI" => ("execution_start_cli.rs", "start"),
                    other => panic!("unknown CLI fixture {other}"),
                };
                let path = fixtures.1.entry(name).or_insert_with(|| {
                    super::super::compile_fixture(fixtures.0.path(), source, name)
                });
                Some(path.clone().into_os_string())
            })
        }
    }
}

thread_local! {
    static CLI_FIXTURES: std::cell::RefCell<(TempDir, std::collections::HashMap<&'static str, PathBuf>)> =
        std::cell::RefCell::new((tempfile::tempdir().unwrap(), std::collections::HashMap::new()));
}

fn compile_fixture(directory: &Path, source: &str, name: &str) -> PathBuf {
    let source = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../../tests_desktop/fixtures")
        .join(source);
    let executable = directory
        .join(name)
        .join(format!("evoharness{}", std::env::consts::EXE_SUFFIX));
    fs::create_dir_all(executable.parent().unwrap()).unwrap();
    let output = Command::new("rustc")
        .arg("--edition=2024")
        .arg(source)
        .arg("-o")
        .arg(&executable)
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    executable
}
fn prepare(
    values: &storage::documents::ProfileValues,
    capability: &integrations::cli::CapabilityStatus,
    source: &[&str],
) -> domain::execution_preparation::PreparedExecution {
    let scratch = tempfile::tempdir().unwrap();
    let desktop = domain::onboarding::Desktop::new(Some(scratch.path().join("config")));
    let repo = scratch.path().join("repository");
    assert!(
        Command::new("git")
            .args(["init", "--quiet"])
            .arg(&repo)
            .status()
            .unwrap()
            .success()
    );
    let (mut project, revision) = desktop
        .register(
            "Execution integration",
            storage::documents::Mode::Skill,
            &repo,
        )
        .unwrap();
    project.mode = storage::documents::Mode::Cli;
    let target = domain::onboarding::project_target(&project.id).unwrap();
    desktop
        .transaction()
        .unwrap()
        .commit(
            target.path(),
            &target.backup_group(),
            Some(revision),
            &storage::documents::Document::new(project.clone()),
            time::OffsetDateTime::now_utc(),
        )
        .unwrap();
    let prepared = desktop
        .prepare_execution(
            &project.id,
            values,
            capability,
            source,
            time::OffsetDateTime::now_utc(),
        )
        .unwrap();
    assert!(prepared.block_reason.is_none());
    prepared
}

#[test]
fn b04_preparation_describes_supported_options() {
    let capability = integrations::cli::classify_capabilities(Ok(br#"{
        "contract_version":1,"product":"evoharness","version":"0.5.0",
        "capabilities":["init-repo:1","auto-calibration:1","task-delay:1"]
    }"#));
    let values = storage::documents::ProfileValues {
        timeout_sec: Some(90),
        extend_timeout_sec: Some(15),
        auto_calibration: Some(true),
        task_delay_sec: Some(3),
    };
    let result = prepare(&values, &capability, &["--speckit"]);
    for (name, label) in [
        ("timeout_sec", "Tempo limite"),
        ("extend_timeout_sec", "Estendimento do tempo limite"),
        ("auto_calibration", "Calibração automática"),
        ("task_delay_sec", "Pausa entre tarefas"),
    ] {
        let option = result
            .summary
            .iter()
            .find(|option| option.name == name)
            .unwrap();
        assert_eq!(option.display_label, label);
    }
    assert!(result.preview.contains("--timeout 90"));
    assert!(result.preview.contains("--extend-timeout 15"));
    assert!(result.preview.contains("--task-delay 3"));
    assert!(
        result
            .warnings
            .iter()
            .any(|warning| warning.code == "calibration_suspended")
    );
}

const SECRET: &str = "t026-fixture-secret";

fn secret_preparation() -> domain::execution_preparation::PreparedExecution {
    use integrations::cli::CapabilityStatus;
    use storage::documents::ProfileValues;

    let task = format!("Review release API_TOKEN={SECRET}");
    let values = ProfileValues {
        timeout_sec: Some(90),
        ..ProfileValues::default()
    };
    prepare(
        &values,
        &CapabilityStatus::Usable {
            version: "0.5.0".into(),
            capabilities: vec!["init-repo:1".into()],
        },
        &["--task", &task],
    )
}

#[test]
fn b08_redacts_preview() {
    let preview = secret_preparation().preview;
    assert!(preview.contains("Review release API_TOKEN="));
    assert!(preview.contains("--timeout 90"));
    assert!(!preview.contains(SECRET));
}

#[test]
fn b08_redacts_summary() {
    let prepared = secret_preparation();
    let summary = to_value(&prepared.summary).unwrap();
    let forwarded = to_value(&prepared.forwarded_summary).unwrap();
    assert_eq!(summary.as_array().unwrap().len(), 4);
    assert_eq!(forwarded[0]["value"], "90");
    assert!(!summary.to_string().contains(SECRET));
    assert!(!forwarded.to_string().contains(SECRET));
}

#[test]
fn b08_redacts_diagnostics() {
    use integrations::cli::{CapabilityStatus, classify_capabilities};

    let invalid = format!("invalid capability response: API_TOKEN={SECRET}");
    let diagnostic = to_value(classify_capabilities(Ok(invalid.as_bytes()))).unwrap();
    assert_eq!(
        diagnostic,
        to_value(CapabilityStatus::Incompatible).unwrap()
    );
    assert!(!diagnostic.to_string().contains(SECRET));
}

#[test]
fn b08_redacts_monitoring() {
    use integrations::execution::{ExecutionMonitor, ExecutionProcess};
    use time::{OffsetDateTime, format_description::well_known::Rfc3339};

    let scratch = tempfile::tempdir().unwrap();
    let started = OffsetDateTime::now_utc();
    let mut command = Command::new(fixture_std::env::var_os("T015_CLI").unwrap());
    command.current_dir(scratch.path()).arg("run");
    let mut process = ExecutionProcess::spawn(command).unwrap();
    let harness = scratch.path().join(".harness");
    fs::create_dir(&harness).unwrap();
    fs::write(
        harness.join("run_log.json"),
        json!({
            "schema_version": 1, "run_id": "b08-report",
            "timestamp_utc": OffsetDateTime::now_utc().format(&Rfc3339).unwrap(),
            "summary": {"total_tasks": 1, "passed_tasks": 1, "total_attempts": 1},
            "config": {"token": SECRET},
            "results": [{"task_id": "T026", "status": "PASSED", "task_title": SECRET,
                "attempts": [{"attempt": 1, "passed": true, "stdout": SECRET}]}]
        })
        .to_string(),
    )
    .unwrap();
    fs::write(scratch.path().join("finish"), "").unwrap();
    assert_eq!(
        process
            .wait_timeout(std::time::Duration::from_secs(5))
            .unwrap(),
        Some(0)
    );

    let mut monitor = ExecutionMonitor::new("project-b08", scratch.path(), started);
    let mut events = Vec::<Value>::new();
    let status = to_value(
        monitor
            .poll(Some(&mut process), &mut |_, payload| events.push(payload))
            .unwrap(),
    )
    .unwrap();
    assert_eq!(status["state"], "completed");
    assert_eq!(status["results"][0]["taskId"], "T026");
    assert_eq!(status["attempts"][0]["passed"], true);
    assert!(!events.is_empty());
    assert!(!status.to_string().contains(SECRET));
    assert!(
        events
            .iter()
            .all(|event| !event.to_string().contains(SECRET))
    );
}
