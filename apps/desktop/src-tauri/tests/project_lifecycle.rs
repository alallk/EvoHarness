use evoharness_desktop::{
    domain::{
        onboarding::Desktop,
        operations::OperationOutcome,
        profiles::{ProfileChanges, ProfileScope},
        projects::{CatalogProject, ProjectChange},
    },
    storage::documents::{Catalog, Document, Mode, OptionValue, ProfileOption, Scope},
};
use std::{collections::BTreeMap, fs, path::Path, process::Command};

fn repository(folder: &Path) {
    assert!(
        Command::new("git")
            .args(["init", "-q"])
            .arg(folder)
            .status()
            .unwrap()
            .success()
    );
}

fn get_revision(desktop: &Desktop, id: &str) -> String {
    desktop
        .list_projects()
        .unwrap()
        .into_iter()
        .find_map(|item| match item {
            CatalogProject::Registered(project) if project.project.id == id => {
                Some(project.revision.to_string())
            }
            _ => None,
        })
        .unwrap()
}

fn changes(value: i64) -> ProfileChanges {
    ProfileChanges {
        options: BTreeMap::from([(
            "retries".into(),
            Some(ProfileOption {
                value: OptionValue::Integer(value),
                active: false,
            }),
        )]),
        secrets: BTreeMap::new(),
    }
}

#[test]
fn local_profiles_follow_project_ids_and_survive_scope_changes_and_moves() {
    let scratch = tempfile::tempdir().unwrap();
    let base = scratch.path().join("configuration");
    let first = scratch.path().join("first");
    let second = scratch.path().join("second");
    repository(&first);
    repository(&second);
    let desktop = Desktop::new(Some(base.clone()));
    let (a, _) = desktop.register("A", Mode::Skill, &first).unwrap();
    let (b, _) = desktop.register("B", Mode::Skill, &second).unwrap();
    let global = ProfileScope::Global;
    desktop.save_profile(&global, None, changes(2)).unwrap();
    let revision = desktop
        .set_profile_scope(&a.id, Scope::Local, &get_revision(&desktop, &a.id))
        .unwrap();
    let local = ProfileScope::Project {
        project_id: a.id.clone(),
    };
    let initial = desktop.get_profile(&local).unwrap();
    assert!(matches!(
        initial.0.options["retries"].value,
        OptionValue::Integer(2)
    ));
    desktop
        .save_profile(
            &local,
            initial.1.as_ref().map(ToString::to_string).as_deref(),
            changes(5),
        )
        .unwrap();
    let revision = desktop
        .set_profile_scope(&a.id, Scope::Global, &revision.to_string())
        .unwrap();
    let moved = scratch.path().join("moved");
    fs::rename(&first, &moved).unwrap();

    let desktop = Desktop::new(Some(base));
    assert!(
        desktop
            .update_project(
                &a.id,
                ProjectChange::Path { path: second },
                &revision.to_string()
            )
            .is_err()
    );
    let entry = desktop
        .update_project(
            &a.id,
            ProjectChange::Path { path: moved },
            &revision.to_string(),
        )
        .unwrap();
    assert_eq!(entry.project.id, a.id);
    assert!(entry.accessible);
    desktop
        .set_profile_scope(&a.id, Scope::Local, &entry.revision.to_string())
        .unwrap();
    assert!(matches!(
        desktop.get_profile(&local).unwrap().0.options["retries"].value,
        OptionValue::Integer(5)
    ));
    assert!(matches!(
        desktop.get_profile(&global).unwrap().0.options["retries"].value,
        OptionValue::Integer(2)
    ));
    assert!(
        desktop
            .get_profile(&ProfileScope::Project { project_id: b.id })
            .unwrap()
            .1
            .is_none()
    );
}

#[test]
fn confirmed_removal_retries_after_partial_failure_and_scrubs_shared_backups() {
    let scratch = tempfile::tempdir().unwrap();
    let base = scratch.path().join("configuration");
    let first = scratch.path().join("first");
    let second = scratch.path().join("second");
    repository(&first);
    repository(&second);
    fs::write(first.join("unrelated.txt"), b"keep").unwrap();
    let desktop = Desktop::new(Some(base.clone()));
    let (a, _) = desktop.register("A", Mode::Skill, &first).unwrap();
    desktop.register("B", Mode::Skill, &second).unwrap();
    let group = base.join("EvoHarness/Desktop/backups/global/catalog");
    let blocker = group.join("invalid.yaml");
    fs::write(&blocker, b"invalid: [").unwrap();

    let cancelled = desktop.preview_project_removal(&a.id).unwrap();
    desktop
        .cancel_operation(&cancelled.proposal.proposal_id.to_string())
        .unwrap();
    assert!(
        desktop
            .confirm_operation(&cancelled.proposal.proposal_id.to_string())
            .is_err()
    );
    assert!(desktop.list_projects().unwrap().iter().any(
        |entry| matches!(entry, CatalogProject::Registered(project) if project.project.id == a.id)
    ));

    let proposal = desktop.preview_project_removal(&a.id).unwrap();
    let outcome = desktop
        .confirm_operation(&proposal.proposal.proposal_id.to_string())
        .unwrap()
        .0;
    assert!(
        matches!(outcome, OperationOutcome::Removal { outcome } if !outcome.complete && outcome.pending.contains(&"catalog_backups"))
    );
    fs::remove_file(blocker).unwrap();
    let reopened = Desktop::new(Some(base));
    assert!(reopened.resume_project_removal(&a.id).unwrap().complete);
    assert!(reopened.resume_project_removal(&a.id).unwrap().complete);
    for backup in fs::read_dir(group).unwrap() {
        let bytes = fs::read(backup.unwrap().path()).unwrap();
        assert!(
            !Document::<Catalog>::decode(&bytes)
                .unwrap()
                .data
                .projects
                .contains_key(&a.id)
        );
    }
    assert_eq!(reopened.snapshot().unwrap().project_count, 1);
    assert_eq!(fs::read(first.join("unrelated.txt")).unwrap(), b"keep");
}
