use evoharness_desktop::storage::{
    atomic::{Revision, Storage},
    documents::{Document, DocumentError, Kind, Language, Payload, Settings},
    recovery::{RecoveryReason, RecoveryTarget, migrate, quarantine, restore},
    root::StorageRoot,
};
use serde::{Deserialize, Serialize};
use std::path::Path;
use time::OffsetDateTime;

#[derive(Serialize, Deserialize)]
struct NextSettings {
    language: Language,
    #[serde(default = "default_count")]
    count: u32,
}

fn default_count() -> u32 {
    10
}

impl Payload for NextSettings {
    const KIND: Kind = Kind::Settings;
    const VERSION: u32 = 2;
    fn is_valid(&self) -> bool {
        self.count > 0
    }
}

#[test]
fn migration_backs_up_original_and_applies_new_defaults() {
    let base = tempfile::tempdir().unwrap();
    let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
    let storage = Storage::new(root.clone());
    let tx = storage.transaction().unwrap();
    let target = RecoveryTarget::new(Path::new("settings.yaml"), "global", Kind::Settings).unwrap();
    let now = OffsetDateTime::UNIX_EPOCH;
    let initial = Document::new(Settings {
        language: Language::English,
        ..Settings::default()
    });
    tx.commit(target.path(), &target.backup_group(), None, &initial, now)
        .unwrap();
    migrate::<NextSettings>(&tx, &target, now, |version, source| {
        assert_eq!(version, 1);
        let previous = Document::<Settings>::decode(source)?;
        Ok(Document::new(NextSettings {
            language: previous.data.language,
            count: default_count(),
        }))
    })
    .unwrap();
    let document =
        Document::<NextSettings>::decode(&tx.read(target.path()).unwrap().unwrap()).unwrap();
    assert!(document.data.language == Language::English);
    assert_eq!(document.data.count, 10);
    let backup = std::fs::read_dir(root.path().join("backups").join(target.backup_group()))
        .unwrap()
        .next()
        .unwrap()
        .unwrap();
    assert_eq!(
        std::fs::read(backup.path()).unwrap(),
        initial.encode().unwrap()
    );
}

#[test]
fn recovery_preserves_invalid_bytes_and_requires_selected_valid_backup() {
    let base = tempfile::tempdir().unwrap();
    let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
    let storage = Storage::new(root.clone());
    let tx = storage.transaction().unwrap();
    let target = RecoveryTarget::new(Path::new("settings.yaml"), "global", Kind::Settings).unwrap();
    let now = OffsetDateTime::UNIX_EPOCH;
    let original = Document::new(Settings::default());
    let revision = tx
        .commit(target.path(), &target.backup_group(), None, &original, now)
        .unwrap();
    tx.commit(
        target.path(),
        &target.backup_group(),
        Some(revision),
        &original,
        now,
    )
    .unwrap();
    let destination = root.path().join(target.path());
    let invalid = b"secret-sentinel: [";
    std::fs::write(&destination, invalid).unwrap();
    let issue = quarantine::<Settings>(&tx, &target).unwrap().unwrap();
    assert_eq!(issue.reason(), RecoveryReason::InvalidDocument);
    assert_eq!(
        std::fs::read(root.path().join(issue.original())).unwrap(),
        invalid
    );
    let directory = root.path().join("backups").join(target.backup_group());
    let backup = std::fs::read_dir(&directory)
        .unwrap()
        .next()
        .unwrap()
        .unwrap()
        .file_name();
    assert!(
        restore::<Settings>(&tx, &target, &issue, "missing.yaml".as_ref(), revision, now).is_err()
    );
    assert!(
        restore::<Settings>(&tx, &target, &issue, &backup, Revision::of(invalid), now).is_err()
    );
    assert_eq!(std::fs::read(&destination).unwrap(), invalid);
    restore::<Settings>(&tx, &target, &issue, &backup, revision, now).unwrap();
    assert_eq!(
        std::fs::read(&destination).unwrap(),
        original.encode().unwrap()
    );
}

#[test]
fn future_versions_are_left_intact() {
    let base = tempfile::tempdir().unwrap();
    let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
    let storage = Storage::new(root.clone());
    let tx = storage.transaction().unwrap();
    let target = RecoveryTarget::new(Path::new("settings.yaml"), "global", Kind::Settings).unwrap();
    let bytes = b"kind: settings\nschema_version: 99\ndata: whatever\n";
    std::fs::write(root.path().join(target.path()), bytes).unwrap();
    assert!(matches!(
        quarantine::<Settings>(&tx, &target),
        Err(evoharness_desktop::storage::atomic::StorageError::Document(
            DocumentError::FutureVersion(99)
        ))
    ));
    assert_eq!(tx.read(target.path()).unwrap().unwrap(), bytes);
    assert!(!root.path().join("quarantine").exists());
}

#[test]
fn invalid_migration_preserves_source_and_rejected_candidate() {
    let base = tempfile::tempdir().unwrap();
    let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
    let storage = Storage::new(root.clone());
    let tx = storage.transaction().unwrap();
    let target = RecoveryTarget::new(Path::new("settings.yaml"), "global", Kind::Settings).unwrap();
    let now = OffsetDateTime::UNIX_EPOCH;
    let initial = Document::new(Settings::default());
    tx.commit(target.path(), &target.backup_group(), None, &initial, now)
        .unwrap();
    let failed = migrate::<NextSettings>(&tx, &target, now, |_, _| {
        Ok(Document::new(NextSettings {
            language: Language::English,
            count: 0,
        }))
    });
    assert!(failed.is_err());
    assert_eq!(
        tx.read(target.path()).unwrap().unwrap(),
        initial.encode().unwrap()
    );
    let issue = std::fs::read_dir(root.path().join("quarantine/global"))
        .unwrap()
        .next()
        .unwrap()
        .unwrap()
        .path();
    assert_eq!(
        std::fs::read(issue.join("original.yaml")).unwrap(),
        initial.encode().unwrap()
    );
    assert!(
        std::fs::read_to_string(issue.join("candidate.yaml"))
            .unwrap()
            .contains("count: 0")
    );
    let meta = std::fs::read_to_string(issue.join("recovery.yaml")).unwrap();
    assert!(meta.contains("invalid_migration"));
    assert!(!meta.contains("count:"));
}
