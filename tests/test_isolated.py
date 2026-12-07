import json
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from adapters.speckit_batch import SpecKitProgress
from adapters.sandbox import sandbox_command
from adapters.task_acceptance import new_test_has_assertion
from adapters.verifier import Verifier
from core import isolated
from core.isolated import original_state
from core.loop import OrchestratorLoop, _agent_envelope
from harness import main


def _git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()


@pytest.mark.parametrize("failure", [
    "none", "publication", "merge_conflict", "rollback", "interrupt", "agent_restart", "internal_task",
])
def test_isolated_validates_and_integrates_before_marking_checklist(tmp_path, monkeypatch, failure):
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / "tasks.md").write_text("- [ ] T01 Atualizar resultado\n", encoding="utf-8")
    (repo / "result.txt").write_text("old", encoding="utf-8")
    (repo / "verify.py").write_text(
        "from pathlib import Path\nraise SystemExit(Path('result.txt').read_text() != 'new')\n",
        encoding="utf-8",
    )
    (repo / "agent.py").write_text(
        "from pathlib import Path\n"
        "import json\n"
        "Path('result.txt').write_text('new')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', "
        "arquivos_alterados=['result.txt'], resumo_alteracao='Atualizado', hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    if failure == "agent_restart":
        config = repo / ".harness/config.yaml"
        config.parent.mkdir()
        config.write_text("agent_restart: true\nmax_agent_restarts: 2\n", encoding="utf-8")
        agent = repo / "agent.py"
        agent.write_text(
            "import json, sys\nfrom pathlib import Path\n"
            "if 'reiniciar_tarefa' in Path(sys.argv[1]).read_text(encoding='utf-8'):\n"
            "    print(json.dumps(dict(status_proposto='reiniciar_tarefa', arquivos_alterados=[], "
            "resumo_alteracao='Reavaliar', hipotese_ou_duvida=None)))\n"
            "    raise SystemExit(0)\n" + agent.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    if failure == "internal_task":
        config = repo / ".harness/config.yaml"
        config.parent.mkdir()
        verify_dependency = f'"{sys.executable}" check_dependency.py'
        config.write_text(json.dumps({"allowed_commands": [verify_dependency]}), encoding="utf-8")
        (repo / "check_dependency.py").write_text(
            "from pathlib import Path\nassert Path('dependency.txt').is_file()\n",
            encoding="utf-8",
        )
        agent = repo / "agent.py"
        agent.write_text(
            "import json, sys\nfrom pathlib import Path\n"
            "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
            "if '[T01-I1]' in prompt:\n"
            "    Path('dependency.txt').touch()\n"
            "    print(json.dumps(dict(status_proposto='alteracao_aplicada', "
            "arquivos_alterados=['dependency.txt'], resumo_alteracao='Preparado', hipotese_ou_duvida=None)))\n"
            "    raise SystemExit(0)\n"
            "if not Path('dependency.txt').exists():\n"
            f"    request = dict(title='Preparar', objective='Criar dependência', reason='Requisito do aceite', "
            f"criterion_id='objetivo', acceptance_cmd={verify_dependency!r})\n"
            "    print(json.dumps(dict(status_proposto='tarefa_interna', arquivos_alterados=[], "
            "resumo_alteracao='', hipotese_ou_duvida=None, tarefa_interna=request)))\n"
            "    raise SystemExit(0)\n"
            + agent.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    if failure == "rollback":
        agent = repo / "agent.py"
        agent.write_text(
            "import json\nfrom pathlib import Path\n"
            f"marker = Path({str(tmp_path / 'agent-ran')!r})\n"
            "Path('result.txt').write_text('new')\n"
            "if marker.exists():\n"
            "    print(json.dumps(dict(status_proposto='alteracao_aplicada', "
            "arquivos_alterados=['result.txt'], resumo_alteracao='Atualizado', "
            "hipotese_ou_duvida=None)))\n"
            "else:\n"
            "    marker.touch()\n"
            "    print('resposta sem envelope')\n",
            encoding="utf-8",
        )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    branch = _git(repo, "branch", "--show-current")
    base = _git(repo, "rev-parse", "HEAD")
    args = [
        "run", "--repo", str(repo), "--isolated", "--speckit", "tasks.md",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" verify.py',
    ]
    if failure == "interrupt":
        def interrupt_on_agent_output(self, line):
            signal.raise_signal(signal.SIGINT)

        monkeypatch.setattr(OrchestratorLoop, "_report_agent_output", interrupt_on_agent_output)
        assert main(args) == 130
        journal, = (repo / ".harness/state").glob("*.json")
        state = json.loads(journal.read_text(encoding="utf-8"))
        assert state["transition"] == "interrupted"
        assert state["result"]["status"] == "INTERRUPTED"
        assert (Path(state["worktree"]) / "result.txt").read_text() == "new"
        assert (repo / "result.txt").read_text() == "old"
        assert _git(repo, "rev-parse", "HEAD") == base
        assert (repo / "tasks.md").read_text(encoding="utf-8").startswith("- [ ]")
        return
    if failure == "rollback":
        restore = Verifier.restore_tree

        def interrupted_rollback(*args):
            raise RuntimeError("rollback interrompido")

        monkeypatch.setattr(Verifier, "restore_tree", interrupted_rollback)
        assert main(args) == 1
        state_path, = (repo / ".harness/state").glob("*.json")
        assert json.loads(state_path.read_text(encoding="utf-8"))["transition"] == "restoring_step"
        monkeypatch.setattr(Verifier, "restore_tree", restore)
        assert main(["run", "--repo", str(repo), "--resume", state_path.stem]) == 1
        state = json.loads(state_path.read_text(encoding="utf-8"))
        assert state["transition"] == "partial"
        assert _git(state["worktree"], "status", "--porcelain") == ""
        assert _git(repo, "rev-parse", "HEAD") == base
        assert main(["run", "--repo", str(repo), "--resume", state_path.stem]) == 0
        assert _git(repo, "show", "HEAD:result.txt") == "new"
        assert (repo / "tasks.md").read_text(encoding="utf-8").startswith("- [x]")
        return
    if failure == "merge_conflict":
        git = isolated.git

        def refuse_merge(repo, *args):
            if args[0] == "merge":
                raise RuntimeError("fast-forward recusado")
            return git(repo, *args)

        monkeypatch.setattr(isolated, "git", refuse_merge)
        assert main(args) == 1
        assert _git(repo, "rev-parse", "HEAD") == base
        assert (repo / "tasks.md").read_text(encoding="utf-8").startswith("- [ ]")
        assert _git(repo, "branch", "--list", "evoharness/*")
        return
    if failure == "publication":
        recover = SpecKitProgress.recover_publication

        def fail_publication(*args):
            raise ValueError("publicação interrompida")

        monkeypatch.setattr(SpecKitProgress, "recover_publication", fail_publication)
        assert main(args) == 1
        assert (repo / "tasks.md").read_text(encoding="utf-8").startswith("- [ ]")
        assert _git(repo, "show", "HEAD:result.txt") == "new"
        state_path, = (repo / ".harness/state").glob("*.json")
        monkeypatch.setattr(SpecKitProgress, "recover_publication", recover)
        assert main(["run", "--repo", str(repo), "--resume", state_path.stem]) == 0
    else:
        assert main(args) == 0
    assert _git(repo, "branch", "--show-current") == branch
    assert _git(repo, "rev-parse", "HEAD") != base
    assert _git(repo, "show", "HEAD:result.txt") == "new"
    assert (repo / "tasks.md").read_text(encoding="utf-8").startswith("- [x]")
    assert _git(repo, "show", "HEAD:tasks.md").startswith("- [ ]")
    state_path, = (repo / ".harness/state").glob("*.json")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["transition"] == "completed"
    if failure == "agent_restart":
        assert [attempt["stage_failed"] for attempt in state["attempts"]] == ["agent_restart", "agent_restart", ""]
    if failure == "internal_task":
        assert _git(repo, "rev-list", "--count", f"{base}..HEAD") == "1"
        assert [attempt["stage_failed"] for attempt in state["attempts"]] == ["internal_task_requested", "", "", ""]
        assert state["result"]["status"] == "PASSED"
    assert _git(repo, "branch", "--list", "evoharness/*") == ""


def test_speckit_isolated_update_preserves_edits_to_other_tasks(tmp_path):
    path = tmp_path / "tasks.md"
    path.write_text("- [ ] T01 Primeira\n- [ ] T02 Outra\n", encoding="utf-8")
    progress = SpecKitProgress(tmp_path, path)
    path.write_text("- [ ] T01 Primeira\n- [ ] T02 Editada\n", encoding="utf-8")
    progress.complete({"T01"}, allow_other_edits=True)
    assert path.read_text(encoding="utf-8") == "- [x] T01 Primeira\n- [ ] T02 Editada\n"


def test_isolated_rejects_dirty_repository_before_creating_branch(tmp_path):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    _git(tmp_path, "commit", "--allow-empty", "-m", "base")
    (tmp_path / "local.txt").write_text("trabalho local", encoding="utf-8")
    with pytest.raises(ValueError, match="alterações locais"):
        original_state(tmp_path)
    assert _git(tmp_path, "branch", "--list", "evoharness/*") == ""
    assert (tmp_path / "local.txt").read_text(encoding="utf-8") == "trabalho local"


def test_sandbox_passes_command_as_data_to_an_offline_namespace(tmp_path):
    workspace = tmp_path / "worktree"
    prompt = tmp_path / "prompt with spaces.md"
    command = 'agent < "prompt with spaces.md"'
    argv = sandbox_command("bwrap", workspace, command, prompt)
    assert "--unshare-all" in argv
    assert "--clearenv" in argv
    bind = argv.index("--bind")
    assert argv[bind + 1:bind + 3] == [str(workspace.resolve())] * 2
    assert argv[-7:] == ["--ro-bind", str(prompt), str(prompt), "--", "/bin/sh", "-c", command]


def test_isolated_splits_an_oversized_diff_by_criterion(tmp_path):
    repo = tmp_path
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    executable = f'"{sys.executable}"'
    (repo / "verify.py").write_text(
        "from pathlib import Path\nimport sys\n"
        "raise SystemExit(Path(sys.argv[1]).read_text() != 'ok')\n", encoding="utf-8",
    )
    (repo / "agent.py").write_text(
        "from pathlib import Path\nimport json, sys\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "files = [name for label, name in [('C1', 'a.txt'), ('C2', 'b.txt')] if f'[{label}]' in prompt]\n"
        "for name in files: Path(name).write_text('ok')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=files, "
        "resumo_alteracao='Atualizado', hipotese_ou_duvida=None)))\n", encoding="utf-8",
    )
    commands = [f"{executable} verify.py {name}" for name in ("a.txt", "b.txt")]
    for name in ("a.txt", "b.txt"):
        (repo / name).write_text("antes", encoding="utf-8")
    (repo / "tasks.yaml").write_text(
        "tasks:\n- id: T01\n  objective: Atualizar os resultados\n  criteria:\n"
        + "".join(
            f"  - id: C{i}\n    description: Atualizar resultado {i}\n"
            f"    acceptance_cmd: '{command}'\n"
            for i, command in enumerate(commands, start=1)
        ), encoding="utf-8",
    )
    config = repo / "evo.yaml"
    config.write_text(
        "max_changed_files: 1\nallowed_commands:\n"
        + "".join(f"- '{command}'\n" for command in commands), encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    assert main([
        "run", "--repo", str(repo), "--isolated", "--tasks-file", "tasks.yaml",
        "--config", str(config), "--agent-cmd", f'{executable} agent.py "{{prompt_file}}"',
    ]) == 0
    assert [_git(repo, "show", f"HEAD:{path}") for path in ("a.txt", "b.txt")] == ["ok", "ok"]
    state_path, = (repo / ".harness/state").glob("*.json")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["plan"] == [["C1"], ["C2"]]


def test_malformed_json():
    stage, _ = _agent_envelope("resultado: pronto", {"result.txt"})
    assert stage == "agent_format"
    stage, _ = _agent_envelope(json.dumps({
        "status_proposto": "alteracao_aplicada", "arquivos_alterados": [],
        "resumo_alteracao": "Pronto", "hipotese_ou_duvida": None,
    }), {"result.txt"})
    assert stage == "agent_scope"


@pytest.mark.parametrize("retries", [1, 2])
def test_speckit_ignores_unbound_preflight_and_preserves_test_on_format_error(tmp_path, capsys, retries):
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (repo / "tasks.md").write_text("- [ ] T01 Atualizar resultado\n", encoding="utf-8")
    acceptance = repo / "tests/acceptance/T01.py"
    acceptance.parent.mkdir(parents=True)
    acceptance.write_text("assert 'movimento'.islower()\n", encoding="utf-8")
    (repo / "result.txt").write_text("old", encoding="utf-8")
    (repo / "agent.py").write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "test = Path('tests/acceptance/T01.py')\n"
        "regression = \"from pathlib import Path\\nassert Path('result.txt').read_text() == 'new'\\n\"\n"
        "doubt = None\n"
        "if 'Etapa de teste primeiro' in prompt:\n"
        "    files = [test.as_posix()]\n"
        "    if 'O diff de teste foi preservado' in prompt:\n"
        "        assert test.read_text() == regression\n"
        "    else:\n"
        "        test.write_text(regression)\n"
        "        doubt = 'x' * 501\n"
        "else:\n"
        "    assert test.read_text() == regression\n"
        "    files = ['result.txt']\n"
        "    Path(files[0]).write_text('new')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=files,\n"
        "                      resumo_alteracao='Atualizado', hipotese_ou_duvida=doubt)))\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    result = main([
        "run", "--repo", str(repo), "--isolated", "--speckit", "tasks.md",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--max-retries", str(retries),
    ])
    assert "O campo hipotese_ou_duvida tem 501 caracteres. Limite: 500." in capsys.readouterr().out
    if retries == 1:
        assert result == 1
        worktree, = (repo / ".harness/worktrees").iterdir()
        assert "result.txt" in (worktree / acceptance.relative_to(repo)).read_text()
        assert (repo / "result.txt").read_text() == "old"
    else:
        assert result == 0
        assert (repo / "result.txt").read_text() == "new"
        assert "[x]" in (repo / "tasks.md").read_text()


def test_envelope_extracted_from_agent_transcript():
    envelope = json.dumps({
        "status_proposto": "alteracao_aplicada", "arquivos_alterados": ["result.txt"],
        "resumo_alteracao": "Atualizado", "hipotese_ou_duvida": None,
    })
    transcript = (
        "\x1b[0m\n> build · qwen3.8-27b\nVou explorar o repositório.\n"
        "→ Read tasks.md \n" + json.dumps({"outro": "objeto"}) + "\n" + envelope + "\n"
    )
    stage, error = _agent_envelope(transcript, {"result.txt"})
    assert (stage, error) == ("", "")
    pretty = (
        "{\n  \"status_proposto\": \"alteracao_aplicada\",\n"
        "  \"arquivos_alterados\": [\"result.txt\"],\n"
        "  \"resumo_alteracao\": \"Atualizado\",\n"
        "  \"hipotese_ou_duvida\": null\n}"
    )
    stage, _ = _agent_envelope("narrativa\n```json\n" + pretty + "\n```\n", {"result.txt"})
    assert stage == ""
    stage, _ = _agent_envelope("narrativa\n" + pretty + "\n", {"result.txt"})
    assert stage == ""
    stage, _ = _agent_envelope("resultado: pronto\n", {"result.txt"})
    assert stage == "agent_format"


def test_assertion_audit_rejects_trivial_python_test(tmp_path):
    path = tmp_path / "tests/test_behavior.py"
    path.parent.mkdir()
    path.write_text("def test_behavior():\n    assert value == value\n", encoding="utf-8")
    assert not new_test_has_assertion(tmp_path, {"tests/test_behavior.py"})
    path.write_text("def test_behavior():\n    assert calculate() == 7\n", encoding="utf-8")
    assert new_test_has_assertion(tmp_path, {"tests/test_behavior.py"})

@pytest.mark.parametrize("expires", ["agent", "acceptance"])
def test_isolated_timeout_keeps_implementation_for_independent_validation(tmp_path, expires):
    repo = tmp_path / "project"
    repo.mkdir()
    calls = tmp_path / "agent-calls"
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (repo / "verify.py").write_text(
        "from pathlib import Path\nimport time\n"
        "if not Path('result.txt').exists(): raise SystemExit(1)\n"
        "assert Path('result.txt').read_text() == 'new'\n"
        "time.sleep(3)\n",
        encoding="utf-8",
    )
    (repo / "agent.py").write_text(
        "from pathlib import Path\nimport json, subprocess, sys\n"
        f"with Path({str(calls)!r}).open('a') as f: f.write('call\\n')\n"
        "Path('result.txt').write_text('new')\n"
        + ("subprocess.run([sys.executable, '-c', 'import time; time.sleep(10)'])\n" if expires == "agent" else
           "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=['result.txt'], "
           "resumo_alteracao='Atualizado', hipotese_ou_duvida=None)))\n"),
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    code = main([
        "run", "--repo", str(repo), "--task", "Atualizar resultado", "--isolated", "--non-interactive",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" verify.py', "--timeout", "2", "--max-retries", "1",
        *([] if expires == "acceptance" else ["--validation-timeout", "8"]),
    ])
    if expires == "acceptance":
        assert code == 1
        journal = next((repo / ".harness/state").glob("*.json"))
        assert json.loads(journal.read_text(encoding="utf-8"))["transition"] == "partial"
        code = main(["run", "--repo", str(repo), "--resume", journal.stem, "--validation-timeout", "8"])
    assert code == 0
    assert calls.read_text().splitlines() == ["call"]
    assert (repo / "result.txt").read_text() == "new"
