use super::process;
use crate::storage::documents::RepositoryIdentity;
use std::{
    path::{Path, PathBuf},
    process::Command,
    time::Duration,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ProjectPathError {
    Inaccessible,
    NotRepository,
    GitUnavailable,
    IdentityUnavailable,
}

pub struct ProjectPath {
    path: PathBuf,
    identity: RepositoryIdentity,
}

impl ProjectPath {
    pub fn inspect(path: &Path) -> Result<Self, ProjectPathError> {
        if !path.is_absolute() {
            return Err(ProjectPathError::Inaccessible);
        }
        let path = path
            .canonicalize()
            .map_err(|_| ProjectPathError::Inaccessible)?;
        if !path.is_dir() {
            return Err(ProjectPathError::Inaccessible);
        }
        let work_tree = git_path(&path, "--show-toplevel")?;
        if !same_directory(&work_tree, &path)? {
            return Err(ProjectPathError::NotRepository);
        }
        let git_directory = git_path(&path, "--absolute-git-dir")?;
        Ok(Self {
            path,
            identity: native_identity(&git_directory)?,
        })
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    pub fn identity(&self) -> &RepositoryIdentity {
        &self.identity
    }

    pub fn matches(&self, previous: &RepositoryIdentity) -> bool {
        self.identity == *previous
    }
}

fn same_directory(left: &Path, right: &Path) -> Result<bool, ProjectPathError> {
    Ok(native_identity(left)? == native_identity(right)?)
}

fn git_path(path: &Path, flag: &str) -> Result<PathBuf, ProjectPathError> {
    let mut command = Command::new("git");
    command
        .current_dir(path)
        .args(["rev-parse", "--path-format=absolute", flag]);
    for variable in ["GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_PREFIX"] {
        command.env_remove(variable);
    }
    let bytes =
        process::run(&mut command, Duration::from_secs(5)).map_err(|error| match error {
            process::ProcessError::Failed => ProjectPathError::NotRepository,
            _ => ProjectPathError::GitUnavailable,
        })?;
    let bytes = bytes.strip_suffix(b"\n").unwrap_or(&bytes);
    #[cfg(windows)]
    let path = PathBuf::from(
        std::str::from_utf8(bytes.strip_suffix(b"\r").unwrap_or(bytes))
            .map_err(|_| ProjectPathError::IdentityUnavailable)?,
    );
    #[cfg(unix)]
    let path = {
        use std::os::unix::ffi::OsStrExt;
        PathBuf::from(std::ffi::OsStr::from_bytes(bytes))
    };
    if !path.is_absolute() || !path.is_dir() {
        return Err(ProjectPathError::IdentityUnavailable);
    }
    Ok(path)
}

#[cfg(unix)]
fn native_identity(path: &Path) -> Result<RepositoryIdentity, ProjectPathError> {
    use std::os::unix::fs::MetadataExt;
    let metadata = path
        .metadata()
        .map_err(|_| ProjectPathError::IdentityUnavailable)?;
    Ok(RepositoryIdentity {
        volume: metadata.dev(),
        file: metadata.ino(),
    })
}

#[cfg(windows)]
fn native_identity(path: &Path) -> Result<RepositoryIdentity, ProjectPathError> {
    use std::{
        fs::OpenOptions,
        os::windows::{fs::OpenOptionsExt, io::AsRawHandle},
    };
    use windows_sys::Win32::Storage::FileSystem::{
        BY_HANDLE_FILE_INFORMATION, FILE_FLAG_BACKUP_SEMANTICS, GetFileInformationByHandle,
    };
    let directory = OpenOptions::new()
        .read(true)
        .custom_flags(FILE_FLAG_BACKUP_SEMANTICS)
        .open(path)
        .map_err(|_| ProjectPathError::IdentityUnavailable)?;
    let mut info = BY_HANDLE_FILE_INFORMATION::default();
    if unsafe { GetFileInformationByHandle(directory.as_raw_handle(), &mut info) } == 0 {
        return Err(ProjectPathError::IdentityUnavailable);
    }
    let file = (u64::from(info.nFileIndexHigh) << 32) | u64::from(info.nFileIndexLow);
    if file == 0 {
        return Err(ProjectPathError::IdentityUnavailable);
    }
    Ok(RepositoryIdentity {
        volume: info.dwVolumeSerialNumber.into(),
        file,
    })
}
