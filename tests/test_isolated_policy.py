import json
import subprocess
import sys

import pytest

from adapters import sandbox
from core.isolated import IsolatedLoop, git
from core.models import AcceptanceCriterion, RunConfig, Task


@pytest.fixture
def workspace(tmp_path):
    repo = tmp_path / "project"
    repo.mkdir()
    git(repo, "init")
    git(repo, "config", "user.name", "Evo Test")
    git(repo, "config", "user.email", "test@example.com")
    (repo / "result.txt").write_text("old", encoding="utf-8")
    (repo / "agent.py").write_text(
        "import json\n"
        "from pathlib import Path\n"
        "Path('result.txt').write_text('new')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', "
        "arquivos_alterados=['result.txt'], resumo_alteracao='Atualizado', hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    checked_from = tmp_path / "checked-from.txt"
    (repo / "verify.py").write_text(
        "from pathlib import Path\n"
        f"Path({str(checked_from)!r}).write_text(str(Path.cwd()), encoding='utf-8')\n"
        "assert Path('result.txt').read_text() == 'new'\n",
        encoding="utf-8",
    )
    git(repo, "add", ".")
    git(repo, "commit", "-m", "base")
    config = RunConfig(isolated=True, agent_cmd=f'"{sys.executable}" agent.py "{{prompt_file}}"')
    return repo, config, f'"{sys.executable}" verify.py', checked_from


def _state(repo):
    journal, = (repo / ".harness/state").glob("*.json")
    return json.loads(journal.read_text(encoding="utf-8"))


@pytest.mark.parametrize("approved", [True, False])
def test_isolated_allowlist_executes_outside_command_only_after_approval(workspace, approved):
    repo, config, command, checked_from = workspace
    base = git(repo, "rev-parse", "HEAD")
    questions = []

    def review(question):
        assert not checked_from.exists()
        questions.append(question)
        return approved

    result = IsolatedLoop(repo, config, review=review).execute_task(
        Task("T01", "Atualizar resultado", "Trocar old por new", acceptance_cmd=command),
    )
    assert len(questions) == 1
    assert command in questions[0]
    state = _state(repo)
    assert state["decisions"][0]["accepted"] is approved
    assert config.allowed_commands == []
    if approved:
        assert result.status == "PASSED"
        assert checked_from.read_text(encoding="utf-8") == state["worktree"]
        assert (repo / "result.txt").read_text(encoding="utf-8") == "new"
    else:
        assert result.status == "BLOCKED"
        assert not checked_from.exists()
        assert git(repo, "rev-parse", "HEAD") == base
        assert not git(repo, "branch", "--list", "evoharness/*").strip()


@pytest.mark.parametrize(("required", "approved", "status"), [
    (True, True, "PASSED"),
    (True, False, "BLOCKED"),
    (False, False, "PASSED"),
])
def test_human_review_gates_commit_only_when_required(workspace, required, approved, status):
    repo, config, command, _ = workspace
    config.allowed_commands.append(command)
    base = git(repo, "rev-parse", "HEAD")

    def review(question):
        assert "[C2]" in question
        state = _state(repo)
        assert state["transition"] == "awaiting_review"
        assert git(repo, "rev-parse", "HEAD") == base
        return approved

    result = IsolatedLoop(repo, config, review=review).execute_task(
        Task("T02", "Revisar resultado", "Trocar old por new", criteria=[
            AcceptanceCriterion("C1", "Conteúdo igual a new", command),
            AcceptanceCriterion("C2", "Apresentação aprovada", required=required, human_review=True),
        ]),
    )
    state = _state(repo)
    decision, = state["decisions"]
    assert result.status == status
    assert decision["accepted"] is approved
    assert decision["tree"] == state["tree"]
    if status == "PASSED":
        assert git(repo, "rev-parse", "HEAD^{tree}").strip() == decision["tree"]
        assert [(item.criterion_id, item.status) for item in result.criteria_results] == [
            ("C1", "PASSED"), ("C2", "PASSED" if approved else "FAILED"),
        ]
    else:
        assert git(repo, "rev-parse", "HEAD") == base
        assert git(repo, "branch", "--list", "evoharness/*").strip()


def test_successful_acceptance_cannot_publish_files_outside_scope(workspace):
    repo, config, command, checked_from = workspace
    config.allowed_commands.append(command)
    base = git(repo, "rev-parse", "HEAD")
    result = IsolatedLoop(repo, config).execute_task(
        Task("T03", "Restringir arquivos", "Trocar old por new",
             acceptance_cmd=command, allowed_paths=["other.txt"]),
    )
    assert checked_from.exists()
    assert result.status == "BLOCKED"
    assert "result.txt" in result.diagnosis
    assert git(repo, "rev-parse", "HEAD") == base
    assert (repo / "result.txt").read_text(encoding="utf-8") == "old"
    state = _state(repo)
    assert state["result"]["criteria_results"][0]["status"] == "PASSED"
    candidate_diff = subprocess.run(
        ["git", "diff", "--cached", "--name-only"], cwd=state["worktree"],
        check=True, capture_output=True, text=True,
    )
    assert candidate_diff.stdout.splitlines() == ["result.txt"]


def test_format_retry_does_not_preserve_changes_outside_scope(workspace):
    repo, config, command, _ = workspace
    config.max_retries = 1
    config.allowed_commands.append(command)
    (repo / "agent.py").write_text(
        "from pathlib import Path\n"
        "Path('result.txt').write_text('new')\n"
        "print('resposta sem envelope')\n",
        encoding="utf-8",
    )
    git(repo, "add", "agent.py")
    git(repo, "commit", "-m", "Configura resposta malformada")
    base = git(repo, "rev-parse", "HEAD")

    result = IsolatedLoop(repo, config).execute_task(
        Task("T03", "Restringir arquivos", "Trocar old por new",
             acceptance_cmd=command, allowed_paths=["other.txt"]),
    )

    assert result.status == "BLOCKED"
    attempt, = result.attempts
    assert attempt.stage_failed == "agent_scope"
    assert "result.txt" in attempt.error_output
    assert git(repo, "rev-parse", "HEAD") == base
    assert not git(repo, "branch", "--list", "evoharness/*").strip()
    assert (repo / "result.txt").read_text(encoding="utf-8") == "old"


def test_sandbox_backend_fails_closed_without_bubblewrap(monkeypatch):
    monkeypatch.setattr(sandbox.sys, "platform", "linux")
    monkeypatch.setattr(sandbox.shutil, "which", lambda executable: None)
    with pytest.raises(ValueError, match="Bubblewrap"):
        sandbox.sandbox_launcher()
