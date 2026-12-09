use evoharness_desktop::{
    domain::execution_preparation::prepare_execution,
    integrations::cli::{CapabilityStatus, classify_capabilities},
    storage::documents::{ProfileValues, Scope},
};
use serde_json::{Value, json};

fn cli(modern: bool) -> CapabilityStatus {
    let (version, capabilities) = if modern {
        (
            "0.5.0",
            vec!["init-repo:1", "auto-calibration:1", "task-delay:1"],
        )
    } else {
        ("0.4.0", vec!["init-repo:1"])
    };
    let response = json!({
        "contract_version": 1,
        "product": "evoharness",
        "version": version,
        "capabilities": capabilities,
    });
    classify_capabilities(Ok(response.to_string().as_bytes()))
}

fn prepare(
    explicit: &ProfileValues,
    profile: &ProfileValues,
    modern: bool,
    source: &[&str],
) -> Value {
    let preparation = prepare_execution(
        Scope::Global,
        explicit,
        &ProfileValues::default(),
        profile,
        &cli(modern),
        source,
    );
    let result = serde_json::to_value(preparation).unwrap();
    assert!(result["block_reason"].is_null(), "{result}");
    result
}

fn option<'a>(result: &'a Value, name: &str) -> &'a Value {
    result["summary"]
        .as_array()
        .unwrap()
        .iter()
        .find(|item| item["name"] == name)
        .unwrap_or_else(|| panic!("missing option {name}: {result}"))
}

fn preview(result: &Value) -> &str {
    result["preview"]
        .as_str()
        .expect("expected a command preview")
}

#[test]
fn b03_summary_marks_each_effective_option() {
    let explicit = ProfileValues {
        timeout_sec: Some(90),
        ..ProfileValues::default()
    };
    let profile = ProfileValues {
        timeout_sec: Some(60),
        task_delay_sec: Some(5),
        ..ProfileValues::default()
    };
    let result = prepare(&explicit, &profile, true, &["--speckit"]);
    assert_eq!(result["summary"].as_array().unwrap().len(), 4);
    for (name, origin, value, forwarded) in [
        ("timeout_sec", "explicit", Some("90"), true),
        ("extend_timeout_sec", "default", None, false),
        ("auto_calibration", "default", None, false),
        ("task_delay_sec", "global_profile", Some("5"), true),
    ] {
        let item = option(&result, name);
        assert_eq!(item["origin"], origin);
        assert_eq!(item["forwarded"], forwarded);
        let effective = item["effective_value"].as_str().unwrap();
        assert!(!effective.trim().is_empty());
        if let Some(value) = value {
            assert_eq!(effective, value);
        }
    }
}

#[test]
fn b06_incompatible_options_are_retained_and_excluded_from_both_layers() {
    let profile = ProfileValues {
        timeout_sec: Some(90),
        auto_calibration: Some(true),
        task_delay_sec: Some(17),
        ..ProfileValues::default()
    };
    let result = prepare(&ProfileValues::default(), &profile, false, &["--speckit"]);
    for (name, value) in [("auto_calibration", "true"), ("task_delay_sec", "17")] {
        let item = option(&result, name);
        assert_eq!(item["effective_value"], value);
        assert_eq!(item["forwarded"], false);
        assert_eq!(item["active"], false);
    }
    assert_eq!(
        result["forwarded_summary"],
        json!([{"name": "timeout_sec", "flag": "--timeout", "value": "90"}])
    );
    let command = preview(&result);
    assert!(command.contains("--timeout"));
    assert!(!command.contains("--auto-calibration"));
    assert!(!command.contains("--no-auto-calibration"));
    assert!(!command.contains("--task-delay"));
}

#[test]
fn b08_preview_shows_forwarded_arguments_and_masks_credentials() {
    const SECRET: &str = "fixture-secret-value";
    let task = format!("Check deployment API_TOKEN={SECRET}");
    let profile = ProfileValues {
        task_delay_sec: Some(17),
        ..ProfileValues::default()
    };
    let result = prepare(
        &ProfileValues::default(),
        &profile,
        true,
        &["--task", &task],
    );
    let forwarded = &result["forwarded_summary"][0];
    let command = preview(&result);
    for fragment in [
        "evoharness",
        "run",
        "--task",
        "Check deployment",
        forwarded["flag"].as_str().unwrap(),
        forwarded["value"].as_str().unwrap(),
    ] {
        assert!(command.contains(fragment), "{command}");
    }
    assert!(!result.to_string().contains(SECRET), "credential leaked");
}

#[test]
fn b09_each_explicit_time_suspends_calibration_even_at_zero() {
    let profile = ProfileValues {
        auto_calibration: Some(true),
        ..ProfileValues::default()
    };
    let source = ["--speckit"];
    let baseline = prepare(&ProfileValues::default(), &profile, true, &source);
    assert!(preview(&baseline).contains("--auto-calibration"));

    for (explicit, flag) in [
        (
            ProfileValues {
                timeout_sec: Some(0),
                ..ProfileValues::default()
            },
            "--timeout",
        ),
        (
            ProfileValues {
                extend_timeout_sec: Some(0),
                ..ProfileValues::default()
            },
            "--extend-timeout",
        ),
    ] {
        let result = prepare(&explicit, &profile, true, &source);
        assert!(
            result["forwarded_summary"]
                .as_array()
                .unwrap()
                .iter()
                .any(|item| item["flag"] == flag && item["value"] == "0")
        );
        assert!(preview(&result).contains(flag));
        assert!(
            result["warnings"]
                .as_array()
                .unwrap()
                .iter()
                .any(|warning| warning["code"] == "calibration_suspended"),
            "{result}"
        );
    }
}

#[test]
fn b10_supported_delay_is_previewed_for_a_batch_including_zero() {
    for delay in [0, 17] {
        let profile = ProfileValues {
            task_delay_sec: Some(delay),
            ..ProfileValues::default()
        };
        let result = prepare(
            &ProfileValues::default(),
            &profile,
            true,
            &["--tasks-file", "batch.yaml"],
        );
        assert_eq!(
            result["forwarded_summary"],
            json!([{"name": "task_delay_sec", "flag": "--task-delay", "value": delay.to_string()}])
        );
        let command = preview(&result);
        assert!(
            command.contains(&format!("--task-delay {delay}")),
            "{command}"
        );
        assert!(command.contains("--tasks-file") && command.contains("batch.yaml"));
    }
}

#[test]
fn b11_capability_changes_preserve_effective_profile_values() {
    let profile = ProfileValues {
        auto_calibration: Some(false),
        task_delay_sec: Some(17),
        ..ProfileValues::default()
    };
    let explicit = ProfileValues::default();
    let source = ["--speckit"];
    let before = prepare(&explicit, &profile, true, &source);
    let downgraded = prepare(&explicit, &profile, false, &source);
    let restored = prepare(&explicit, &profile, true, &source);

    for name in ["auto_calibration", "task_delay_sec"] {
        let original = option(&before, name);
        assert_eq!(original["forwarded"], true);
        assert_eq!(option(&downgraded, name)["forwarded"], false);
        for result in [&downgraded, &restored] {
            let retained = option(result, name);
            assert_eq!(retained["effective_value"], original["effective_value"]);
            assert_eq!(retained["origin"], "global_profile");
        }
    }
}
