"""Regressões da revisão da T010 em um repositório independente."""
import json
import subprocess
import sys

import pytest

from adapters.runner import AgentResult
from core.loop import OrchestratorLoop
from core.models import RunConfig, Task


def exercise(root, values, guided=True, repeating=False):
    def git(*args):
        subprocess.run(["git", *args], cwd=root, check=True)

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    (root / ".gitignore").write_text(".harness/\n")
    (root / "runner.py").write_text(
        'import sys\nfrom pathlib import Path\nv=Path("value").read_text()\n'
        'if sys.argv[1]=="accept": raise SystemExit(int(v=="bad"))\n'
        'print("ok "*500)\n'
        'print("a.ts("+str(len(v))+",1): error TS2308: duplicate "+v[0]+" api_key=FAKE_SECRET")\n'
        'raise SystemExit(int(v!="done"))\n')
    git("add", ".")
    git("commit", "-qm", "base")
    cmd = f'"{sys.executable}" runner.py '
    cfg = RunConfig(isolated=True, max_retries=len(values), auto_commit=False,
                    verify_suite=cmd+"suite", allowed_commands=[cmd+"accept", cmd+"suite"])
    loop = OrchestratorLoop(root, cfg)
    attempts, calls = [], []
    path = root / "value"

    def run(prompt):
        loop.runner.tool_activity = {"repeating": repeating and not calls}
        value = values[len(calls)]
        calls.append((path.read_text() if path.exists() else None, prompt))
        path.write_text(value)
        files = ["wrong"] if value == "wrong" else ["value"]
        return AgentResult(True, 0, json.dumps(dict(status_proposto="alteracao_aplicada",
                           arquivos_alterados=files, hipotese_ou_duvida=None)), 0.01)

    loop.runner.run = run
    ok = loop._attempt_round(Task("T01", "Goal", "Goal", acceptance_cmd=cmd+"accept"),
                             attempts, 0, "", guided_step=guided)
    return attempts, calls, path.read_text() if path.exists() else None, ok


@pytest.mark.parametrize("guided", [True, False])
def test_restore_verified_progress(tmp_path, guided):
    attempts, calls, final, ok = exercise(tmp_path, ["good", "bad"], guided)
    assert not ok and final == "good"
    assert [a.stage_failed for a in attempts] == ["verify_suite", "acceptance"]
    assert attempts[1].tree != attempts[0].tree == attempts[1].restored_tree
    assert calls[1][0] == "good"


def test_retry_after_regression(tmp_path):
    attempts, calls, final, ok = exercise(tmp_path, ["good", "bad", "done"])
    assert ok and final == "done" and calls[2][0] == "good"
    assert "TS2308" in calls[2][1]
    assert [a.passed for a in attempts] == [False, False, True]


def test_suite_cycle_across_trees(tmp_path):
    attempts, calls, _, ok = exercise(tmp_path, ["a", "aa", "b", "aaa", "done"])
    assert ok and [a.failure_occurrence for a in attempts] == [1, 2, 1, 3, 0]
    assert "3 time(s)" in calls[-1][1]


def test_suite_memory(tmp_path):
    attempts, _, _, _ = exercise(tmp_path, ["good"])
    note = attempts[0].retry_memory["observation"]
    assert "TS2308: duplicate g" in str(note) and "FAKE_SECRET" not in str(note)


def test_scope_feedback_after_rollback(tmp_path):
    attempts, calls, _, ok = exercise(tmp_path, ["good", "wrong", "done"])
    assert ok and attempts[1].stage_failed == "agent_scope"
    assert calls[2][0] == "good"
    assert "wrong" in calls[2][1] and "value" in calls[2][1]


def test_independent_obligations():
    from core.loop import _lost_progress
    from core.models import AttemptRecord, CriterionEvidence

    def record(left, right, cmd="check"):
        return AttemptRecord(1, False, "acceptance", criteria_results=[
            CriterionEvidence("left", left, cmd), CriterionEvidence("right", right, "other")])

    first = record("PASSED", "FAILED")
    required = {"left", "right"}
    assert _lost_progress(first, record("FAILED", "FAILED"), required)
    assert not _lost_progress(first, record("FAILED", "PASSED"), required)
    assert not _lost_progress(first, record("FAILED", "FAILED", "different"), required)
    assert not _lost_progress(first, record("FAILED", "FAILED"), {"right"})


def test_fast_check_memory(tmp_path):
    from core.models import AttemptRecord
    from core.retry_memory import RetryMemory

    memory = RetryMemory(tmp_path, Task("T", "Goal", "Goal"), "implementation", RunConfig())
    memory.prepare("first")
    attempt = AttemptRecord(1, False, "fast_check", error_output="header\na.ts(2,3): error TS1205: type only")
    memory.record(attempt)
    assert "TS1205: type only" in memory.prepare("retry")


def test_repeated_requests_change_only_next_prompt(tmp_path):
    attempts, calls, final, ok = exercise(tmp_path, ["good", "again", "done"], repeating=True)
    assert ok and final == "done"
    assert [a.tool_activity["repeating"] for a in attempts] == [True, False, False]
    assert ["repeated identical requests" in prompt for _, prompt in calls] == [False, True, False]
