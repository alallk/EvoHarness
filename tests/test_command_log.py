import json
from pathlib import Path
import subprocess
import sys

import pytest

from core import command_log as log


@pytest.fixture(autouse=True)
def private(tmp_path, monkeypatch):
    monkeypatch.setattr(log, "HOME", tmp_path / "private")


def test_pair_reopen_and_isolation(tmp_path):
    with log.session(tmp_path) as run:
        log.stage("T01", "implementation", 2)
        first = log.begin("validation", "test --password secret731", tmp_path)
        log.finish(first, 0, "ok", "token=secret731")
        log.begin("git", ["git", "status"], tmp_path)
    one, two = log.read(tmp_path, run)
    assert one["exit"] == 0 and one["seconds"] >= 0 and one["started"].endswith("+00:00")
    assert one["attempt"] == 2 and one["task"] == "T01"
    assert two["status"] == "incomplete" and two["id"] != one["id"]
    assert "secret731" not in log.path(tmp_path, run).read_text()
    assert not log.read(tmp_path / "other", run)
    with pytest.raises(ValueError):
        log.read(tmp_path, "../bad")


def test_bounded_and_redacted(tmp_path):
    value = log.safe('{"password":"secret731"} Bearer secret731 /home/person/file C:\\Users\\private\\doc')
    assert "secret731" not in value and "person" not in value and "private" not in value
    assert log.safe("x" * 15000).endswith("[truncado]")
    assert "secret731" not in log.safe("<think>secret731</think>answer")


def test_native_agent_and_blocked_validation(tmp_path):
    from adapters.runner import AgentRunner
    from adapters.verifier import Verifier
    (tmp_path / "agent.py").write_text("print('done')")
    with log.session(tmp_path) as run:
        log.stage("T02", "implementation", 1)
        agent = AgentRunner(tmp_path, f'"{sys.executable}" agent.py "{{prompt_file}}"')
        for _ in range(2):
            assert agent.run("test token=secret731").success
        Verifier(tmp_path, allowed_commands=set()).run_command("blocked")
    one, two, denied = log.read(tmp_path, run)
    assert one["prompt_id"] == two["prompt_id"] and one["command"] == two["command"]
    assert one["kind"] == "agent" and one["stdout"].strip() == "done"
    assert denied["status"] == "blocked" and denied["exit"] is None
    assert "secret731" not in str(one)


def test_git_and_inline_agent(tmp_path):
    from adapters.runner import AgentRunner
    from core.isolated import git
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    with log.session(tmp_path) as run:
        git(tmp_path, "status", "--short")
        result = AgentRunner(tmp_path, f'"{sys.executable}" -c "print(123)" "{{prompt}}"').run("hello")
    rows = log.read(tmp_path, run)
    assert result.success and [r["kind"] for r in rows] == ["git", "agent"]
    assert "{prompt}" in rows[1]["command"] and rows[1]["prompt"] == "hello"
