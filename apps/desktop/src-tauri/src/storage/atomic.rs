use super::{
    documents::{Document, DocumentError, Payload},
    root::{RootError, StorageRoot},
};
use sha2::{Digest, Sha256};
use std::{
    fs::{self, File, OpenOptions},
    io::{self, Write},
    path::{Path, PathBuf},
};
use time::OffsetDateTime;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Revision([u8; 32]);

impl Revision {
    pub fn of(bytes: &[u8]) -> Self {
        Self(Sha256::digest(bytes).into())
    }
}

impl std::fmt::Display for Revision {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        for byte in self.0 {
            write!(formatter, "{byte:02x}")?;
        }
        Ok(())
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum StorageError {
    Root(RootError),
    Io(io::ErrorKind),
    Document(DocumentError),
    Conflict,
    Interrupted,
}

impl From<RootError> for StorageError {
    fn from(error: RootError) -> Self {
        Self::Root(error)
    }
}

impl From<io::Error> for StorageError {
    fn from(error: io::Error) -> Self {
        Self::Io(error.kind())
    }
}

impl From<DocumentError> for StorageError {
    fn from(error: DocumentError) -> Self {
        Self::Document(error)
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum PublishPoint {
    BeforeBackup,
    BeforeDocument,
    AfterDocument,
}

pub struct Storage {
    root: StorageRoot,
}

pub struct Transaction<'a> {
    pub(crate) root: &'a StorageRoot,
    _lock: File,
}

impl Storage {
    pub fn new(root: StorageRoot) -> Self {
        Self { root }
    }

    pub fn transaction(&self) -> Result<Transaction<'_>, StorageError> {
        let lock_path = self.root.checked_path(Path::new(".lock"))?;
        fs::create_dir_all(self.root.path())?;
        let lock = OpenOptions::new()
            .create(true)
            .truncate(false)
            .write(true)
            .read(true)
            .open(lock_path)?;
        fs2::FileExt::lock_exclusive(&lock)?;
        Ok(Transaction {
            root: &self.root,
            _lock: lock,
        })
    }
}

impl Transaction<'_> {
    pub(crate) fn remove(&self, path: &Path) -> Result<(), StorageError> {
        let destination = self.root.checked_path(path)?;
        let parent = destination.parent().ok_or(RootError::Unavailable)?;
        fs::remove_file(&destination)?;
        sync_directory(parent)?;
        Ok(())
    }

    pub fn read(&self, path: &Path) -> Result<Option<Vec<u8>>, StorageError> {
        let path = self.root.checked_path(path)?;
        match fs::read(path) {
            Ok(bytes) => Ok(Some(bytes)),
            Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(None),
            Err(error) => Err(error.into()),
        }
    }

    pub fn commit<T: Payload>(
        &self,
        path: &Path,
        backup_scope: &Path,
        expected: Option<Revision>,
        document: &Document<T>,
        now: OffsetDateTime,
    ) -> Result<Revision, StorageError> {
        self.commit_with_checkpoint(path, backup_scope, expected, document, now, |_| Ok(()))
    }

    pub fn commit_with_checkpoint<T: Payload>(
        &self,
        path: &Path,
        backup_scope: &Path,
        expected: Option<Revision>,
        document: &Document<T>,
        now: OffsetDateTime,
        checkpoint: impl FnMut(PublishPoint) -> Result<(), StorageError>,
    ) -> Result<Revision, StorageError> {
        self.publish(
            path,
            backup_scope,
            expected,
            &document.encode()?,
            now,
            checkpoint,
        )
    }

    pub(crate) fn publish(
        &self,
        path: &Path,
        backup_scope: &Path,
        expected: Option<Revision>,
        bytes: &[u8],
        now: OffsetDateTime,
        mut checkpoint: impl FnMut(PublishPoint) -> Result<(), StorageError>,
    ) -> Result<Revision, StorageError> {
        let old = self.read(path)?;
        if old.as_deref().map(Revision::of) != expected {
            return Err(StorageError::Conflict);
        }
        let destination = self.root.checked_path(path)?;
        let parent = destination.parent().ok_or(RootError::Unavailable)?;
        let candidate = stage(parent, bytes)?;
        if let Some(old) = old {
            let backup_dir = self
                .root
                .checked_path(&Path::new("backups").join(backup_scope))?;
            let stamp = now.unix_timestamp_nanos();
            fs::create_dir_all(&backup_dir)?;
            let mut staged = tempfile::Builder::new()
                .prefix(&format!("{stamp}-"))
                .suffix(".tmp")
                .tempfile_in(&backup_dir)?;
            staged.write_all(&old)?;
            staged.as_file().sync_all()?;
            let backup_path = staged.path().with_extension("yaml");
            checkpoint(PublishPoint::BeforeBackup)?;
            staged
                .persist_noclobber(&backup_path)
                .map_err(|error| error.error)?;
            sync_directory(&backup_dir)?;
        }
        checkpoint(PublishPoint::BeforeDocument)?;
        replace(candidate, &destination)?;
        checkpoint(PublishPoint::AfterDocument)?;
        Ok(Revision::of(bytes))
    }

    pub(crate) fn replace_without_backup<T: Payload>(
        &self,
        path: &Path,
        expected: Revision,
        document: &Document<T>,
    ) -> Result<Revision, StorageError> {
        if self.read(path)?.as_deref().map(Revision::of) != Some(expected) {
            return Err(StorageError::Conflict);
        }
        let bytes = document.encode()?;
        let destination = self.root.checked_path(path)?;
        let parent = destination.parent().ok_or(RootError::Unavailable)?;
        replace(stage(parent, &bytes)?, &destination)?;
        Ok(Revision::of(&bytes))
    }

    pub(crate) fn preserve(&self, path: &Path, bytes: &[u8]) -> Result<(), StorageError> {
        let path = self.root.checked_path(path)?;
        let parent = path.parent().ok_or(RootError::Unavailable)?;
        let staged = stage(parent, bytes)?;
        staged
            .persist_noclobber(&path)
            .map_err(|error| error.error)?;
        sync_directory(parent)?;
        Ok(())
    }
}

fn stage(parent: &Path, bytes: &[u8]) -> Result<tempfile::NamedTempFile, StorageError> {
    fs::create_dir_all(parent)?;
    let mut temporary = tempfile::Builder::new()
        .suffix(".tmp")
        .tempfile_in(parent)?;
    temporary.write_all(bytes)?;
    temporary.as_file().sync_all()?;
    Ok(temporary)
}

fn replace(file: tempfile::NamedTempFile, destination: &PathBuf) -> Result<(), StorageError> {
    file.persist(destination)
        .map_err(|error| error.error)?
        .sync_all()?;
    sync_directory(destination.parent().ok_or(RootError::Unavailable)?)?;
    Ok(())
}

fn sync_directory(directory: &Path) -> io::Result<()> {
    #[cfg(unix)]
    File::open(directory)?.sync_all()?;
    #[cfg(not(unix))]
    let _ = directory;
    Ok(())
}
