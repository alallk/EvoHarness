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
    let options = installation_options();
    assert_eq!(options.platform, std::env::consts::OS);
    assert!(options.manual_command.ends_with("-m pip install ."));
    assert!(options.automatic_methods.is_empty());
}
