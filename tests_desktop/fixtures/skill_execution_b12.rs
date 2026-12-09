use evoharness_desktop::{
    domain::{
        execution_control::{ExecutionControl, StartError},
        onboarding::{Desktop, project_target},
    },
    integrations::skill::SkillActivity,
    storage::{
        atomic::Revision,
        documents::{Document, Mode},
        execution_documents::ExecutionLock,
    },
};
use serde_json::json;
use std::{fs, path::Path, process::Command};
use time::{Duration, OffsetDateTime, format_description::well_known::Rfc3339};

fn init_repo(path: &Path) {
    let output = Command::new("git").args(["init", "--quiet"]).arg(path).output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
}

#[test]
fn b12_verified_skill_run_is_followed_and_blocks_another_projects_cli_reservation() {
    let scratch = tempfile::tempdir().unwrap();
    let desktop = Desktop::new(Some(scratch.path().to_owned()));
    let root = scratch.path().join("EvoHarness").join("Desktop");
    let skill_repo = scratch.path().join("skill");
    let cli_repo = scratch.path().join("cli");
    init_repo(&skill_repo);
    init_repo(&cli_repo);

    let (skill, _) = desktop.register("Skill", Mode::Skill, &skill_repo).unwrap();
    let (mut cli, _) = desktop.register("CLI", Mode::Skill, &cli_repo).unwrap();
    let now = OffsetDateTime::now_utc();
    // Seed the CLI profile without invoking an installed EvoHarness during onboarding.
    {
        let target = project_target(&cli.id).unwrap();
        let tx = desktop.transaction().unwrap();
        let revision = tx.read(target.path()).unwrap().as_deref().map(Revision::of);
        cli.mode = Mode::Cli;
        tx.commit(target.path(), &target.backup_group(), revision, &Document::new(cli.clone()), now)
            .unwrap();
    }

    let harness = skill.path.join(".harness");
    fs::create_dir(&harness).unwrap();
    let evidence_path = harness.join("desktop-skill-state.json");
    let mut evidence = json!({
        "contract_version": 1,
        "source": "evoharness-skill",
        "repository": &cli.identity,
        "run_id": "skill-round",
        "state": "running",
        "observed_at": now.format(&Rfc3339).unwrap(),
        "valid_until": (now + Duration::minutes(4)).format(&Rfc3339).unwrap()
    });
    fs::write(&evidence_path, evidence.to_string()).unwrap();
    assert_eq!(
        desktop.inspect_skill(&skill.id).unwrap().activity,
        SkillActivity::Unavailable,
        "B12: evidence for the other repository cannot identify the Skill run"
    );

    evidence["repository"] = json!(&skill.identity);
    fs::write(&evidence_path, evidence.to_string()).unwrap();
    assert_eq!(
        desktop.inspect_skill(&skill.id).unwrap().activity,
        SkillActivity::Active { run_id: "skill-round".into() },
        "B12: the Skill project exposes the verified round for monitoring"
    );

    let reservation = ExecutionLock::new(
        std::process::id(),
        cli.id.clone(),
        "cli-round".into(),
        now.format(&Rfc3339).unwrap(),
    );
    let outcome = ExecutionControl::new(&root).reserve(&reservation, |_| {
        panic!("the active Skill run has no CLI process to probe")
    });
    assert!(
        matches!(&outcome, Err(StartError::Active(active))
            if active.project_id == skill.id && active.run_id == "skill-round"),
        "B12: the CLI reservation must be blocked by the verified Skill project and round, got {outcome:?}"
    );
    assert!(!root.join("projects").join(&cli.id).join("execution-state.yaml").exists());
}

