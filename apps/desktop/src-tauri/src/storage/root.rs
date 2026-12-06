use std::{
    fs,
    io::ErrorKind,
    path::{Component, Path, PathBuf},
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RootError {
    Unavailable,
    Overlap,
    Redirected,
}

#[derive(Debug, Clone)]
pub struct StorageRoot {
    base: PathBuf,
    path: PathBuf,
}

pub fn platform_config_directory() -> Option<PathBuf> {
    dirs::config_local_dir()
}

impl StorageRoot {
    pub(crate) fn at_path(path: &Path) -> Result<Self, RootError> {
        let base = canonical_location(path)?;
        Ok(Self {
            path: base.clone(),
            base,
        })
    }

    pub fn resolve(base: Option<PathBuf>, repositories: &[PathBuf]) -> Result<Self, RootError> {
        let base = canonical_location(&base.ok_or(RootError::Unavailable)?)?;
        let path = base.join("EvoHarness").join("Desktop");
        let root = Self { base, path };
        root.checked_path(Path::new(""))?;
        for repository in repositories {
            let repository = canonical_location(repository)?;
            if contains(&root.path, &repository) || contains(&repository, &root.path) {
                return Err(RootError::Overlap);
            }
        }
        Ok(root)
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    pub fn checked_path(&self, relative: &Path) -> Result<PathBuf, RootError> {
        if relative
            .components()
            .any(|component| !matches!(component, Component::Normal(_)))
        {
            return Err(RootError::Redirected);
        }

        if canonical_location(&self.base)? != self.base {
            return Err(RootError::Redirected);
        }
        let tail = self
            .path
            .strip_prefix(&self.base)
            .expect("root is under base");
        let mut current = self.base.clone();
        for component in tail.join(relative).components() {
            current.push(component);
            match fs::symlink_metadata(&current) {
                Ok(metadata) => {
                    #[cfg(windows)]
                    let redirected = {
                        use std::os::windows::fs::MetadataExt;
                        metadata.file_attributes() & 0x400 != 0
                    };
                    #[cfg(not(windows))]
                    let redirected = metadata.file_type().is_symlink();
                    if redirected {
                        return Err(RootError::Redirected);
                    }
                }
                Err(error) if error.kind() == ErrorKind::NotFound => {}
                Err(_) => return Err(RootError::Unavailable),
            }
        }
        Ok(current)
    }
}

fn canonical_location(path: &Path) -> Result<PathBuf, RootError> {
    if !path.is_absolute() || path.components().any(|part| part == Component::ParentDir) {
        return Err(RootError::Unavailable);
    }
    match path.canonicalize() {
        Ok(path) => Ok(path),
        Err(error) if error.kind() == ErrorKind::NotFound => {
            // An existing broken link must never be treated as a missing directory.
            match fs::symlink_metadata(path) {
                Err(error) if error.kind() == ErrorKind::NotFound => {}
                _ => return Err(RootError::Unavailable),
            }
            let parent = path.parent().ok_or(RootError::Unavailable)?;
            let name = path.file_name().ok_or(RootError::Unavailable)?;
            Ok(canonical_location(parent)?.join(name))
        }
        Err(_) => Err(RootError::Unavailable),
    }
}

fn contains(parent: &Path, child: &Path) -> bool {
    #[cfg(windows)]
    {
        use std::iter::zip;
        use std::os::windows::ffi::OsStrExt;
        parent.components().count() <= child.components().count()
            && zip(parent.components(), child.components()).all(|(left, right)| {
                let left: Vec<_> = left.as_os_str().encode_wide().collect();
                let right: Vec<_> = right.as_os_str().encode_wide().collect();
                // Compare using the same ordinal case folding used by Windows paths.
                unsafe {
                    CompareStringOrdinal(
                        left.as_ptr(),
                        left.len() as i32,
                        right.as_ptr(),
                        right.len() as i32,
                        1,
                    ) == 2
                }
            })
    }
    #[cfg(not(windows))]
    child.starts_with(parent)
}

#[cfg(windows)]
#[link(name = "kernel32")]
unsafe extern "system" {
    fn CompareStringOrdinal(
        left: *const u16,
        left_len: i32,
        right: *const u16,
        right_len: i32,
        ignore_case: i32,
    ) -> i32;
}
