use evoharness_desktop::storage::root::{RootError, StorageRoot, platform_config_directory};

#[test]
fn resolves_native_config_directory() {
    let base = platform_config_directory().unwrap();
    #[cfg(windows)]
    let expected = std::path::PathBuf::from(std::env::var_os("LOCALAPPDATA").unwrap());
    #[cfg(target_os = "macos")]
    let expected = std::path::PathBuf::from(std::env::var_os("HOME").unwrap())
        .join("Library/Application Support");
    #[cfg(target_os = "linux")]
    let expected = std::env::var_os("XDG_CONFIG_HOME")
        .map(std::path::PathBuf::from)
        .filter(|path| path.is_absolute())
        .unwrap_or_else(|| {
            std::path::PathBuf::from(std::env::var_os("HOME").unwrap()).join(".config")
        });
    assert_eq!(
        base.canonicalize().unwrap_or(base),
        expected.canonicalize().unwrap_or(expected)
    );
}

#[test]
fn requires_an_absolute_resolvable_base() {
    assert_eq!(
        StorageRoot::resolve(None, &[]).unwrap_err(),
        RootError::Unavailable
    );
    assert_eq!(
        StorageRoot::resolve(Some("relative".into()), &[]).unwrap_err(),
        RootError::Unavailable
    );
}

#[test]
fn excludes_repositories_in_both_directions() {
    let base = tempfile::tempdir().unwrap();
    let root = StorageRoot::resolve(Some(base.path().into()), &[]).unwrap();
    assert_eq!(
        root.path(),
        base.path()
            .canonicalize()
            .unwrap()
            .join("EvoHarness/Desktop")
    );
    for repository in [base.path().to_owned(), root.path().join("project")] {
        assert_eq!(
            StorageRoot::resolve(Some(base.path().into()), &[repository]).unwrap_err(),
            RootError::Overlap
        );
    }
    assert!(!root.path().exists());
}

#[test]
fn rejects_redirected_storage_components() {
    let base = tempfile::tempdir().unwrap();
    let outside = tempfile::tempdir().unwrap();
    let alias = base.path().join("EvoHarness");
    #[cfg(unix)]
    std::os::unix::fs::symlink(outside.path(), &alias).unwrap();
    #[cfg(windows)]
    assert!(
        std::process::Command::new("cmd")
            .args(["/C", "mklink", "/J"])
            .arg(&alias)
            .arg(outside.path())
            .output()
            .unwrap()
            .status
            .success()
    );
    assert_eq!(
        StorageRoot::resolve(Some(base.path().into()), &[]).unwrap_err(),
        RootError::Redirected
    );
}
