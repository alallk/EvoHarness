use evoharness_desktop::{
    domain::{
        onboarding::{Desktop, project_target},
        profiles::{ProfileScope, write_profile},
    },
    integrations::cli::{CapabilityStatus, classify_capabilities},
    storage::{
        atomic::Revision,
        documents::{Document, Mode, ProfileValues},
    },
};
use serde_json::{Value, json};
use std::{path::Path, process::Command};
use time::{Duration, OffsetDateTime};

fn register_cli_project(desktop: &Desktop, scratch: &Path, name: &str) -> String {
    let repository = scratch.join(name);
    assert!(
        Command::new("git")
            .args(["init", "--quiet"])
            .arg(&repository)
            .status()
            .unwrap()
            .success()
    );
    let (mut project, revision) = desktop.register(name, Mode::Skill, &repository).unwrap();
    // Seed an already initialized CLI project without running an installed EvoHarness.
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
    project.id
}

fn save_global_timeout(desktop: &Desktop, timeout: i64) -> Revision {
    let scope = ProfileScope::Global;
    let (mut profile, revision) = desktop.get_profile(&scope).unwrap();
    profile.values.timeout_sec = Some(timeout);
    write_profile(&desktop.transaction().unwrap(), &scope, revision, profile)
        .unwrap()
        .1
}

fn prepare(
    desktop: &Desktop,
    project: &str,
    cli: &CapabilityStatus,
    timeout: i64,
    now: OffsetDateTime,
) -> Value {
    let explicit = ProfileValues {
        timeout_sec: Some(timeout),
        ..ProfileValues::default()
    };
    serde_json::to_value(
        desktop
            .prepare_execution(project, &explicit, cli, &["--speckit"], now)
            .unwrap(),
    )
    .unwrap()
}

fn id(preparation: &Value) -> &str {
    let id = preparation["preparationId"].as_str().unwrap();
    assert!(!id.trim().is_empty());
    id
}

#[test]
fn preparation_is_bound_to_project_parameters_revision_and_expiry() {
    let scratch = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(scratch.path().join("storage")));
    let first = register_cli_project(&desktop, scratch.path(), "first");
    let second = register_cli_project(&desktop, scratch.path(), "second");
    let cli = classify_capabilities(Ok(br#"{
        "contract_version":1,"product":"evoharness","version":"0.5.0",
        "capabilities":["init-repo:1"]
    }"#));
    let now = OffsetDateTime::now_utc();
    let original_revision = save_global_timeout(&desktop, 60);

    let original = prepare(&desktop, &first, &cli, 90, now);
    assert_eq!(original["projectId"], first);
    assert_eq!(original["blockReason"], Value::Null);
    let timeout = json!([{"name": "timeout_sec", "flag": "--timeout", "value": "90"}]);
    assert_eq!(original["forwardedSummary"], timeout);
    assert!(
        original["preview"]
            .as_str()
            .unwrap()
            .contains("--timeout 90")
    );
    assert!(original["warnings"].is_array());
    let summary = original["summary"].as_array().unwrap();
    let option = summary
        .iter()
        .find(|entry| entry["name"] == "timeout_sec")
        .unwrap();
    assert!(option["displayLabel"].as_str().is_some());
    assert_eq!(option["effectiveValue"], "90");
    assert_eq!(option["origin"], "explicit");
    assert_eq!(option["active"], true);
    assert_eq!(option["forwarded"], true);
    assert_eq!(option.get("inactiveReason"), Some(&Value::Null));

    let other = prepare(&desktop, &first, &cli, 120, now);
    assert_ne!(id(&original), id(&other));
    assert_eq!(
        desktop.get_profile(&ProfileScope::Global).unwrap().1,
        Some(original_revision)
    );

    // Resolve each ID after both previews exist, proving the parameters are bound to the ID.
    for (preparation, expected) in [(&original, "90"), (&other, "120")] {
        let validated = desktop
            .validate_execution_preparation(&first, id(preparation), now)
            .unwrap();
        let validated = serde_json::to_value(validated).unwrap();
        assert_eq!(validated["forwardedSummary"][0]["value"], expected);
    }

    let project_bound = prepare(&desktop, &first, &cli, 90, now);
    assert!(
        desktop
            .validate_execution_preparation(&second, id(&project_bound), now)
            .is_err()
    );

    let stale = prepare(&desktop, &first, &cli, 90, now);
    // The explicit override keeps the forwarded arguments identical across the profile change.
    assert_ne!(save_global_timeout(&desktop, 70), original_revision);
    assert!(
        desktop
            .validate_execution_preparation(&first, id(&stale), now)
            .is_err()
    );
    let fresh = prepare(&desktop, &first, &cli, 90, now);
    assert_eq!(fresh["forwardedSummary"], stale["forwardedSummary"]);
    assert!(
        desktop
            .validate_execution_preparation(&first, id(&fresh), now)
            .is_ok()
    );

    let expiring = prepare(&desktop, &first, &cli, 90, now);
    assert!(
        desktop
            .validate_execution_preparation(&first, id(&expiring), now + Duration::days(365),)
            .is_err()
    );
}
