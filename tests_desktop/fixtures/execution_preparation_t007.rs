use evoharness_desktop::{
    domain::{
        execution_preparation::resolve_execution_options,
        onboarding::Desktop,
        profiles::{ProfileScope, write_profile},
        projects::CatalogProject,
    },
    storage::documents::{Mode, ProfileValues, Scope},
};
use serde_json::{Value, json};
use std::process::Command;

fn save_timeout(desktop: &Desktop, scope: &ProfileScope, timeout: i64) {
    let (mut profile, revision) = desktop.get_profile(scope).unwrap();
    profile.values.timeout_sec = Some(timeout);
    write_profile(&desktop.transaction().unwrap(), scope, revision, profile).unwrap();
}

fn summary(
    scope: Scope,
    explicit: &ProfileValues,
    local: &ProfileValues,
    global: &ProfileValues,
) -> Vec<Value> {
    let options = resolve_execution_options(scope, explicit, local, global, &["--timeout"]);
    serde_json::from_value(serde_json::to_value(options).unwrap()).unwrap()
}

fn assert_option(options: &[Value], name: &str, value: &str, origin: &str, forwarded: bool) {
    let mut matches = options.iter().filter(|option| option["name"] == name);
    let option = matches.next().expect(name);
    assert!(matches.next().is_none(), "duplicate option {name}");
    assert_eq!(option["effective_value"], json!(value), "{name}");
    assert_eq!(option["origin"], json!(origin), "{name}");
    assert_eq!(option["forwarded"], json!(forwarded), "{name}");
}

fn timeout(seconds: i64) -> ProfileValues {
    ProfileValues {
        timeout_sec: Some(seconds),
        ..ProfileValues::default()
    }
}

fn registered_project(desktop: &Desktop, repository: &std::path::Path) -> (String, String) {
    assert!(
        Command::new("git")
            .args(["init", "--quiet"])
            .current_dir(repository)
            .status()
            .unwrap()
            .success()
    );
    let (project, revision) = desktop
        .register("Fixture", Mode::Skill, repository)
        .unwrap();
    assert!(matches!(project.scope, Scope::Global));
    (project.id, revision.to_string())
}

#[test]
fn b01_new_project_uses_latest_global_values_and_copies_them_on_activation() {
    let base = tempfile::tempdir().unwrap();
    let repository = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(base.path().into()));
    save_timeout(&desktop, &ProfileScope::Global, 75);
    let (id, revision) = registered_project(&desktop, repository.path());
    let local = ProfileScope::Project {
        project_id: id.clone(),
    };
    assert!(desktop.get_profile(&local).unwrap().1.is_none());

    let empty = ProfileValues::default();
    let global = desktop.get_profile(&ProfileScope::Global).unwrap().0.values;
    assert_option(
        &summary(Scope::Global, &empty, &empty, &global),
        "timeout_sec",
        "75",
        "global_profile",
        true,
    );

    save_timeout(&desktop, &ProfileScope::Global, 90);
    desktop
        .set_profile_scope(&id, Scope::Local, &revision)
        .unwrap();
    let (copied, revision) = desktop.get_profile(&local).unwrap();
    assert!(revision.is_some());
    assert_eq!(copied.values.timeout_sec, Some(90));
}

#[test]
fn b02_reopening_and_switching_back_preserves_local_values() {
    let base = tempfile::tempdir().unwrap();
    let repository = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(base.path().into()));
    save_timeout(&desktop, &ProfileScope::Global, 75);
    let (id, revision) = registered_project(&desktop, repository.path());
    let local = ProfileScope::Project {
        project_id: id.clone(),
    };
    let revision = desktop
        .set_profile_scope(&id, Scope::Local, &revision)
        .unwrap();
    save_timeout(&desktop, &local, 150);
    desktop
        .set_profile_scope(&id, Scope::Global, &revision.to_string())
        .unwrap();
    save_timeout(&desktop, &ProfileScope::Global, 90);
    drop(desktop);

    let reopened = Desktop::new(Some(base.path().into()));
    let projects = reopened.list_projects().unwrap();
    let [CatalogProject::Registered(listed)] = projects.as_slice() else {
        panic!("expected the project to remain registered");
    };
    assert!(matches!(listed.project.scope, Scope::Global));
    let empty = ProfileValues::default();
    let global = reopened
        .get_profile(&ProfileScope::Global)
        .unwrap()
        .0
        .values;
    let local_values = reopened.get_profile(&local).unwrap().0.values;
    assert_option(
        &summary(Scope::Global, &empty, &local_values, &global),
        "timeout_sec",
        "90",
        "global_profile",
        true,
    );

    reopened
        .set_profile_scope(&id, Scope::Local, &listed.revision.to_string())
        .unwrap();
    let local_values = reopened.get_profile(&local).unwrap().0.values;
    assert_option(
        &summary(Scope::Local, &empty, &local_values, &global),
        "timeout_sec",
        "150",
        "local_profile",
        true,
    );
}

#[test]
fn b03_summary_reports_effective_value_origin_and_forwarding() {
    let empty = ProfileValues::default();
    let local = timeout(150);
    let global = timeout(90);
    for (explicit, local, value, origin) in [
        (&timeout(210), &local, "210", "explicit"),
        (&empty, &local, "150", "local_profile"),
        (&empty, &empty, "90", "global_profile"),
    ] {
        assert_option(
            &summary(Scope::Local, explicit, local, &global),
            "timeout_sec",
            value,
            origin,
            true,
        );
    }

    let local = ProfileValues {
        task_delay_sec: Some(12),
        ..ProfileValues::default()
    };
    let options = summary(Scope::Local, &empty, &local, &empty);
    assert_eq!(
        options.len(),
        4,
        "the summary includes every execution option"
    );
    assert_option(&options, "task_delay_sec", "12", "local_profile", false);
    for name in ["timeout_sec", "extend_timeout_sec", "auto_calibration"] {
        let option = options
            .iter()
            .find(|option| option["name"] == name)
            .expect(name);
        let value = option["effective_value"]
            .as_str()
            .expect("displayable default");
        assert!(!value.trim().is_empty(), "{name}");
        assert_option(&options, name, value, "default", false);
    }
}
