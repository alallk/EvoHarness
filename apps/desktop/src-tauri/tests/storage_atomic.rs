use evoharness_desktop::storage::{
    atomic::{PublishPoint, Storage, StorageError},
    documents::{Document, Language, Settings},
    root::StorageRoot,
};
use std::{fs, path::Path};
use time::OffsetDateTime;

#[test]
fn failure_at_each_publish_boundary_leaves_a_complete_document() {
    for stop in [
        PublishPoint::BeforeBackup,
        PublishPoint::BeforeDocument,
        PublishPoint::AfterDocument,
    ] {
        let base = tempfile::tempdir().unwrap();
        let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
        let storage = Storage::new(root.clone());
        let path = Path::new("settings.yaml");
        let original = Document::new(Settings::default());
        let next = Document::new(Settings {
            language: Language::English,
            ..Settings::default()
        });
        let now = OffsetDateTime::UNIX_EPOCH;
        let revision = storage
            .transaction()
            .unwrap()
            .commit(path, Path::new("global/settings"), None, &original, now)
            .unwrap();
        let result = storage.transaction().unwrap().commit_with_checkpoint(
            path,
            Path::new("global/settings"),
            Some(revision),
            &next,
            now,
            |point| {
                if point == stop {
                    Err(StorageError::Interrupted)
                } else {
                    Ok(())
                }
            },
        );
        assert_eq!(result, Err(StorageError::Interrupted));
        let expected = if stop == PublishPoint::AfterDocument {
            &next
        } else {
            &original
        };
        assert_eq!(
            fs::read(root.path().join(path)).unwrap(),
            expected.encode().unwrap()
        );
        let backups = root.path().join("backups/global/settings");
        let copies: Vec<_> = fs::read_dir(backups).unwrap().collect();
        assert_eq!(
            copies.len(),
            usize::from(stop != PublishPoint::BeforeBackup)
        );
        if let Some(copy) = copies.into_iter().next() {
            assert_eq!(
                fs::read(copy.unwrap().path()).unwrap(),
                original.encode().unwrap()
            );
        }
    }
}

#[test]
fn stale_writer_cannot_overwrite_a_committed_revision() {
    let base = tempfile::tempdir().unwrap();
    let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
    let storage = Storage::new(root.clone());
    let path = Path::new("settings.yaml");
    let scope = Path::new("global/settings");
    let now = OffsetDateTime::UNIX_EPOCH;
    let original = Document::new(Settings::default());
    let updated = Document::new(Settings {
        language: Language::English,
        ..Settings::default()
    });
    let revision = storage
        .transaction()
        .unwrap()
        .commit(path, scope, None, &original, now)
        .unwrap();
    let writer = std::thread::spawn(move || {
        Storage::new(root)
            .transaction()
            .unwrap()
            .commit(path, scope, Some(revision), &updated, now)
    });
    writer.join().unwrap().unwrap();
    assert_eq!(
        storage
            .transaction()
            .unwrap()
            .commit(path, scope, Some(revision), &original, now),
        Err(StorageError::Conflict)
    );
}
