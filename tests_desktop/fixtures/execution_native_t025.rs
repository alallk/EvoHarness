use super::*;

#[test]
fn desktop_run_arguments_are_accepted_by_the_installed_cli() {
    let scenario = Scenario::new();
    let (project, repository) = scenario.register("first");
    let specs = repository.join("specs");
    fs::create_dir(&specs).unwrap();
    let tasks = specs.join("tasks.md");
    let pending = b"- [ ] T025 Verify the Desktop invocation\n";
    fs::write(&tasks, pending).unwrap();

    let prepared = scenario
        .desktop
        .prepare_with_installed_cli(&project, &ProfileValues::default(), &["--speckit"])
        .unwrap();
    assert!(prepared.block_reason.is_none());
    scenario
        .desktop
        .start_execution(&project, &prepared.preparation_id)
        .unwrap();
    let captured = invocation(&repository);
    fs::write(repository.join("finish"), b"").unwrap();
    let args: Vec<_> = captured.lines().skip(1).collect();
    assert_eq!(args.last(), Some(&"--speckit"));
    // Replay the captured argv in planning mode with an explicit scratch task file.
    let output = Command::new(std::env::var_os("EVOHARNESS_DESKTOP_TEST_CLI").unwrap())
        .current_dir(&repository)
        .args(&args)
        .args(["specs/tasks.md", "--batch-size", "1", "--plan-only"])
        .output()
        .unwrap();
    let stdout = String::from_utf8_lossy(&output.stdout);
    assert!(
        output.status.success(),
        "installed CLI rejected Desktop argv {args:?}: {stdout}\n{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(stdout.contains("[T025] Verify the Desktop invocation"), "{stdout}");
    assert_eq!(fs::read(tasks).unwrap(), pending);
    assert!(prepared.preview.starts_with("evoharness run --repo "));
}
