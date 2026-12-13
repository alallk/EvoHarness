import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from adapters.runner import AgentRunner
from harness import main


FAKE_OPENCODE = r"""
import base64
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import sleep

session_id = "session-test"
active = Path("active")
interrupted = Path("interrupted")
password = os.environ.get("OPENCODE_PASSWORD")

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def authenticated(self):
        expected = "Basic " + base64.b64encode(f"opencode:{password}".encode()).decode()
        if self.headers.get("Authorization") == expected:
            return True
        self.reply(401, {})
        return False

    def do_POST(self):
        if not self.authenticated():
            return
        if self.path == "/api/session":
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert Path(request["directory"]) == Path.cwd()
            self.reply(200, {"data": {"id": session_id}})
        elif self.path == f"/api/session/{session_id}/interrupt":
            assert active.exists()
            interrupted.touch()
            if os.environ.get("EVO_TEST_INTERRUPT_ERROR"):
                self.reply(500, {})
                return
            active.unlink()
            self.reply(200, {"interrupted": True})
        else:
            self.reply(404, {})

    def do_GET(self):
        if self.authenticated():
            assert self.path == "/api/session/active"
            self.reply(200, {"data": {session_id: {}} if active.exists() else {}})

if sys.argv[1] == "serve":
    assert password
    assert "--stdio" in sys.argv
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        print(json.dumps({"url": f"http://127.0.0.1:{server.server_port}"}), flush=True)
        sys.stdin.read()
        if not os.environ.get("EVO_TEST_USE_RULE_PATH"):
            Path("server-stopped").touch()
else:
    assert sys.argv[1] == "run"
    assert "--standalone" not in sys.argv
    assert sys.argv[sys.argv.index("--session") + 1] == session_id
    assert sys.argv[sys.argv.index("--model") + 1] == "provider/model"
    prompt = sys.stdin.read()
    assert prompt
    if os.environ.get("EVO_TEST_USE_RULE_PATH"):
        rule_path = next(line.removeprefix("### Project rules: ")
                         for line in prompt.splitlines() if line.startswith("### Project rules: "))
        rule = Path(rule_path).resolve()
        assert Path.cwd().parent.name == "worktrees"
        rule.with_name("result.txt").write_text("ok", encoding="utf-8")
        print(json.dumps(dict(status_proposto="alteracao_aplicada", arquivos_alterados=["result.txt"],
                              hipotese_ou_duvida=None)), flush=True)
        raise SystemExit(0)
    active.touch()
    print("agent active", flush=True)
    sleep(30)
"""


@pytest.fixture
def fake_opencode(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "fake.py"
    fake.write_text(FAKE_OPENCODE, encoding="utf-8")
    if os.name == "nt":
        executable = bin_dir / "opencode.cmd"
        executable.write_text(f'@"{sys.executable}" "{fake}" %*\n', encoding="utf-8")
    else:
        executable = bin_dir / "opencode"
        executable.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n', encoding="utf-8")
        executable.chmod(0o700)
    return f'"{executable}" run --standalone --model provider/model < "{{prompt_file}}"'


@pytest.mark.parametrize("stop", ["timeout", "ctrl-c", "api-error", "scope-change"])
def test_managed_opencode_cancels_before_local_shutdown(tmp_path, monkeypatch, fake_opencode, stop):
    if stop == "api-error":
        monkeypatch.setenv("EVO_TEST_INTERRUPT_ERROR", "1")
    statuses = []

    def output(line):
        if stop == "ctrl-c" and line == "agent active":
            raise KeyboardInterrupt

    runner = AgentRunner(
        tmp_path, fake_opencode,
        timeout_sec=2, on_output=output, on_cancellation=statuses.append,
    )
    if stop == "scope-change":
        runner.check_scope = lambda: ("production.py",) if (tmp_path / "active").exists() else ()
    if stop == "ctrl-c":
        with pytest.raises(KeyboardInterrupt):
            runner.run("prompt")
    else:
        result = runner.run("prompt")
        assert result.exit_code == (125 if stop == "scope-change" else 124)
        if stop == "scope-change":
            assert result.scope_paths == ("production.py",)
        assert "agent active" in result.output
    assert (tmp_path / "interrupted").exists()
    assert (tmp_path / "server-stopped").exists()
    assert statuses == ["unconfirmed" if stop == "api-error" else "confirmed"]


def test_isolated_cli_records_session_cancellation(tmp_path, fake_opencode, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (
        ["init", "--quiet"], ["config", "user.name", "Evo Test"],
        ["config", "user.email", "test@example.invalid"],
        ["-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "base"],
    ):
        subprocess.run(["git", *args], cwd=repo, check=True)
    exit_code = main([
        "run", "--repo", str(repo), "--task", "Produce a result", "--isolated", "--non-interactive",
        "--verify", f'"{sys.executable}" -c "raise SystemExit(1)"', "--max-retries", "1",
        "--timeout", "2", "--agent-cmd", fake_opencode,
    ])
    journal, = (repo / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    cancellation, = state["agent_cancellations"]
    assert cancellation["attempt"] == 1
    assert cancellation["phase"] == "implementation"
    assert cancellation["status"] == "confirmed"
    assert state["attempts"][0]["agent_exit_code"] == 124
    assert "OpenCode confirmou a sessão inativa." in capsys.readouterr().out
    assert exit_code == 1


def test_isolated_opencode_resolves_absolute_project_rules_in_task_worktree(
    tmp_path, fake_opencode, monkeypatch,
):
    repo = tmp_path / "repo"
    repo.mkdir()
    rules = repo / "AGENTS.md"
    rules.write_text("Place the result next to this file.\n", encoding="utf-8")
    for args in (
        ["init", "--quiet"], ["config", "user.name", "Evo Test"],
        ["config", "user.email", "test@example.invalid"],
        ["add", "AGENTS.md"], ["-c", "commit.gpgsign=false", "commit", "-qm", "base"],
    ):
        subprocess.run(["git", *args], cwd=repo, check=True)
    monkeypatch.setenv("EVO_TEST_USE_RULE_PATH", "1")

    exit_code = main([
        "run", "--repo", str(repo), "--task", "Produce a result", "--isolated", "--non-interactive",
        "--rules", str(rules), "--max-retries", "1", "--agent-cmd", fake_opencode,
        "--verify", f'"{sys.executable}" -c "from pathlib import Path; assert Path(\'result.txt\').exists()"',
    ])

    journal, = (repo / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    assert exit_code == 0, state.get("reason")
    assert state["transition"] == "completed"
    assert (repo / "result.txt").read_text(encoding="utf-8") == "ok"
