use evoharness_desktop::integrations::cli::classify_capabilities;
use serde_json::{Value, json};

fn classify_manifest(version: &str, capabilities: &[&str]) -> Value {
    let manifest = json!({
        "contract_version": 1,
        "product": "evoharness",
        "version": version,
        "capabilities": capabilities,
    });
    let status = classify_capabilities(Ok(manifest.to_string().as_bytes()));
    let status = serde_json::to_value(status).unwrap();
    assert_eq!(status["kind"], "usable");
    assert_eq!(status["detail"]["version"], version);
    status
}

#[test]
fn detects_each_advertised_execution_capability() {
    for identifier in ["auto-calibration:1", "task-delay:1"] {
        let status = classify_manifest("0.5.0", &["init-repo:1", identifier]);
        let exposed = status["detail"]["capabilities"]
            .as_array()
            .expect("usable status should expose recognized capabilities");
        assert!(exposed.contains(&json!(identifier)), "missing {identifier}");
        let execution_count = exposed.iter().filter(|item| *item != "init-repo:1").count();
        assert_eq!(execution_count, 1, "unexpected capabilities: {exposed:?}");
    }
}

#[test]
fn legacy_cli_exposes_no_execution_capabilities() {
    let status = classify_manifest("0.4.0", &["init-repo:1"]);
    let capabilities = &status["detail"]["capabilities"];
    if !capabilities.is_null() {
        assert!(
            capabilities
                .as_array()
                .unwrap()
                .iter()
                .all(|item| item == "init-repo:1")
        );
    }
}

#[test]
fn unknown_identifiers_do_not_change_the_classification() {
    let known = ["init-repo:1", "auto-calibration:1", "task-delay:1"];
    let mut mixed = known.to_vec();
    mixed.extend(["future-capability:1", "auto-calibration:2", "task-delay:2"]);
    assert_eq!(
        classify_manifest("0.5.0", &mixed),
        classify_manifest("0.5.0", &known)
    );
}
