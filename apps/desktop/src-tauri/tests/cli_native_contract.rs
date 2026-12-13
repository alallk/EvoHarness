use evoharness_desktop::integrations::{
    cli::{CapabilityStatus, initialize, inspect},
    project_path::ProjectPath,
};
use std::{path::PathBuf, process::Command, time::Duration};

#[test]
#[ignore = "requires a freshly installed EvoHarness CLI"]
fn installed_cli_preserves_protected_files_and_existing_config() {
    let cli = PathBuf::from(std::env::var_os("EVOHARNESS_DESKTOP_TEST_CLI").unwrap());
    let scratch = tempfile::tempdir().unwrap();
    assert!(
        Command::new("git")
            .args(["init", "-q"])
            .arg(scratch.path())
            .status()
            .unwrap()
            .success()
    );
    let timeout = Duration::from_secs(20);
    let project = ProjectPath::inspect(scratch.path()).unwrap();
    for protected in ["specs", ".specs", ".specify"] {
        let directory = scratch.path().join(protected);
        std::fs::create_dir(&directory).unwrap();
        std::fs::write(directory.join("untouched"), b"test sentinel").unwrap();
    }
    assert!(matches!(
        inspect(Some(&cli), timeout).status,
        CapabilityStatus::Usable { .. }
    ));
    assert!(!scratch.path().join(".harness").exists());
    initialize(Some(&cli), &project, timeout).unwrap();
    let config = scratch.path().join(".harness/config.yaml");
    let original = std::fs::read(&config).unwrap();
    let mut modified = original;
    modified.extend_from_slice(b"\n# original user value\n");
    std::fs::write(&config, &modified).unwrap();
    initialize(Some(&cli), &project, timeout).unwrap();
    assert_eq!(std::fs::read(config).unwrap(), modified);
    for protected in ["specs", ".specs", ".specify"] {
        assert_eq!(
            std::fs::read(scratch.path().join(protected).join("untouched")).unwrap(),
            b"test sentinel"
        );
    }
}

#[test]
#[ignore = "requires current and previous installed EvoHarness CLI releases"]
fn current_and_previous_cli_are_classified_and_skill_mode_stays_independent() {
    use evoharness_desktop::{
        domain::onboarding::Desktop, integrations::cli::installation_options,
        storage::documents::Mode,
    };
    let cli = PathBuf::from(std::env::var_os("EVOHARNESS_DESKTOP_TEST_CLI").unwrap());
    let legacy = PathBuf::from(std::env::var_os("EVOHARNESS_DESKTOP_TEST_LEGACY_CLI").unwrap());
    let timeout = Duration::from_secs(20);
    let status = inspect(Some(&legacy), timeout).status;
    assert!(!matches!(
        status,
        CapabilityStatus::Usable { .. } | CapabilityStatus::Absent
    ));

    let scratch = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(scratch.path().join("config")));
    let first = scratch.path().join("python");
    let second = scratch.path().join("javascript");
    for path in [&first, &second] {
        assert!(
            Command::new("git")
                .args(["init", "-q"])
                .arg(path)
                .status()
                .unwrap()
                .success()
        );
    }
    std::fs::write(first.join("CLAUDE.md"), "# Local test agent").unwrap();
    std::fs::write(
        first.join("pyproject.toml"),
        "[project]\nname = 'fixture'\nversion = '1.0'\n",
    )
    .unwrap();
    std::fs::write(
        second.join("package.json"),
        "{\"name\":\"fixture\",\"scripts\":{\"test\":\"node --test\"}}",
    )
    .unwrap();
    std::fs::write(second.join("opencode.json"), "{}").unwrap();
    let (mut settings, _) = desktop.settings().unwrap();
    settings.cli_path = Some(cli.clone());
    desktop.save_settings(settings, None).unwrap();
    desktop.register("Python", Mode::Cli, &first).unwrap();
    desktop
        .register("JavaScript", Mode::Skill, &second)
        .unwrap();
    assert!(
        first
            .join(".claude/skills/evoharness-orchestrator/SKILL.md")
            .is_file()
    );
    assert!(!second.join(".harness").exists());
    drop(desktop);

    assert!(
        Command::new(&cli)
            .current_dir(&second)
            .args(["init", "--repo"])
            .arg(&second)
            .output()
            .unwrap()
            .status
            .success()
    );
    assert!(
        second
            .join(".agents/skills/evoharness-orchestrator/SKILL.md")
            .is_file()
    );

    let fixtures = [
        (
            first.as_path(),
            ["--task", "Verify the Python fixture"],
            "python -m unittest acceptance",
            "acceptance.py",
            "import unittest\nclass Acceptance(unittest.TestCase):\n    def test_value(self): self.assertEqual(2 + 2, 4)\n",
        ),
        (
            second.as_path(),
            ["--tasks-file", "backlog.yaml"],
            "node --test acceptance.cjs",
            "acceptance.cjs",
            "require('node:test')('fixture', () => require('node:assert/strict').equal(2 + 2, 4));\n",
        ),
    ];
    for (repo, source, verify, check_file, check_source) in fixtures {
        std::fs::write(repo.join(check_file), check_source).unwrap();
        std::fs::write(
            repo.join("backlog.yaml"),
            "tasks:\n  - id: T001\n    objective: Verify the Node fixture\n",
        )
        .unwrap();
        for directory in ["specs", ".specs", ".specify"] {
            std::fs::create_dir(repo.join(directory)).unwrap();
            std::fs::write(
                repo.join(directory).join("local.md"),
                b"committed baseline\n",
            )
            .unwrap();
        }
        std::fs::write(
            repo.join("specs/tasks.md"),
            "- [ ] T901 Verify the selected task\n",
        )
        .unwrap();
        for args in [
            vec!["add", "."],
            vec![
                "-c",
                "user.name=EvoHarness fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "-qm",
                "Fixture",
            ],
        ] {
            assert!(
                Command::new("git")
                    .current_dir(repo)
                    .args(args)
                    .output()
                    .unwrap()
                    .status
                    .success()
            );
        }
        for directory in ["specs", ".specs", ".specify"] {
            std::fs::write(repo.join(directory).join("local.md"), b"local edit\r\n").unwrap();
        }

        for source in [source, ["--speckit", "specs/tasks.md"]] {
            let result = Command::new(&cli)
                .current_dir(repo)
                .arg("run")
                .args(source)
                .args([
                    "--verify",
                    verify,
                    "--verify-suite",
                    verify,
                    "--fast-check",
                    "git --version",
                    "--agent-cmd",
                    "git --version",
                    "--max-retries",
                    "1",
                    "--no-commit",
                    "--no-isolated",
                    "--no-tdd",
                ])
                .output()
                .unwrap();
            assert!(
                result.status.success(),
                "installed CLI rejected {}: {} {}",
                source[0],
                String::from_utf8_lossy(&result.stdout),
                String::from_utf8_lossy(&result.stderr)
            );
            let log: serde_json::Value =
                serde_json::from_slice(&std::fs::read(repo.join(".harness/run_log.json")).unwrap())
                    .unwrap();
            let results = log["results"].as_array().unwrap();
            assert_eq!(results.len(), 1);
            assert_eq!(results[0]["status"], "PASSED");
            for directory in ["specs", ".specs", ".specify"] {
                assert_eq!(
                    std::fs::read(repo.join(directory).join("local.md")).unwrap(),
                    b"local edit\r\n"
                );
            }
        }
        assert_eq!(
            std::fs::read(repo.join("specs/tasks.md")).unwrap(),
            b"- [x] T901 Verify the selected task\n",
        );
    }

    let options = installation_options();
    assert_eq!(options.platform, std::env::consts::OS);
    assert!(options.manual_command.ends_with("-m pip install ."));
    assert!(options.automatic_methods.is_empty());
}
