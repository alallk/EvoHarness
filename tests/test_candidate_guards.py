"""A seleção de candidatas não herda comandos nem publica trabalho de uma rodada antiga."""
from hashlib import sha256
from pathlib import Path
import json
from types import SimpleNamespace

import pytest

from core import candidates, isolated
from core.models import AcceptanceCriterion, RunConfig, Task


KEY = "a" * 32
TREE = "b" * 40
RED = "c" * 40


@pytest.mark.parametrize("case", [
    "unknown_phase", "scope", "wrong_object", "reserved", "outside", "plan_disabled",
    "tampered_plan", "implicit_plan", "failed_test", "bad_red", "modified_tests", "explicit_plan",
    "red_object", "empty", "missing", "oversized", "stale", "dirty", "untracked",
])
def test_selection_requires_matching_evidence(tmp_path, monkeypatch, case):
    old = tmp_path / KEY
    old.mkdir()
    (old / ".git").touch()

    def git(self, command, *args):
        if command == "symbolic-ref":
            return f"evoharness/{KEY}"
        if command == "rev-parse":
            return "other" if case == "stale" else "base"
        if command == "ls-files":
            return "untracked" if case == "untracked" else ""
        if command == "diff":
            return "dirty" if case == "dirty" and "--cached" not in args else ""
        raise AssertionError(command)

    monkeypatch.setattr(candidates.Verifier, "git_output", git)
    task = Task("T01", "Goal", "Goal", allowed_paths=["src/*"],
                criteria=[AcceptanceCriterion("C01", "deliver")])
    paths = {"reserved": {"src/.git/meta"}, "outside": {"other"}, "empty": set()}.get(case, {"src/a"})
    cfg = RunConfig(decompose=case != "plan_disabled")
    last = dict(tree=TREE, phase="implementation", stage_failed="acceptance", passed=False)
    data = dict(base="base", checkpoint=TREE, reused_tests={"T01-C01": RED}, attempts=[last])
    if case == "unknown_phase":
        last["phase"] = "planning"
    if case == "scope":
        last["stage_failed"] = "agent_scope"
    if case == "failed_test":
        last["phase"] = "test_first"
    if case == "plan_disabled":
        data["decomposition"] = {"units": [[1], [2]]}
    if case in {"tampered_plan", "explicit_plan"}:
        data["decomposition"] = {"atomic": True}
        data["plan_sha256"] = sha256(json.dumps(data["decomposition"]).encode()).hexdigest()
        if case == "tampered_plan":
            data["decomposition"]["atomic"] = False
    if case == "bad_red":
        data["reused_tests"]["T01-C01"] = "not-a-tree"
    if case == "missing":
        data["reused_tests"].clear()

    def inspect(command, *args):
        if command == "cat-file":
            if case == "wrong_object" or (case == "red_object" and args[-1] == RED):
                return "blob"
            return "tree"
        assert command == "diff" and args[-1] == "tests/"
        return "tests/original" if case == "modified_tests" else ""

    verifier = SimpleNamespace(git_output=inspect, changed_paths=lambda *_: paths,
                               changed_lines=lambda *_: cfg.max_changed_lines + 1 if case == "oversized" else 1)
    worker = SimpleNamespace(config=cfg, verifier=verifier)
    result = candidates._candidate(worker, task, KEY, data, tmp_path)
    if case in {"implicit_plan", "explicit_plan"}:
        assert result.plan == {"atomic": True} and result.commands == {}
        assert result.tree == TREE and result.tests == data["reused_tests"]
    else:
        assert result is None


@pytest.mark.parametrize("case", ["no_test", "edited", "no_assertion", "no_failure", "valid"])
def test_reused_test_requires_independent_failure(tmp_path, monkeypatch, case):
    def paths(before, after):
        if before == "base":
            return {"product"} if case == "no_test" else {"tests/check"}
        return {"tests/check"} if case == "edited" else {"product"}

    monkeypatch.setattr(candidates, "new_test_has_assertion", lambda *_: case != "no_assertion")
    checks = []
    def confirm(task, *, changed_paths, candidate_tree):
        checks.append((task.objective, task.acceptance_cmd, changed_paths, candidate_tree))
        return (case == "valid",)

    task = Task("T01", "Goal", "Goal", criteria=[AcceptanceCriterion("C01", "deliver")])
    worker = SimpleNamespace(repo_path=tmp_path, verifier=SimpleNamespace(changed_paths=paths),
                             _discover_acceptance=lambda *a, **kw: "local", _confirm_red=confirm)
    candidate = candidates.Candidate(KEY, TREE, task, None, {"T01-C01": RED}, {})
    assert candidates._check_tests(worker, candidate, "base") == (case == "valid")
    assert candidate.commands == ({"T01-C01": "local"} if case == "valid" else {})
    assert checks == ([("deliver", "local", {"tests/check"}, RED)] if case in {"valid", "no_failure"} else [])


@pytest.mark.parametrize("case", ["mismatch", "inconclusive", "error", "external_change"])
def test_failed_reuse_restores_permissions_and_tree(tmp_path, monkeypatch, case):
    calls = []
    old = [(KEY, {"transition": stage}) for stage in ("planning", "blocked", "partial", "completed", "partial")]
    monkeypatch.setattr(candidates, "previous_runs", lambda *_: old)

    def select(worker, task, key, data, folder):
        calls.append(data["transition"])
        if data["transition"] == "blocked":
            raise ValueError("invalid record")
        return SimpleNamespace(tree=TREE)

    def check(worker, *_):
        worker.verifier.allowed_commands.add("extra")
        if case == "external_change":
            raise candidates.OriginalCheckoutChanged(["local"])
        if case == "error":
            raise ValueError("invalid test")
        return False

    monkeypatch.setattr(candidates, "_candidate", select)
    monkeypatch.setattr(candidates, "_check_tests", check)
    verifier = SimpleNamespace(allowed_commands={"original"}, restore_tree=calls.append,
                               snapshot_tree=lambda: RED if case == "mismatch" else TREE)
    args = (SimpleNamespace(verifier=verifier, repo_path=tmp_path), None, tmp_path, {"base": "base"})
    if case == "external_change":
        with pytest.raises(candidates.OriginalCheckoutChanged):
            candidates.restore_candidate(*args)
    else:
        assert candidates.restore_candidate(*args) is None
    assert calls == ["blocked", "partial", TREE, "base"]
    assert verifier.allowed_commands == {"original"}


def test_history_ignores_invalid_logs_and_stops_at_completion(tmp_path, monkeypatch):
    current = dict(schema_version=1, task_sha256="t", original_branch="main", base="base",
                   source_sha256="source", input_publication=None)
    journal = tmp_path / "current.json"
    (tmp_path / "corrupt.json").write_text("{")
    (tmp_path / "list.json").write_text("[]")
    (tmp_path / "valid.json").write_text(json.dumps(current))
    assert list(candidates.previous_runs(journal, current)) == [("valid", current)]
    late = dict(task_id="T", phase="test_first", agent_exit_code=124, stage_failed="acceptance",
                error_output="O novo teste está inconclusivo. Nenhuma asserção reconhecida no diff.")
    runs = [("other", {"decomposition": {}}), ("invalid", {"attempts": "bad"}),
            ("ignored", {"attempts": [None, {}]}), ("valid", {"attempts": [late, late]})]
    monkeypatch.setattr(isolated, "previous_runs", lambda *_: runs)
    feedback = isolated._previous_attempt_feedback(journal, current)
    assert "timed out" in feedback["T", "test_first"]
    runs.insert(0, ("closed", {"transition": "completed"}))
    assert isolated._previous_attempt_feedback(journal, current) == {}



def test_memory_caps_checks_and_handles_large_or_unreadable_context(tmp_path, monkeypatch):
    from core.models import AttemptRecord, CriterionEvidence
    from core.retry_memory import RetryMemory, _revision

    path = tmp_path / "large"
    path.write_bytes(b"x" * 1048577)
    assert _revision(tmp_path, "large") == (path.stat().st_size, path.stat().st_mtime_ns)
    memory = RetryMemory(tmp_path, Task("T", "Test", "Test", context_files=["large"]), "implementation", RunConfig())
    memory.prepare("start")
    record = AttemptRecord(1, False, "acceptance", criteria_results=[
        CriterionEvidence(key, "FAILED", "verify", 1, "error") for key in "ABCD"
    ])
    memory.record(record)
    assert [c["criterion"] for c in record.retry_memory["observation"]["checks"]] == list("ABC")
    resolve = Path.resolve
    def unavailable(self, *args, **kwargs):
        if self == path:
            raise PermissionError
        return resolve(self, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", unavailable)
    assert memory.prepare("next") == "next"
    assert memory.trace["omitted"]["1"] == "context_changed"


@pytest.mark.parametrize("timeout", [False, True])
def test_controls_require_a_passing_copy_before_testing_mutations(tmp_path, timeout):
    from contextlib import nullcontext
    from adapters.task_acceptance import register_adapter
    from adapters.verifier import CheckResult
    from core.acceptance_adapter import AcceptanceAdapter
    from core.candidate_controls import check_sensitivity
    from core.loop import _Validation
    from core.models import CriterionEvidence

    calls = []
    (tmp_path / "sample").write_bytes(b"AB")
    def run(command, tree, *, control=None):
        calls.append(control)
        code = 124 if timeout else int(control is not None)
        return CheckResult(code == 0, code, "probe", 1)

    adapter = AcceptanceAdapter("pair", lambda req: None,
                                mutations=lambda *args: [("A", b"B"), ("B", b"A")])
    task = Task("T", "Test", "Test", criteria=[AcceptanceCriterion("C", "Both", "verify")])
    outcome = _Validation(criteria=[CriterionEvidence("C", "PASSED")])
    with register_adapter(adapter):
        check_sensitivity(tmp_path, SimpleNamespace(run_command_in_tree=run), nullcontext,
                          task, TREE, ["sample", "absent"], outcome)
    if timeout:
        assert calls == [None] and outcome.timed_out and outcome.failed_stage == "control_error"
        assert outcome.criteria[0].status == "INCONCLUSIVE"
    else:
        assert calls == [None, ("sample", b"B"), ("sample", b"A")]
        assert outcome.passed


@pytest.mark.parametrize("mode", ["cancel", "confirm", "invalid", "failed"])
def test_manual_candidate_requires_review(tmp_path, monkeypatch, mode):
    restored, questions, checked = [], [], []
    verifier = SimpleNamespace(
        allowed_commands=set(), restore_tree=restored.append, snapshot_tree=lambda: TREE,
        git_output=lambda *args: "M  src/value.txt", changed_paths=lambda *_: ["src/value.txt"])
    worker = SimpleNamespace(verifier=verifier, repo_path=tmp_path)
    monkeypatch.setattr(candidates, "previous_runs", lambda *_: [
        ("f" * 32, {"transition": "partial"}), (KEY, {"transition": "partial"})])

    def select(worker, task, key, *args):
        assert key == KEY
        return None if mode == "invalid" else SimpleNamespace(tree=TREE)

    def review(question):
        questions.append(question)
        return mode != "cancel"

    def check(*args):
        checked.append(True)
        return mode != "failed"

    monkeypatch.setattr(candidates, "_candidate", select)
    monkeypatch.setattr(candidates, "_check_tests", check)

    def restore():
        return candidates.restore_candidate(worker, Task("T01", "One", "One"), tmp_path,
                                            {"base": "base"}, selected=KEY, review=review)
    if mode == "confirm":
        assert restore().tree == TREE
        assert restored == [TREE]
    else:
        with pytest.raises(ValueError):
            restore()
        assert restored == ([TREE, "base"] if mode == "failed" else [])
    assert bool(checked) == (mode in ("confirm", "failed"))
    if mode != "invalid":
        assert "src/value.txt" in questions[0] and TREE in questions[0]


@pytest.mark.parametrize("position", [1, 2, 3, 4])
def test_manual_attempt_requires_eligible_record(tmp_path, monkeypatch, position):
    old = tmp_path / KEY
    old.mkdir()
    (old / ".git").touch()
    latest = "d" * 40
    restored = []

    def git(self, command, *args):
        if command == "symbolic-ref":
            return f"evoharness/{KEY}"
        if command == "rev-parse":
            return "base"
        if "--cached" in args:
            assert latest in args
        return ""

    monkeypatch.setattr(candidates.Verifier, "git_output", git)
    data = dict(transition="partial", base="base", checkpoint=latest, attempts=[
        dict(phase="planning", tree=TREE, passed=True),
        dict(phase="implementation", tree=TREE, passed=False, stage_failed="acceptance"),
        dict(phase="implementation", tree=latest, passed=False, stage_failed="agent_scope")])
    monkeypatch.setattr(candidates, "previous_runs", lambda *_: [(KEY, data)])
    verifier = SimpleNamespace(
        allowed_commands=set(), restore_tree=restored.append, snapshot_tree=lambda: TREE,
        git_output=lambda cmd, *args: "tree" if cmd == "cat-file" else "",
        changed_paths=lambda *_: {"src/a"}, changed_lines=lambda *_: 1)
    worker = SimpleNamespace(verifier=verifier, repo_path=tmp_path / "current", config=RunConfig())
    task = Task("A", "one", "one", acceptance_cmd="check")
    def select():
        return candidates.restore_candidate(worker, task, tmp_path, {"base": "base"},
                                            selected=f"{KEY}:{position}", review=lambda q: TREE in q)
    if position == 2:
        assert select().tree == TREE and restored == [TREE]
    else:
        with pytest.raises(ValueError):
            select()
        assert not restored
    assert data["checkpoint"] == latest and len(data["attempts"]) == 3
