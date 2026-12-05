use super::{
    atomic::{Revision, StorageError, Transaction},
    documents::{Document, DocumentError, History},
    recovery::RecoveryTarget,
};
use std::{
    ffi::{OsStr, OsString},
    fs,
    io::ErrorKind,
    path::Path,
};
use time::{Duration, OffsetDateTime};

pub fn prune_backups(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    limit: Option<u32>,
    protected: &[OsString],
) -> Result<(), StorageError> {
    let Some(limit) = limit else { return Ok(()) };
    if limit == 0 {
        return Err(DocumentError::Invalid.into());
    }
    let group = Path::new("backups").join(target.backup_group());
    let entries = match fs::read_dir(tx.root.checked_path(&group)?) {
        Ok(entries) => entries,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(()),
        Err(error) => return Err(error.into()),
    };
    let mut copies = Vec::new();
    for entry in entries {
        let entry = entry?;
        let name = entry.file_name();
        if let Some(timestamp) = backup_timestamp(&name) {
            tx.root.checked_path(&group.join(&name))?;
            if entry.file_type()?.is_file() {
                copies.push((timestamp, name));
            }
        }
    }
    copies.sort_unstable_by(|left, right| right.cmp(left));
    for (_, name) in copies.into_iter().skip(limit as usize) {
        if !protected.contains(&name) {
            fs::remove_file(tx.root.checked_path(&group.join(name))?)?;
        }
    }
    Ok(())
}

fn backup_timestamp(name: &OsStr) -> Option<i128> {
    let stem = name.to_str()?.strip_suffix(".yaml")?;
    let (stamp, id) = stem.rsplit_once('-')?;
    if id.is_empty() || !id.bytes().all(|byte| byte.is_ascii_alphanumeric()) {
        return None;
    }
    stamp.parse().ok()
}

pub fn prune_history(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    days: Option<u32>,
    now: OffsetDateTime,
) -> Result<(), StorageError> {
    let Some(days) = days else { return Ok(()) };
    if days == 0 || target.backup_group().file_name() != Some(OsStr::new("history")) {
        return Err(DocumentError::Invalid.into());
    }
    let Some(bytes) = tx.read(target.path())? else {
        return Ok(());
    };
    let mut history = Document::<History>::decode(&bytes)?;
    let previous_count = history.data.entries.len();
    let age_limit = Duration::days(i64::from(days));
    history
        .data
        .entries
        .retain(|entry| now - entry.date_utc <= age_limit);
    if history.data.entries.len() != previous_count {
        tx.commit(
            target.path(),
            &target.backup_group(),
            Some(Revision::of(&bytes)),
            &history,
            now,
        )?;
    }
    Ok(())
}
