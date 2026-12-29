import json
import subprocess

from test_service import login, post

from apps.web.server import grant


def test_recovery_keeps_local_checklist_and_candidate(app, tmp_path):
    root = tmp_path / "ana"

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    git("init", "-b", "main")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "web@example.org")
    key = "b" * 32
    md = root / "tasks.md"
    ids = ["T-001", "T-002", "T-010"]
    md.write_text("".join(f"- [ ] {k} Work\n" for k in ids + ["T-011"]))
    (root / ".gitignore").write_text(".harness/\n")
    git("add", ".")
    for name in ids:
        git("commit", "--allow-empty", "-m", f"feat(harness): [{name}] Work")
    base = git("rev-parse", "HEAD")
    work = root / ".harness" / "worktrees" / key
    git("worktree", "add", "-b", "evoharness/" + key, str(work))
    (work / "local.txt").write_text("untouched")
    changed = md.read_text().replace("[ ]", "[x]", 3)
    md.write_text(changed)
    journal = root / ".harness/state" / (key + ".json")
    journal.parent.mkdir()
    obj = {
        "schema_version": 1,
        "transition": "interrupted",
        "phase": "test_first",
        "base": base,
        "original_branch": "main",
        "task": {"id": "T-011"},
        "input_publication": {"path": str(md)},
        "attempts": [
            {
                "stage_failed": "agent_timeout",
                "criteria_results": [{"status": "PASSED", "criterion_id": "A1"}],
            }
        ],
    }
    journal.write_text(json.dumps(obj))
    grant(
        app,
        "ana",
        "ana",
        root,
        {"fix": ["resume", key], "batch": ["speckit", "tasks.md"]},
    )
    c = login(app)

    def inspect():
        return post(c, "recovery", project="ana").json

    info = inspect()
    assert info["checked"] == ids and set(info["integrated"]) == set(ids)
    assert info["preserved"] == ["local.txt"] and info["criterion"] == "A1"
    assert info["reason"] == "interrupted" and info["review_checklist"]
    obj["transition"] = "partial"
    journal.write_text(json.dumps(obj))
    assert (
        inspect()["reason"] == "verify_with_cli" and not inspect()["review_checklist"]
    )
    git("commit", "-am", "manual checklist")
    assert inspect()["reason"] == "base_changed"
    assert (work / "local.txt").read_text() == "untouched" and md.read_text() == changed
