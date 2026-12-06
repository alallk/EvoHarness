use crate::{
    domain::{
        execution_control::StartError,
        onboarding::{Desktop, project_target},
    },
    storage::{
        documents::{Document, Mode, ProfileValues},
        execution_documents::{
            EXECUTION_STATE_FILENAME, ExecutionLock, ExecutionState, ExecutionStatus,
        },
    },
};
use std::{
    fs,
    path::{Path, PathBuf},
    process::Command,
    thread,
    time::{Duration, Instant},
};
use time::OffsetDateTime;

struct Scenario {
    scratch: tempfile::TempDir,
    desktop: Desktop,
    root: PathBuf,
}

impl Scenario {
    fn new() -> Self {
        let scratch = tempfile::tempdir().unwrap();
        let base = scratch.path().join("config");
        let desktop = Desktop::new(Some(base.clone()));
        let (mut settings, _) = desktop.settings().unwrap();
        settings.cli_path = Some(std::env::var_os("T012_CLI").unwrap().into());
        desktop.save_settings(settings, None).unwrap();
        Self {
            scratch,
            desktop,
            root: base.join("EvoHarness").join("Desktop"),
        }
    }

    fn register(&self, name: &str) -> (String, PathBuf) {
        let repository = self.scratch.path().join(name);
        assert!(
            Command::new("git")
                .args(["init", "--quiet"])
                .arg(&repository)
                .status()
                .unwrap()
                .success()
        );
        let (mut project, revision) = self
            .desktop
            .register(name, Mode::Skill, &repository)
            .unwrap();
        // Seed an already initialized CLI project without using a real EvoHarness.
        project.mode = Mode::Cli;
        let target = project_target(&project.id).unwrap();
        self.desktop
            .transaction()
            .unwrap()
            .commit(
                target.path(),
                &target.backup_group(),
                Some(revision),
                &Document::new(project.clone()),
                OffsetDateTime::now_utc(),
            )
            .unwrap();
        (project.id, repository)
    }

    fn prepare(&self, project: &str, timeout: i64) -> String {
        let explicit = ProfileValues {
            timeout_sec: Some(timeout),
            ..ProfileValues::default()
        };
        let prepared = self
            .desktop
            .prepare_with_installed_cli(project, &explicit, &["--speckit"])
            .unwrap();
        assert!(prepared.block_reason.is_none());
        assert!(prepared.preview.contains(&format!("--timeout {timeout}")));
        prepared.preparation_id
    }

    fn read_lock(&self) -> Vec<u8> {
        fs::read(self.root.join("execution.lock")).unwrap()
    }

    fn index(&self, project: &str) -> PathBuf {
        self.root
            .join("projects")
            .join(project)
            .join(EXECUTION_STATE_FILENAME)
    }
}

impl Drop for Scenario {
    fn drop(&mut self) {
        for name in ["first", "second"] {
            let _ = fs::write(self.scratch.path().join(name).join("finish"), b"");
        }
    }
}

fn invocation(repository: &Path) -> String {
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        match fs::read_to_string(repository.join("invocation.txt")) {
            Ok(evidence) => return evidence,
            Err(error)
                if error.kind() == std::io::ErrorKind::NotFound && Instant::now() < deadline =>
            {
                thread::sleep(Duration::from_millis(20));
            }
            Err(error) => panic!("B08: no invocation evidence in the project directory: {error}"),
        }
    }
}

#[test]
fn b08_requires_a_preparation_for_the_selected_project() {
    let scenario = Scenario::new();
    let (first, first_repo) = scenario.register("first");
    let (second, second_repo) = scenario.register("second");
    let preparation = scenario.prepare(&first, 90);
    let unknown = uuid::Uuid::new_v4().to_string();

    for (project, id) in [(&first, &unknown), (&second, &preparation)] {
        assert!(scenario.desktop.start_execution(project, id).is_err());
    }
    assert!(!scenario.root.join("execution.lock").exists());
    assert!(!scenario.index(&first).exists());
    assert!(!scenario.index(&second).exists());
    assert!(!first_repo.join("invocation.txt").exists());
    assert!(!second_repo.join("invocation.txt").exists());
}

#[test]
fn b12_persists_the_started_process_and_blocks_another_project() {
    let scenario = Scenario::new();
    let (first, first_repo) = scenario.register("first");
    let (second, second_repo) = scenario.register("second");
    let first_preparation = scenario.prepare(&first, 90);
    let second_preparation = scenario.prepare(&second, 120);

    let started = scenario
        .desktop
        .start_execution(&first, &first_preparation)
        .unwrap();
    let evidence = invocation(&first_repo);
    let mut lines = evidence.lines();
    let pid: u32 = lines.next().unwrap().parse().unwrap();
    let args: Vec<_> = lines.collect();
    assert_eq!(args.first(), Some(&"run"));
    let project_arg = args.windows(2).find(|pair| pair[0] == "--project").unwrap()[1];
    assert_eq!(
        fs::canonicalize(project_arg).unwrap(),
        fs::canonicalize(&first_repo).unwrap()
    );
    assert!(args.contains(&"--speckit"));
    assert!(args.windows(2).any(|pair| pair == ["--timeout", "90"]));
    assert!(!args.contains(&"120"));
    assert_eq!(started.pid, pid);

    let lock_bytes = scenario.read_lock();
    let lock = ExecutionLock::decode(&lock_bytes).unwrap();
    assert_eq!(lock.project_id, first);
    assert_eq!(lock.run_id, started.run_id);
    assert_eq!(lock.cli_pid, Some(pid));
    let index_bytes = fs::read(scenario.index(&first)).unwrap();
    let state = ExecutionState::decode(&index_bytes).unwrap();
    assert_eq!(state.status, ExecutionStatus::Active);
    assert_eq!(state.project_id, first);
    assert_eq!(state.run_id.as_deref(), Some(lock.run_id.as_str()));
    assert_eq!(state.lock.unwrap().cli_pid, Some(pid));

    let blocked = scenario
        .desktop
        .start_execution(&second, &second_preparation);
    assert!(matches!(blocked, Err(StartError::Active(active))
        if active.project_id == first && active.run_id == lock.run_id));
    assert_eq!(scenario.read_lock(), lock_bytes);
    assert_eq!(fs::read(scenario.index(&first)).unwrap(), index_bytes);
    assert!(!scenario.index(&second).exists());
    assert!(!second_repo.join("invocation.txt").exists());
}
