use super::{
    atomic::{Revision, StorageError, Transaction},
    documents::{Document, DocumentError, Kind, Payload, Profile, Scope, valid_id},
};
use serde::{Deserialize, Serialize};
use std::{
    ffi::OsStr,
    path::{Component, Path, PathBuf},
};
use time::OffsetDateTime;

#[derive(Clone)]
pub struct RecoveryTarget {
    path: PathBuf,
    scope: String,
    kind: Kind,
}

impl RecoveryTarget {
    pub fn new(path: &Path, scope: &str, kind: Kind) -> Result<Self, DocumentError> {
        let expected = match (scope, kind) {
            ("global", Kind::Settings) => PathBuf::from("settings.yaml"),
            ("global", Kind::Catalog) => PathBuf::from("catalog.yaml"),
            ("global", Kind::Profile) => PathBuf::from("global-profile.yaml"),
            (id, kind) if valid_id(id) => Path::new("projects").join(id).join(match kind {
                Kind::Project => "project.yaml",
                Kind::Profile => "local-profile.yaml",
                Kind::History => "history.yaml",
                _ => return Err(DocumentError::Invalid),
            }),
            _ => return Err(DocumentError::Invalid),
        };
        if path != expected {
            return Err(DocumentError::Invalid);
        }
        Ok(Self {
            path: expected,
            scope: scope.into(),
            kind,
        })
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    pub fn kind(&self) -> Kind {
        self.kind
    }

    pub fn scope(&self) -> &str {
        &self.scope
    }

    pub(crate) fn profile_scope(&self) -> Scope {
        if self.scope == "global" {
            Scope::Global
        } else {
            Scope::Local
        }
    }

    pub fn backup_group(&self) -> PathBuf {
        let kind = match self.kind {
            Kind::Settings => "settings",
            Kind::Catalog => "catalog",
            Kind::Project => "project",
            Kind::Profile => "profile",
            Kind::History => "history",
            _ => unreachable!("checked when creating the target"),
        };
        Path::new(&self.scope).join(kind)
    }

    fn check<T: Payload>(&self) -> Result<(), DocumentError> {
        if self.kind == T::KIND {
            Ok(())
        } else {
            Err(DocumentError::WrongKind(self.kind))
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RecoveryReason {
    InvalidDocument,
    InvalidMigration,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct RecoveryIssue {
    expected_kind: Kind,
    scope: String,
    original: PathBuf,
    reason: RecoveryReason,
}

impl Payload for RecoveryIssue {
    const KIND: Kind = Kind::Recovery;

    fn is_valid(&self) -> bool {
        if self.scope != "global" && !valid_id(&self.scope) {
            return false;
        }
        let Ok(relative) = self
            .original
            .strip_prefix(Path::new("quarantine").join(&self.scope))
        else {
            return false;
        };
        let mut parts = relative.components();
        matches!(parts.next(), Some(Component::Normal(id)) if id.to_str().is_some_and(|id| id.len() == 64 && id.bytes().all(|byte| byte.is_ascii_hexdigit())))
            && parts.next() == Some(Component::Normal(OsStr::new("original.yaml")))
            && parts.next().is_none()
            && !matches!(self.expected_kind, Kind::Recovery | Kind::Export)
    }
}

impl RecoveryIssue {
    pub fn original(&self) -> &Path {
        &self.original
    }

    pub fn reason(&self) -> RecoveryReason {
        self.reason
    }
}

pub fn quarantine<T: Payload>(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
) -> Result<Option<RecoveryIssue>, StorageError> {
    target.check::<T>()?;
    let Some(bytes) = tx.read(target.path())? else {
        return Ok(None);
    };
    match Document::<T>::decode(&bytes) {
        Ok(_) => Ok(None),
        Err(error @ (DocumentError::FutureVersion(_) | DocumentError::OlderVersion(_))) => {
            Err(error.into())
        }
        Err(_) => {
            preserve_issue(tx, target, &bytes, RecoveryReason::InvalidDocument, None).map(Some)
        }
    }
}

pub(crate) fn quarantine_profile(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
) -> Result<Option<RecoveryIssue>, StorageError> {
    target.check::<Profile>()?;
    let Some(bytes) = tx.read(target.path())? else {
        return Ok(None);
    };
    let reason = match Document::<Profile>::decode(&bytes) {
        Err(DocumentError::OlderVersion(1)) => RecoveryReason::InvalidMigration,
        _ => RecoveryReason::InvalidDocument,
    };
    match Profile::upgrade(&bytes, target.profile_scope()) {
        Ok(_) => Ok(None),
        Err(error @ (DocumentError::FutureVersion(_) | DocumentError::OlderVersion(_))) => {
            Err(error.into())
        }
        Err(_) => preserve_issue(tx, target, &bytes, reason, None).map(Some),
    }
}

pub fn migrate<T: Payload>(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    now: OffsetDateTime,
    transform: impl FnOnce(u32, &[u8]) -> Result<Document<T>, DocumentError>,
) -> Result<Option<Revision>, StorageError> {
    target.check::<T>()?;
    let Some(source) = tx.read(target.path())? else {
        return Ok(None);
    };
    let version = match Document::<T>::decode(&source) {
        Ok(_) => return Ok(None),
        Err(DocumentError::OlderVersion(version)) => version,
        Err(error) => return Err(error.into()),
    };
    let (candidate, failure) = match transform(version, &source) {
        Ok(candidate) => match candidate.encode() {
            Ok(bytes) => {
                return tx
                    .publish(
                        target.path(),
                        &target.backup_group(),
                        Some(Revision::of(&source)),
                        &bytes,
                        now,
                        |_| Ok(()),
                    )
                    .map(Some);
            }
            Err(error) => (serde_yaml::to_string(&candidate).ok(), error),
        },
        Err(error) => (None, error),
    };
    preserve_issue(
        tx,
        target,
        &source,
        RecoveryReason::InvalidMigration,
        candidate.as_deref().map(str::as_bytes),
    )?;
    Err(failure.into())
}

pub fn selected_backup_path(
    target: &RecoveryTarget,
    selection: &OsStr,
) -> Result<PathBuf, DocumentError> {
    let name = Path::new(selection);
    if name.file_name() != Some(selection) || name.extension() != Some(OsStr::new("yaml")) {
        return Err(DocumentError::Invalid);
    }
    Ok(Path::new("backups").join(target.backup_group()).join(name))
}

pub fn restore<T: Payload>(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    issue: &RecoveryIssue,
    selected_backup: &OsStr,
    expected_backup: Revision,
    now: OffsetDateTime,
) -> Result<Revision, StorageError> {
    restore_with::<T>(
        tx,
        target,
        issue,
        selected_backup,
        expected_backup,
        now,
        |backup| {
            Document::<T>::decode(&backup)?;
            Ok(backup)
        },
    )
}

pub(crate) fn restore_profile(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    issue: &RecoveryIssue,
    selected_backup: &OsStr,
    expected_backup: Revision,
    now: OffsetDateTime,
) -> Result<Revision, StorageError> {
    restore_with::<Profile>(
        tx,
        target,
        issue,
        selected_backup,
        expected_backup,
        now,
        |backup| {
            let profile = Profile::upgrade(&backup, target.profile_scope())?;
            if Document::<Profile>::decode(&backup).is_ok() {
                Ok(backup)
            } else {
                profile.encode()
            }
        },
    )
}

fn restore_with<T: Payload>(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    issue: &RecoveryIssue,
    selected_backup: &OsStr,
    expected_backup: Revision,
    now: OffsetDateTime,
    prepare: impl FnOnce(Vec<u8>) -> Result<Vec<u8>, DocumentError>,
) -> Result<Revision, StorageError> {
    target.check::<T>()?;
    if !issue.is_valid() || issue.expected_kind != target.kind || issue.scope != target.scope {
        return Err(DocumentError::Invalid.into());
    }
    let backup = tx
        .read(&selected_backup_path(target, selected_backup)?)?
        .ok_or(StorageError::Conflict)?;
    if Revision::of(&backup) != expected_backup {
        return Err(StorageError::Conflict);
    }
    let backup = prepare(backup)?;
    let original = tx.read(issue.original())?.ok_or(StorageError::Conflict)?;
    if tx.read(target.path())?.as_deref() != Some(&original) {
        return Err(StorageError::Conflict);
    }
    if matches!(
        Document::<T>::decode(&original),
        Err(DocumentError::FutureVersion(_))
    ) {
        return Err(DocumentError::Invalid.into());
    }
    tx.publish(
        target.path(),
        &target.backup_group(),
        Some(Revision::of(&original)),
        &backup,
        now,
        |_| Ok(()),
    )
}

fn preserve_issue(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    source: &[u8],
    reason: RecoveryReason,
    candidate: Option<&[u8]>,
) -> Result<RecoveryIssue, StorageError> {
    let mut key = target.path().as_os_str().as_encoded_bytes().to_vec();
    key.extend(Revision::of(source).to_string().bytes());
    if let Some(candidate) = candidate {
        key.extend(Revision::of(candidate).to_string().bytes());
    }
    let folder = Path::new("quarantine")
        .join(&target.scope)
        .join(Revision::of(&key).to_string());
    let issue = RecoveryIssue {
        expected_kind: target.kind,
        scope: target.scope.clone(),
        original: folder.join("original.yaml"),
        reason,
    };

    let preserve = |path: &Path, bytes: &[u8]| match tx.read(path)? {
        Some(saved) if saved == bytes => Ok(()),
        Some(_) => Err(StorageError::Conflict),
        None => tx.preserve(path, bytes),
    };
    preserve(&issue.original, source)?;
    if let Some(candidate) = candidate {
        preserve(&folder.join("candidate.yaml"), candidate)?;
    }
    let document = Document::new(issue);
    preserve(&folder.join("recovery.yaml"), &document.encode()?)?;
    Ok(document.data)
}
