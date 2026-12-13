use evoharness_desktop::storage::{
    atomic::Storage,
    documents::{Document, History, HistoryEntry, Kind, Retention, Settings},
    recovery::RecoveryTarget,
    retention::{prune_backups, prune_history},
    root::StorageRoot,
};
use std::path::Path;
use time::{Duration, OffsetDateTime};

#[test]
fn retains_newest_per_group_and_preserves_selected_recovery_copy() {
    let base = tempfile::tempdir().unwrap();
    let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
    let storage = Storage::new(root.clone());
    let tx = storage.transaction().unwrap();
    let settings = Document::new(Settings::default());
    let target = RecoveryTarget::new(Path::new("settings.yaml"), "global", Kind::Settings).unwrap();
    let now = OffsetDateTime::UNIX_EPOCH;
    let mut revision = None;
    for second in 0..12 {
        revision = Some(
            tx.commit(
                target.path(),
                &target.backup_group(),
                revision,
                &settings,
                now + Duration::seconds(second),
            )
            .unwrap(),
        );
    }
    let group = root.path().join("backups").join(target.backup_group());
    let files = || {
        std::fs::read_dir(&group)
            .unwrap()
            .map(|entry| entry.unwrap().file_name())
            .collect::<Vec<_>>()
    };
    assert_eq!(files().len(), 11);
    prune_backups(&tx, &target, None, &[]).unwrap();
    assert_eq!(files().len(), 11);
    let oldest = files()
        .into_iter()
        .find(|name| name.to_string_lossy().starts_with("1000000000-"))
        .unwrap();
    prune_backups(&tx, &target, Some(10), std::slice::from_ref(&oldest)).unwrap();
    assert_eq!(files().len(), 11);
    prune_backups(&tx, &target, Some(10), &[]).unwrap();
    assert_eq!(files().len(), 10);
    assert!(!files().contains(&oldest));
}

#[test]
fn history_cutoff_uses_utc_and_can_be_disabled() {
    let base = tempfile::tempdir().unwrap();
    let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
    let storage = Storage::new(root);
    let tx = storage.transaction().unwrap();
    let id = "0123456789abcdef0123456789abcdef";
    let path = Path::new("projects").join(id).join("history.yaml");
    let target = RecoveryTarget::new(&path, id, Kind::History).unwrap();
    let now = OffsetDateTime::UNIX_EPOCH + Duration::days(100);
    let original = Document::new(History {
        entries: [89, 90, 91]
            .into_iter()
            .map(|days| HistoryEntry {
                date_utc: now - Duration::days(days),
                origin: None,
            })
            .collect(),
    });
    tx.commit(target.path(), &target.backup_group(), None, &original, now)
        .unwrap();
    prune_history(&tx, &target, None, now).unwrap();
    assert_eq!(tx.read(&path).unwrap().unwrap(), original.encode().unwrap());
    prune_history(&tx, &target, Retention::default().history_days, now).unwrap();
    let retained = Document::<History>::decode(&tx.read(&path).unwrap().unwrap()).unwrap();
    assert_eq!(retained.data.entries.len(), 2);
    assert_eq!(retained.data.entries[0].date_utc, now - Duration::days(89));
    assert_eq!(retained.data.entries[1].date_utc, now - Duration::days(90));
}
