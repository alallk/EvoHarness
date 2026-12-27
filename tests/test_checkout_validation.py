import json
import subprocess
import sys

import pytest

from core import isolated
from core.auditor import HarnessAuditor
from core.models import AttemptRecord, RunConfig, Task
from core.retry_memory import RetryMemory


@pytest.mark.parametrize("mode", ["fragile", "portable", "diverged"])
def test_checkout_validation(tmp_path, monkeypatch, mode):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "Test")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / ".gitattributes").write_text("answer text eol=crlf\n")
    (tmp_path / "answer").write_bytes(b"old\r\n")
    (tmp_path / "agent.py").write_text(
        'from pathlib import Path\nPath("answer").write_bytes(b"new\\n")\n'
        'print(\'{"status_proposto":"alteracao_aplicada","arquivos_alterados":["answer"],'
        '"hipotese_ou_duvida":null}\')\n')
    (tmp_path / "check.py").write_text(
        'from pathlib import Path\ndata=Path("answer").read_bytes()\n'
        + ('assert data == b"new\\n"\n' if mode == "fragile" else 'assert data.strip()==b"new"\n'))
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    native = isolated.git

    def merge(repo, *args, **kwargs):
        result = native(repo, *args, **kwargs)
        if mode == "diverged" and args[0] == "merge":
            (tmp_path / "answer").write_bytes(b"new\n")
        return result

    monkeypatch.setattr(isolated, "git", merge)
    check = f'"{sys.executable}" check.py'
    cfg = RunConfig(isolated=True, max_retries=1, allowed_commands=[check],
                    agent_cmd=f'"{sys.executable}" agent.py "{{prompt_file}}"')
    published = []
    worker = isolated.IsolatedLoop(tmp_path, cfg, on_task_passed=published.append)
    result = worker.execute_task(Task("T1", "Goal", "Goal", acceptance_cmd=check))
    journal = json.loads(next((tmp_path / ".harness/state").glob("*.json")).read_text(encoding="utf8"))
    assert result.attempts[-1].passed
    if mode == "portable":
        assert result.status == "PASSED" and published
        assert (tmp_path / "answer").read_bytes() == b"new\r\n"
        assert journal["checkout_changed"] == ["answer"]
    else:
        assert result.status == "BLOCKED" and not published
        assert "checkout" in result.diagnosis.lower()
        assert journal["result"]["status"] == "BLOCKED"
        if mode == "fragile":
            assert git("rev-parse", "HEAD") == base
        else:
            git("add", "answer")
            assert not git("status", "--porcelain")
            state_path = next((tmp_path / ".harness/state").glob("*.json"))
            with pytest.raises(ValueError, match="checkout"):
                isolated.resume_execution(tmp_path, state_path.stem)
            (tmp_path / "answer").write_bytes(b"new\r\n")
            git("add", "answer")
            assert isolated.resume_execution(tmp_path, state_path.stem) == 0
            recovered = json.loads(state_path.read_text(encoding="utf8"))
            assert recovered["transition"] == "completed"
            assert recovered["result"]["status"] == "PASSED"


def test_memory_after_own_edit(tmp_path):
    path = tmp_path / "item"
    task = Task("T1", "Goal", "Goal", context_files=["item"])
    memory = RetryMemory(tmp_path, task, "implementation", RunConfig())
    memory.prepare("start")
    path.write_text("agent")
    attempt = AttemptRecord(1, False, "verify_suite", error_output="item(1,1): error TS2308: duplicate")
    memory.record(attempt, changed={"item"})
    assert "TS2308" in memory.prepare("next")
    path.write_text("external")
    assert memory.prepare("next") == "next"


def test_authoring_time(tmp_path):
    (tmp_path / ".harness").mkdir()
    attempt = dict(phase="test_first", duration_sec=1262.647, agent_duration_sec=1260.339,
                   validation_durations_sec={"red_check": 0.492})
    data = {"summary": {}, "results": [{"task_id":"T010", "status":"PASSED", "attempts":[attempt]}]}
    (tmp_path / ".harness/run_log.json").write_text(json.dumps(data))
    report = HarnessAuditor(tmp_path).generate_heuristic_report().read_text(encoding="utf8")
    assert all(s in report for s in ("T010", "test_first", "1260.339", "0.492", "1262.647"))
