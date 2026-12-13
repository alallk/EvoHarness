use evoharness_desktop::{
    integrations::{
        cli::{CapabilityStatus, InvocationFailure, classify_capabilities, inspect},
        skill::{SkillActivity, inspect_evidence},
    },
    storage::documents::RepositoryIdentity,
};
use std::{path::Path, time::Duration};
use time::OffsetDateTime;

#[test]
fn cli_reports_absent_invalid_incompatible_timeout_and_usable() {
    let scratch = tempfile::tempdir().unwrap();
    let absent = inspect(
        Some(&scratch.path().join("absent.exe")),
        Duration::from_secs(1),
    );
    assert_eq!(absent.status, CapabilityStatus::Absent);

    assert_eq!(
        classify_capabilities(Ok(b"HTML contains secret sentinel")),
        CapabilityStatus::Incompatible,
    );
    assert_eq!(
        classify_capabilities(Ok(
            br#"{"contract_version":1,"product":"evoharness","version":"0.3.0","capabilities":[]}"#
        )),
        CapabilityStatus::Incompatible,
    );
    assert_eq!(
        classify_capabilities(Err(InvocationFailure::Timeout)),
        CapabilityStatus::InvocationError(InvocationFailure::Timeout),
    );
    assert_eq!(
        classify_capabilities(Ok(br#"{"contract_version":1,"product":"evoharness","version":"0.4.0","capabilities":["init-repo:1"]}"#)),
        CapabilityStatus::Usable {
            version: "0.4.0".into(),
            capabilities: vec!["init-repo:1".into()],
        },
    );
    let invalid = scratch.path().join("invalid.exe");
    std::fs::write(&invalid, b"secret sentinel").unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&invalid, std::fs::Permissions::from_mode(0o700)).unwrap();
    }
    assert!(matches!(
        inspect(Some(Path::new(&invalid)), Duration::from_secs(1)).status,
        CapabilityStatus::InvocationError(_),
    ));
}

#[test]
fn skill_requires_matching_identity_and_live_evidence() {
    let repo = RepositoryIdentity {
        volume: 15,
        file: 21,
    };
    let now = OffsetDateTime::parse(
        "2026-12-05T16:00:00Z",
        &time::format_description::well_known::Rfc3339,
    )
    .unwrap();
    let source = r#"{"contract_version":1,"source":"evoharness-skill","repository":{"volume":15,"file":21},"run_id":"run-1","state":"running","observed_at":"2026-12-05T15:59:00Z","valid_until":"2026-12-05T16:01:00Z"}"#;
    assert!(matches!(
        inspect_evidence(source.as_bytes(), &repo, now),
        SkillActivity::Active { .. }
    ));
    for invalid in [
        source.replace("16:01:00Z", "15:59:59Z"),
        source.replace("\"file\":21", "\"file\":22"),
        source.replace("evoharness-skill", "secret sentinel"),
    ] {
        assert_eq!(
            inspect_evidence(invalid.as_bytes(), &repo, now),
            SkillActivity::Unavailable
        );
    }
    let terminal = source.replace("running", "completed");
    assert!(matches!(
        inspect_evidence(terminal.as_bytes(), &repo, now),
        SkillActivity::Historical { .. }
    ));
}
