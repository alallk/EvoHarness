import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from core.harness_files import project_run_lock
from harness import main


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


@pytest.fixture
def project(tmp_path):
    repo = tmp_path / "project with spaces"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.org")
    assert main(["init", "--repo", str(repo), "--agent", "opencode"]) == 0
    (repo / "tasks.md").write_text("- [x] T001 Done")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    (repo / "pending").write_text("local")
    root = repo / ".harness"
    (root / "config.yaml").write_text("broken: [")
    (root / "runs").mkdir()
    (root / "runs/old.json").write_text("{}")
    return repo


@pytest.mark.parametrize("mode", ["dirty", "missing", "orphan"])
def test_reset_previews_then_discards_only_local_execution(project, capsys, mode):
    repo = project
    head = git(repo, "rev-parse", "HEAD")
    key = "a" * 32
    branch = "evoharness/" + key
    tree = repo / ".harness/worktrees" / key
    git(repo, "worktree", "add", "-qb", branch, str(tree))
    state = repo / ".harness/state"
    state.mkdir()
    (state / (key + ".json")).write_text(json.dumps({"task_branch": branch, "worktree": str(tree)}))
    if mode == "dirty":
        (tree / "draft").touch()
    elif mode == "missing":
        shutil.rmtree(tree)
    else:
        git(repo, "worktree", "remove", str(tree))
    external = repo.parent / "external"
    git(repo, "worktree", "add", "-qb", "other", str(external))
    args = ["reset", "--repo", str(repo), "--agent", "codex"]

    assert main(args) == 0
    assert branch in capsys.readouterr().out
    assert (repo / ".harness/runs/old.json").exists()
    assert (repo / ".harness/config.yaml").read_text() == "broken: ["
    assert main([*args, "--apply"]) == 0

    assert branch not in git(repo, "branch", "--list")
    assert key not in git(repo, "worktree", "list")
    assert (external / "tasks.md").exists()
    assert git(repo, "rev-parse", "HEAD") == head
    assert (repo / "pending").read_text() == "local"
    assert (repo / "tasks.md").read_text() == "- [x] T001 Done"
    assert {p.name for p in (repo / ".harness").iterdir()} == {"config.yaml", "version.json", "run.lock"}
    assert yaml.safe_load((repo / ".harness/config.yaml").read_text(encoding="utf-8"))["agent_cmd"].startswith("codex ")
    assert main([*args, "--apply"]) == 0


@pytest.mark.parametrize("mode", ["active", "locked", "unrelated", "nested", "tracked"])
def test_unsafe_reset_preserves_history(project, mode):
    repo = project
    args = ["reset", "--repo", str(repo), "--apply"]
    if mode == "active":
        with project_run_lock(repo):
            assert main(args) == 1
    else:
        if mode in ("locked", "unrelated"):
            key = "b" * 32
            tree = repo / ".harness/worktrees" / key
            branch = "evoharness/" + key if mode == "locked" else "mine"
            git(repo, "worktree", "add", "-qb", branch, str(tree))
            if mode == "locked":
                git(repo, "worktree", "lock", str(tree))
        elif mode == "nested":
            git(repo, "init", "-q", ".harness/another")
        else:
            git(repo, "add", "-f", ".harness/config.yaml")
        assert main(args) == 1
    assert (repo / ".harness/runs/old.json").exists()


def test_reset_preserves_local_skill_and_works_without_git(tmp_path):
    args = ["reset", "--repo", str(tmp_path), "--agent", "opencode"]
    assert main(args) == 0
    assert not list(tmp_path.iterdir())
    assert main([*args, "--apply"]) == 0
    skill = tmp_path / ".agents/skills/evoharness-orchestrator/SKILL.md"
    skill.write_text("custom")
    assert main([*args, "--apply"]) == 0
    assert skill.read_text() == "custom"
    assert main(["reset", "--repo", str(tmp_path / "missing"), "--apply"]) == 1


def test_reset_refuses_nested_project_with_tracked_data(project):
    nested = project / "nested"
    data = nested / ".harness/config.yaml"
    data.parent.mkdir(parents=True)
    data.write_text("tracked")
    git(project, "add", "-f", "nested/.harness/config.yaml")
    assert main(["reset", "--repo", str(nested), "--apply"]) == 1
    assert data.read_text() == "tracked"


def test_reset_does_not_follow_external_directory(tmp_path):
    import os

    repo = tmp_path / "project"
    repo.mkdir()
    target = tmp_path / "outside"
    target.mkdir()
    (target / "personal").touch()
    link = repo / ".harness"
    if os.name == "nt":
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "New-Item -ItemType Junction -Path $env:EVO_LINK -Target $env:EVO_OUTSIDE"],
                       env={**os.environ, "EVO_LINK": str(link), "EVO_OUTSIDE": str(target)}, check=True)
    else:
        link.symlink_to(target, target_is_directory=True)
    assert main(["reset", "--repo", str(repo), "--apply"]) == 1
    assert [p.name for p in target.iterdir()] == ["personal"]


def test_abbreviated_apply_cannot_discard_data(project):
    with pytest.raises(SystemExit) as error:
        main(["reset", "--repo", str(project), "--app"])
    assert error.value.code == 2
    assert (project / ".harness/runs/old.json").exists()
