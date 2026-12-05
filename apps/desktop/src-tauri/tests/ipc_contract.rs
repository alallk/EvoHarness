use evoharness_desktop::ipc::{ErrorCode, ProjectPathInput, PublicError, StateEvent};

#[test]
fn project_paths_use_typed_camel_case_payloads() {
    let input =
        r#"{"path":"somewhere","purpose":"move","projectId":"0123456789abcdef0123456789abcdef"}"#;
    assert!(serde_json::from_str::<ProjectPathInput>(input).is_ok());
    assert!(
        serde_json::from_str::<ProjectPathInput>(&input.replace("projectId", "project_id"))
            .is_err()
    );
    assert!(serde_json::from_str::<ProjectPathInput>(&input.replace("move", "other")).is_err());
}

#[test]
fn errors_and_events_only_expose_the_public_contract() {
    let error = serde_json::to_value(PublicError::new(ErrorCode::DocumentInvalid)).unwrap();
    assert_eq!(error["code"], "document_invalid");
    assert_eq!(error["messageKey"], "error.document_invalid");
    assert!(error.get("detail").is_none());
    let event = serde_json::from_str::<StateEvent>(
        r#"{"kind":"project","projectId":"0123456789abcdef0123456789abcdef","revision":"123"}"#,
    )
    .unwrap();
    let mut value = serde_json::to_value(event).unwrap();
    assert_eq!(value["kind"], "project");
    value["secret"] = "sentinel".into();
    assert!(serde_json::from_value::<StateEvent>(value).is_err());
}

#[test]
fn capability_exposes_only_the_main_local_window_and_declared_commands() {
    let config: serde_json::Value =
        serde_json::from_str(include_str!("../capabilities/main.json")).unwrap();
    assert_eq!(config["windows"], serde_json::json!(["main"]));
    assert_eq!(config["local"], true);
    assert!(config.get("remote").is_none());
    let permissions = config["permissions"].as_array().unwrap();
    assert!(permissions.contains(&serde_json::json!("allow-register-project")));
    assert!(permissions.iter().all(|entry| {
        let permission = entry.as_str().unwrap();
        permission.starts_with("allow-") || permission.starts_with("core:event:allow-")
    }));
}

#[test]
fn frontend_wrappers_and_native_permission_list_remain_in_sync() {
    let config: serde_json::Value =
        serde_json::from_str(include_str!("../capabilities/main.json")).unwrap();
    let wrappers = include_str!("../../src/ipc/client.ts");
    let dispatcher = include_str!("../src/ipc/mod.rs");
    let manifest = include_str!("../build.rs");
    for entry in config["permissions"].as_array().unwrap() {
        let Some(command) = entry.as_str().unwrap().strip_prefix("allow-") else {
            continue;
        };
        let command = command.replace('-', "_");
        assert!(
            wrappers.contains(&format!("'{command}'")),
            "missing TypeScript wrapper for {command}"
        );
        assert!(
            dispatcher.contains(&format!("::{command},")),
            "missing dispatcher for {command}"
        );
        assert!(
            manifest.contains(&format!("\"{command}\"")),
            "missing ACL manifest entry for {command}"
        );
    }
}
