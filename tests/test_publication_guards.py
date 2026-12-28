"""Decisões de publicação em repositórios reais com falhas de fronteira simuladas."""
import json
from pathlib import Path
import subprocess

import pytest

from core import isolated
from core.loop import OrchestratorLoop, _Validation
from core.models import AcceptanceCriterion, RunConfig, SourceReference, Task, TaskResult


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.org")
    git(tmp_path, "config", "user.name", "Test")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "item").write_text("base")
    (tmp_path / "tasks.md").write_text("- [ ] T01 Result\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def test_unsafe_checkout_paths(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="checkout"):
        isolated._checkout_hashes(tmp_path, ["../escape"])
    assert isolated._checkout_hashes(tmp_path, ["missing"]) == {"missing": None}
    link = tmp_path / "link"
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == link)
    monkeypatch.setattr(Path, "readlink", lambda path: Path("file"))
    assert isolated._checkout_hashes(tmp_path, ["link"]) == {"link": "link:file"}


def test_invalid_git_identity(repo, monkeypatch):
    with pytest.raises(RuntimeError):
        isolated.git(repo, "rev-parse", "--verify", "unknown-ref")
    inner = repo / "nested"
    inner.mkdir()
    with pytest.raises(ValueError, match="raiz"):
        isolated.original_state(inner)
    loop = isolated.IsolatedLoop(repo, RunConfig(isolated=True))
    task = Task("T01", "Result", "Result")
    git(repo, "commit", "--allow-empty", "-qm", "external")
    assert loop.execute_task(task).status == "BLOCKED"
    fresh = isolated.IsolatedLoop(repo, RunConfig(isolated=True))
    resolve = Path.resolve
    journal = repo / ".harness/state"
    monkeypatch.setattr(Path, "resolve", lambda p: repo if p == journal else resolve(p))
    with pytest.raises(ValueError, match="Diretório"):
        fresh.execute_task(task)
    assert not journal.exists()


@pytest.mark.parametrize("case,diagnostic", [
    ("artifact", "temporários"), ("protected", "reservado"), ("commit", "commit base"),
    ("branch", "ORIGINAL_CHECKOUT_CHANGED"), ("error", "ORIGINAL_CHECKOUT_CHANGED"),
    ("review", "durante a revisão"), ("external_source", "fonte da tarefa"),
    ("bad_commit", "commit divergiu"), ("checklist", "marcação"), ("weak", "insensitive"),
    ("during_validation", "ORIGINAL_CHECKOUT_CHANGED"),
    ("interrupt", "INTERRUPTED"), ("interrupt_merge", "INTERRUPTED"),
])
def test_failures_do_not_publish(repo, monkeypatch, case, diagnostic):
    task = Task("T01", "Result", "Result")
    published = []
    options = {}
    original = git(repo, "rev-parse", "HEAD")
    if case == "external_source":
        source = repo / ".harness/source"
        source.parent.mkdir()
        source.write_text("old")
        task.origin = SourceReference(str(source))
    if case == "review":
        task.allowed_paths = ["item"]
        task.criteria = [AcceptanceCriterion("C", "Review", human_review=True)]
        def review(_):
            item = next((repo / ".harness/worktrees").glob("*/item"))
            item.write_text("not reviewed")
            return True
        options["review"] = review
    if case == "checklist":
        task.protected_files = [str(repo / "tasks.md")]
        options["prepare_source"] = lambda current: {"path": current.protected_files[0]}
        monkeypatch.setattr(isolated.SpecKitProgress, "prepare_commit", lambda *args: None)

    def implement(worker, current, **kwargs):
        if case == "interrupt":
            raise KeyboardInterrupt
        root = worker.repo_path
        (root / "item").write_text("changed")
        if case == "artifact":
            (root / "scratch.tmp").touch()
        if case == "protected":
            (root / "specs").mkdir()
            (root / "specs/plan.md").touch()
        if case == "commit":
            git(root, "commit", "--allow-empty", "-qm", "unexpected")
        if case == "branch":
            monkeypatch.setattr(isolated, "original_state", lambda *a, **kw: ("other", original))
        if case == "error":
            def unavailable(*a, **kw):
                raise RuntimeError("git offline")
            monkeypatch.setattr(isolated, "original_state", unavailable)
        if case == "external_source":
            source.write_text("external")
        return TaskResult(current.id, current.title, "PASSED", contract=current)

    def validate(worker, current):
        if case == "during_validation":
            raise isolated.OriginalCheckoutChanged(["changed"])
        if case == "weak":
            return _Validation(failed_stage="weak_acceptance", error="insensitive")
        return _Validation()

    native = isolated.git
    def boundary(root, cmd, *args):
        if cmd == "merge" and case == "interrupt_merge":
            raise KeyboardInterrupt
        if cmd == "rev-parse" and args == ("HEAD^{tree}",) and case == "bad_commit":
            return "d" * 40
        return native(root, cmd, *args)

    monkeypatch.setattr(isolated, "git", boundary)
    monkeypatch.setattr(OrchestratorLoop, "execute_task", implement)
    monkeypatch.setattr(OrchestratorLoop, "_run_validation_stages", validate)
    result = isolated.IsolatedLoop(repo, RunConfig(isolated=True, decompose=False),
                                   on_task_passed=published.append, **options).execute_task(task)
    if diagnostic == "INTERRUPTED":
        assert result.status == "INTERRUPTED"
    else:
        assert result.status == "BLOCKED" and diagnostic in result.diagnosis
    assert not published and git(repo, "rev-parse", "HEAD") == original
    assert (repo / "item").read_text() == "base"
    assert "[ ]" in (repo / "tasks.md").read_text()


def test_final_timeout_then_failed_validation_keeps_candidate(repo, monkeypatch):
    calls = []
    def implement(worker, task):
        calls.append(task.id)
        (worker.repo_path / "item").write_text("candidate")
        return TaskResult(task.id, task.title, "PASSED", contract=task)

    outcomes = iter([_Validation(failed_stage="validation_timeout", timed_out=True, error="timeout"),
                     _Validation(failed_stage="acceptance", error="failed")])
    monkeypatch.setattr(OrchestratorLoop, "execute_task", implement)
    monkeypatch.setattr(OrchestratorLoop, "_run_validation_stages", lambda *a: next(outcomes))
    monkeypatch.setattr(OrchestratorLoop, "_discover_acceptance", lambda *a, **kw: "check")
    result = isolated.IsolatedLoop(repo, RunConfig(isolated=True, decompose=False)).execute_task(
        Task("T01", "Result", "Result", auto_acceptance=True))
    assert result.status == "PARTIAL" and result.diagnosis == "VALIDATION_TIMEOUT"
    journal, = (repo / ".harness/state").glob("*.json")
    before = json.loads(journal.read_text(encoding="utf8"))
    assert before["validation_pending"]
    assert isolated.resume_execution(repo, journal.stem) == 1
    after = json.loads(journal.read_text(encoding="utf8"))
    assert not after["validation_pending"] and after["checkpoint"] == before["checkpoint"]
    assert after["result"]["diagnosis"] == "VALIDATION_FAILED"
    assert (Path(after["worktree"]) / "item").read_text() == "candidate"
    assert calls == ["T01"] and (repo / "item").read_text() == "base"



def test_reuse_without_plan_still_validates_before_publication(repo, monkeypatch):
    from core.candidates import Candidate
    task = Task("T01", "Result", "Result", acceptance_cmd="verify")
    calls = []

    def recover(worker, current, *args):
        (worker.repo_path / "item").write_text("candidate")
        return Candidate("a" * 32, worker.verifier.snapshot_tree(), current, None, {}, {})

    def validate(worker, current):
        calls.append((worker.repo_path / "item").read_text())
        return _Validation(failed_stage="acceptance", error="unverified")

    monkeypatch.setattr(isolated, "restore_candidate", recover)
    monkeypatch.setattr(OrchestratorLoop, "_run_validation_stages", validate)
    monkeypatch.setattr(OrchestratorLoop, "execute_task",
                        lambda worker, current: TaskResult(current.id, current.title, "PASSED", contract=current))
    result = isolated.IsolatedLoop(repo, RunConfig(isolated=True, decompose=False)).execute_task(task)
    assert result.status == "BLOCKED" and result.diagnosis == "unverified"
    assert calls == ["candidate"] and (repo / "item").read_text() == "base"


def test_validator_changing_reviewed_tree_is_refused(tmp_path, monkeypatch):
    from core.models import CriterionEvidence
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True))
    task = Task("T01", "Result", "Result")
    original = CriterionEvidence("C01", "FAILED", "verify", 1, "expected")
    calls = []
    snapshots = iter(["reviewed", "modified"])
    monkeypatch.setattr(loop.verifier, "snapshot_tree", lambda: next(snapshots))
    monkeypatch.setattr(loop.verifier, "restore_tree", calls.append)
    monkeypatch.setattr(loop, "_run_validation_stages", lambda *a, **kw: _Validation())
    attempts = []
    result, evidence = loop._validate_review(task, attempts, 0, "candidate", [], original, [original])
    assert not result.passed and result.failed_stage == "agent_scope"
    assert calls == ["reviewed"] and attempts == [evidence] and not evidence.passed
