use evoharness_desktop::{
    domain::onboarding::Desktop,
    storage::documents::{Mode, Scope},
};
use std::{fs, process::Command};

#[test]
fn empty_catalog_registers_skill_without_touching_the_repository() {
    let scratch = tempfile::tempdir().unwrap();
    let repository = scratch.path().join("repo");
    assert!(
        Command::new("git")
            .args(["init", "-q"])
            .arg(&repository)
            .status()
            .unwrap()
            .success()
    );
    let base = scratch.path().join("config");
    let desktop = Desktop::new(Some(base.clone()));
    let state = desktop.snapshot().unwrap();
    assert_eq!(state.project_count, 0);
    assert!(!state.recovery);

    let (project, _) = desktop
        .register("Project", Mode::Skill, &repository)
        .unwrap_or_else(|_| panic!("registration failed"));
    assert!(project.scope == Scope::Global);
    assert!(!repository.join(".harness").exists());
    assert!(
        desktop
            .register("Duplicate", Mode::Skill, &repository)
            .is_err()
    );
    let reopened = Desktop::new(Some(base));
    assert_eq!(reopened.snapshot().unwrap().project_count, 1);
}

#[test]
fn invalid_catalog_requires_recovery_and_preserves_bytes() {
    let scratch = tempfile::tempdir().unwrap();
    let local = scratch.path().join("EvoHarness/Desktop");
    fs::create_dir_all(&local).unwrap();
    fs::write(local.join("catalog.yaml"), b"broken: [").unwrap();
    let state = Desktop::new(Some(scratch.path().into()))
        .snapshot()
        .unwrap();
    assert!(state.recovery);
    assert_eq!(fs::read(local.join("catalog.yaml")).unwrap(), b"broken: [");
}
