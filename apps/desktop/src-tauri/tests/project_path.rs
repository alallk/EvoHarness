use evoharness_desktop::integrations::project_path::{ProjectPath, ProjectPathError};
use std::{fs, path::Path, process::Command};

fn git_repository(path: &Path) {
    fs::create_dir_all(path).unwrap();
    assert!(
        Command::new("git")
            .arg("init")
            .arg(path)
            .output()
            .unwrap()
            .status
            .success()
    );
}

#[test]
fn resolves_aliases_to_the_same_repository() {
    let scratch = tempfile::tempdir().unwrap();
    let repo = scratch.path().join("repo");
    git_repository(&repo);
    let child = repo.join("child");
    fs::create_dir(&child).unwrap();
    let original = ProjectPath::inspect(&repo).unwrap();
    let alias = ProjectPath::inspect(&child.join("..")).unwrap();
    assert_eq!(original.path(), alias.path());
    assert!(alias.matches(original.identity()));
}

#[test]
fn verifies_moves_without_accepting_different_repositories() {
    let scratch = tempfile::tempdir().unwrap();
    let repo = scratch.path().join("repo");
    git_repository(&repo);
    let original = ProjectPath::inspect(&repo).unwrap();
    let moved = scratch.path().join("moved");
    fs::rename(&repo, &moved).unwrap();
    assert!(matches!(
        ProjectPath::inspect(&repo),
        Err(ProjectPathError::Inaccessible)
    ));
    assert!(
        ProjectPath::inspect(&moved)
            .unwrap()
            .matches(original.identity())
    );
    git_repository(&repo);
    assert!(
        !ProjectPath::inspect(&repo)
            .unwrap()
            .matches(original.identity())
    );
    assert!(matches!(
        ProjectPath::inspect(scratch.path()),
        Err(ProjectPathError::NotRepository)
    ));
}
