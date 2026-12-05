use evoharness_desktop::{
    domain::consent::{Action, Binding, Consent, InvalidProposal},
    ipc::redaction,
    storage::{atomic::Revision, documents::Profile},
};
use std::path::PathBuf;
use time::{Duration, OffsetDateTime};

fn binding() -> Binding {
    Binding {
        action: Action::ExportProfileWithSecrets,
        scope: "global".into(),
        destination: PathBuf::from("target.yaml"),
        revision: Some(Revision::of(b"current")),
        content: Some(Revision::of(b"proposed")),
    }
}

#[test]
fn confirmation_is_one_use_and_checks_action_destination_revision_content_and_expiry() {
    let proposals = Consent::default();
    let now = OffsetDateTime::UNIX_EPOCH;
    let proposal = proposals.propose(binding(), "payload", now).unwrap();
    assert_eq!(
        proposals.confirm(proposal, now, |binding, _| Ok(binding.clone())),
        Ok("payload")
    );
    assert_eq!(
        proposals.confirm(proposal, now, |binding, _| Ok(binding.clone())),
        Err(InvalidProposal)
    );

    for change in [
        |value: &mut Binding| value.action = Action::ExportProfile,
        |value: &mut Binding| value.scope = "project".into(),
        |value: &mut Binding| value.destination = "different.yaml".into(),
        |value: &mut Binding| value.revision = None,
        |value: &mut Binding| value.content = None,
    ] {
        let proposal = proposals.propose(binding(), "payload", now).unwrap();
        assert_eq!(
            proposals.confirm(proposal, now, |observed, _| {
                let mut observed = observed.clone();
                change(&mut observed);
                Ok(observed)
            }),
            Err(InvalidProposal)
        );
    }

    let expired = proposals.propose(binding(), "payload", now).unwrap();
    assert_eq!(
        proposals.confirm(expired, now + Duration::minutes(5), |binding, _| Ok(
            binding.clone()
        )),
        Err(InvalidProposal)
    );
    let cancelled = proposals.propose(binding(), "payload", now).unwrap();
    proposals.cancel(cancelled).unwrap();
    assert_eq!(
        proposals.confirm(cancelled, now, |binding, _| Ok(binding.clone())),
        Err(InvalidProposal)
    );
}

#[test]
fn profile_projection_preserves_presence_and_suppresses_secret_values() {
    let mut profile = Profile::default();
    profile
        .secrets
        .insert("token".into(), "privacy-test-sentinel".into());
    let json = serde_json::to_string(&redaction::profile(&profile)).unwrap();
    assert!(json.contains("\"token\":true"));
    assert!(!json.contains("privacy-test-sentinel"));
}

#[test]
fn transfer_previews_never_expose_secrets_and_confirmations_recheck_paths() {
    use evoharness_desktop::domain::{
        onboarding::Desktop,
        profiles::{ProfileChanges, ProfileScope, SecretChange},
    };
    use evoharness_desktop::storage::documents::{OptionValue, ProfileOption};
    use std::collections::BTreeMap;

    let scratch = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(scratch.path().join("configuration")));
    let scope = ProfileScope::Global;
    let sentinel = "private-profile-test-sentinel";
    desktop
        .save_profile(
            &scope,
            None,
            ProfileChanges {
                options: BTreeMap::from([(
                    "retries".into(),
                    Some(ProfileOption {
                        active: true,
                        value: OptionValue::Integer(3),
                    }),
                )]),
                secrets: BTreeMap::from([(
                    "token".into(),
                    SecretChange::Replace {
                        value: sentinel.into(),
                    },
                )]),
            },
        )
        .unwrap();

    let public_path = scratch.path().join("public.yaml");
    let public = desktop
        .preview_profile_export(&public_path, scope.clone(), false)
        .unwrap();
    assert!(!public_path.exists());
    desktop
        .confirm_operation(&public.proposal.proposal_id.to_string())
        .unwrap();
    let bytes = std::fs::read_to_string(&public_path).unwrap();
    assert!(!bytes.contains(sentinel));
    assert!(!bytes.contains("secrets"));

    let secret_path = scratch.path().join("secret.yaml");
    let sensitive = desktop
        .preview_profile_export(&secret_path, scope.clone(), true)
        .unwrap();
    assert!(
        !serde_json::to_string(&sensitive)
            .unwrap()
            .contains(sentinel)
    );
    desktop
        .cancel_operation(&sensitive.proposal.proposal_id.to_string())
        .unwrap();
    assert!(
        desktop
            .confirm_operation(&sensitive.proposal.proposal_id.to_string())
            .is_err()
    );
    assert!(!secret_path.exists());

    let sensitive = desktop
        .preview_profile_export(&secret_path, scope.clone(), true)
        .unwrap();
    desktop
        .confirm_operation(&sensitive.proposal.proposal_id.to_string())
        .unwrap();
    assert!(
        std::fs::read_to_string(&secret_path)
            .unwrap()
            .contains(sentinel)
    );
    let import = desktop
        .preview_profile_import(&secret_path, scope.clone())
        .unwrap();
    assert!(!serde_json::to_string(&import).unwrap().contains(sentinel));
    assert_eq!(import.inactive_options, ["retries"]);
    std::fs::write(&secret_path, &bytes).unwrap();
    assert!(
        desktop
            .confirm_operation(&import.proposal.proposal_id.to_string())
            .is_err()
    );
    assert!(desktop.get_profile(&scope).unwrap().0.options["retries"].active);
    let import = desktop
        .preview_profile_import(&secret_path, scope.clone())
        .unwrap();
    desktop
        .confirm_operation(&import.proposal.proposal_id.to_string())
        .unwrap();
    assert!(!desktop.get_profile(&scope).unwrap().0.options["retries"].active);

    let overwrite = desktop
        .preview_profile_export(&public_path, scope, false)
        .unwrap();
    std::fs::write(&public_path, b"external edit").unwrap();
    assert!(
        desktop
            .confirm_operation(&overwrite.proposal.proposal_id.to_string())
            .is_err()
    );
    assert_eq!(std::fs::read(public_path).unwrap(), b"external edit");
}

#[test]
fn invalid_import_preserves_an_existing_profile() {
    use evoharness_desktop::domain::{
        onboarding::Desktop,
        profiles::{ProfileChanges, ProfileScope, SecretChange},
    };
    use std::collections::BTreeMap;
    let scratch = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(scratch.path().join("configuration")));
    let scope = ProfileScope::Global;
    let (_, revision) = desktop
        .save_profile(
            &scope,
            None,
            ProfileChanges {
                options: BTreeMap::new(),
                secrets: BTreeMap::from([(
                    "token".into(),
                    SecretChange::Replace {
                        value: "privacy-test-sentinel".into(),
                    },
                )]),
            },
        )
        .unwrap();
    let invalid = scratch.path().join("invalid.yaml");
    std::fs::write(
        &invalid,
        "kind: export\nschema_version: 1\ndata: {scope: local}\n",
    )
    .unwrap();
    assert!(
        desktop
            .preview_profile_import(&invalid, scope.clone())
            .is_err()
    );
    let (saved, actual) = desktop.get_profile(&scope).unwrap();
    assert_eq!(actual, Some(revision));
    assert_eq!(saved.secrets["token"], "privacy-test-sentinel");
}
