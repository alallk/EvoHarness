use evoharness_desktop::{
    domain::{onboarding::Desktop, profiles::ProfileScope},
    storage::documents::{Kind, Mode},
};
use serde_yaml::Value;
use std::{fs, path::Path, process::Command};

fn legacy_profile(scope: &str, model: &str) -> String {
    format!(
        "# Profile saved by schema 1\nkind: profile\nschema_version: 1\ndata:\n  scope: {scope}\n  options:\n    agent_model:\n      value: {model}\n      active: false\n    retries:\n      value: 0\n      active: true\n  secrets:\n    token: fixture-token\n"
    )
}

fn assert_migrated(path: &Path, scope: &str, model: &str) {
    let document: Value = serde_yaml::from_slice(&fs::read(path).unwrap()).unwrap();
    assert_eq!(document["kind"].as_str(), Some("profile"));
    assert_eq!(
        document["schema_version"].as_u64(),
        Some(2),
        "{scope} profile"
    );
    let profile = document.get("data").unwrap_or(&document);
    assert_eq!(profile["scope"].as_str(), Some(scope));
    let values = profile["values"].as_mapping().expect("profile values");
    for key in [
        "timeout_sec",
        "extend_timeout_sec",
        "auto_calibration",
        "task_delay_sec",
    ] {
        assert_eq!(values.get(key), Some(&Value::Null), "{scope}.{key}");
    }
    // Existing options may keep their metadata in the options map.
    let stored = profile.get("options").unwrap_or(&profile["values"]);
    let agent_model = &stored["agent_model"];
    assert_eq!(
        agent_model.get("value").unwrap_or(agent_model).as_str(),
        Some(model)
    );
    let retries = &stored["retries"];
    assert_eq!(retries.get("value").unwrap_or(retries).as_i64(), Some(0));
    assert_eq!(profile["secrets"]["token"].as_str(), Some("fixture-token"));
}

fn assert_backup(root: &Path, owner: &str, original: &str) {
    let backups = fs::read_dir(root.join("backups").join(owner).join("profile")).unwrap();
    assert!(
        backups
            .into_iter()
            .any(|entry| { fs::read(entry.unwrap().path()).unwrap() == original.as_bytes() }),
        "{owner} must have a byte-for-byte schema 1 backup"
    );
}

#[test]
fn migrates_global_profile_with_original_backup() {
    let base = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(base.path().into()));
    let root = base.path().join("EvoHarness").join("Desktop");
    fs::create_dir_all(&root).unwrap();
    let path = root.join("global-profile.yaml");
    let original = legacy_profile("global", "global-model");
    fs::write(&path, &original).unwrap();

    desktop
        .get_profile(&ProfileScope::Global)
        .expect("load legacy global profile");
    assert_migrated(&path, "global", "global-model");
    assert_backup(&root, "global", &original);
}

#[test]
fn migrates_local_profile_without_replacing_its_values_with_global_values() {
    let base = tempfile::tempdir().unwrap();
    let repository = tempfile::tempdir().unwrap();
    assert!(
        Command::new("git")
            .args(["init", "--quiet"])
            .current_dir(repository.path())
            .status()
            .unwrap()
            .success()
    );
    let desktop = Desktop::new(Some(base.path().into()));
    let (project, _) = desktop
        .register("Fixture", Mode::Skill, repository.path())
        .unwrap();
    let root = base.path().join("EvoHarness").join("Desktop");
    let global = root.join("global-profile.yaml");
    let global_original = legacy_profile("global", "global-model");
    fs::write(&global, &global_original).unwrap();
    let local = root
        .join("projects")
        .join(&project.id)
        .join("local-profile.yaml");
    let local_original = legacy_profile("local", "local-model");
    fs::write(&local, &local_original).unwrap();

    desktop
        .get_profile(&ProfileScope::Project {
            project_id: project.id.clone(),
        })
        .expect("load legacy local profile");
    assert_migrated(&local, "local", "local-model");
    assert_backup(&root, &project.id, &local_original);
}

#[test]
fn failed_migration_preserves_source_and_recovers_from_selected_backup() {
    let base = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(base.path().into()));
    let root = base.path().join("EvoHarness").join("Desktop");
    let backups = root.join("backups").join("global").join("profile");
    fs::create_dir_all(&backups).unwrap();
    let valid_backup = legacy_profile("global", "recovered-model");
    let backup_id = "0-fixture.yaml";
    fs::write(backups.join(backup_id), &valid_backup).unwrap();

    let path = root.join("global-profile.yaml");
    let invalid = b"kind: profile\nschema_version: 1\ndata:\n  scope: global\n  options: invalid\n";
    fs::write(&path, invalid).unwrap();
    assert!(desktop.get_profile(&ProfileScope::Global).is_err());
    assert_eq!(fs::read(&path).unwrap(), invalid);

    let issues = desktop.recovery_issues().unwrap();
    let issue = issues
        .iter()
        .find(|issue| issue.kind == Kind::Profile && issue.project_id.is_none())
        .expect("failed profile migration is reported for recovery");
    let original = root
        .join("quarantine")
        .join("global")
        .join(&issue.id)
        .join("original.yaml");
    assert_eq!(fs::read(original).unwrap(), invalid);
    let options = desktop.list_recovery_options(&issue.id).unwrap();
    assert!(options.iter().any(|option| option.id == backup_id));
    let proposal = desktop.preview_restore(&issue.id, backup_id).unwrap();
    assert_eq!(fs::read(&path).unwrap(), invalid);
    desktop
        .confirm_operation(&proposal.proposal_id.to_string())
        .unwrap();

    desktop
        .get_profile(&ProfileScope::Global)
        .expect("load restored profile");
    assert_migrated(&path, "global", "recovered-model");
    assert!(desktop.recovery_issues().unwrap().is_empty());
}
