use evoharness_desktop::{
    domain::execution_preparation::prepare_execution,
    integrations::cli::{CapabilityStatus, InvocationFailure, classify_capabilities},
    storage::documents::{ProfileValues, Scope},
};
use serde_json::{Value, json};

fn usable_cli() -> CapabilityStatus {
    classify_capabilities(Ok(br#"{
        "contract_version": 1,
        "product": "evoharness",
        "version": "0.5.0",
        "capabilities": ["init-repo:1", "task-delay:1"]
    }"#))
}

fn prepare(
    explicit: &ProfileValues,
    global: &ProfileValues,
    cli: &CapabilityStatus,
    task_source_args: &[&str],
) -> Value {
    let preparation = prepare_execution(
        Scope::Global,
        explicit,
        &ProfileValues::default(),
        global,
        cli,
        task_source_args,
    );
    serde_json::to_value(preparation).unwrap()
}

fn block_code(preparation: &Value) -> &str {
    let reason = &preparation["block_reason"];
    let code = reason["code"]
        .as_str()
        .expect("expected a block reason code");
    assert!(!code.trim().is_empty());
    assert!(
        reason["messageKey"]
            .as_str()
            .is_some_and(|key| !key.trim().is_empty()),
        "block reason should explain the failure: {reason}"
    );
    code
}

#[test]
fn b05_negative_task_delay_blocks_preparation() {
    let global = ProfileValues::default();
    let cli = usable_cli();
    let source = ["--task", "Valid task"];
    let valid = ProfileValues {
        task_delay_sec: Some(0),
        ..ProfileValues::default()
    };
    assert_eq!(
        prepare(&valid, &global, &cli, &source)["block_reason"],
        Value::Null
    );

    let invalid = ProfileValues {
        task_delay_sec: Some(-1),
        ..valid
    };
    let preparation = prepare(&invalid, &global, &cli, &source);
    block_code(&preparation);
    assert_eq!(
        preparation["block_reason"]["field"],
        json!("task_delay_sec")
    );
}

#[test]
fn b05_run_requires_a_task_source() {
    let values = ProfileValues::default();
    let cli = usable_cli();
    let valid = prepare(&values, &values, &cli, &["--task", "Valid task"]);
    assert_eq!(valid["block_reason"], Value::Null);
    block_code(&prepare(&values, &values, &cli, &[]));
}

#[test]
fn b05_task_sources_are_mutually_exclusive() {
    let values = ProfileValues::default();
    let cli = usable_cli();
    let valid = prepare(&values, &values, &cli, &["--task", "Valid task"]);
    assert_eq!(valid["block_reason"], Value::Null);
    block_code(&prepare(
        &values,
        &values,
        &cli,
        &["--task", "Valid task", "--speckit"],
    ));
}

#[test]
fn b07_unusable_cli_blocks_and_forwards_nothing() {
    let global = ProfileValues::default();
    let explicit = ProfileValues {
        timeout_sec: Some(90),
        task_delay_sec: Some(10),
        ..ProfileValues::default()
    };
    for cli in [
        CapabilityStatus::Absent,
        classify_capabilities(Ok(b"{}")),
        classify_capabilities(Err(InvocationFailure::Timeout)),
    ] {
        let preparation = prepare(&explicit, &global, &cli, &["--task", "Valid task"]);
        block_code(&preparation);
        assert_eq!(preparation["forwarded_summary"], json!([]), "{cli:?}");
    }
}

#[test]
fn b07_usable_cli_only_forwards_verified_options() {
    let global = ProfileValues {
        task_delay_sec: Some(10),
        ..ProfileValues::default()
    };
    let explicit = ProfileValues {
        timeout_sec: Some(90),
        ..ProfileValues::default()
    };
    let legacy_cli = classify_capabilities(Ok(br#"{
        "contract_version": 1,
        "product": "evoharness",
        "version": "0.4.0",
        "capabilities": ["init-repo:1"]
    }"#));
    let source = ["--task", "Valid task"];
    let preparation = prepare(&explicit, &global, &legacy_cli, &source);
    assert_eq!(preparation["block_reason"], Value::Null);
    let forwarded = preparation["forwarded_summary"].as_array().unwrap();
    assert!(forwarded.iter().any(|item| item["flag"] == "--timeout"));
    assert!(forwarded.iter().all(|item| item["flag"] != "--task-delay"));

    let preparation = prepare(&explicit, &global, &usable_cli(), &source);
    assert_eq!(preparation["block_reason"], Value::Null);
    let forwarded = preparation["forwarded_summary"].as_array().unwrap();
    assert!(forwarded.iter().any(|item| item["flag"] == "--task-delay"));
}
