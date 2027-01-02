import json
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from adapters.acceptance_terminal_failure import terminal_acceptance_failures
from adapters.speckit_batch import SpecKitProgress
from adapters.sandbox import sandbox_command
from adapters.task_acceptance import new_test_has_assertion, test_authoring_instructions as authoring_instructions
from adapters.verifier import Verifier
from core import isolated
from core.isolated import original_state
from core.loop import OrchestratorLoop, _agent_envelope
from core.release import package_version
from harness import main


def _git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()


@pytest.mark.parametrize("failure", [
    "none", "prevalidated", "publication", "merge_conflict", "rollback", "interrupt", "agent_restart", "internal_task", "format",
    "format_exhausted",
])
def test_isolated_validates_and_integrates_before_marking_checklist(tmp_path, monkeypatch, failure):
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / "tasks.md").write_text("- [ ] T01 Atualizar resultado\n", encoding="utf-8")
    (repo / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (repo / "result.txt").write_text("new" if failure == "prevalidated" else "old", encoding="utf-8")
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
    if failure in {"rollback", "format", "format_exhausted"}:
        agent = repo / "agent.py"
        expected = "old" if failure == "rollback" else "new"
        first_response = (
            json.dumps(dict(status_proposto="alteracao_aplicada", arquivos_alterados=[], hipotese_ou_duvida=None))
            if failure == "rollback" else json.dumps(dict(status_proposto="alteracao_aplicada"))
        )
        agent.write_text(
            "import json\nfrom pathlib import Path\n"
            f"marker = Path({str(tmp_path / 'agent-ran')!r})\n"
            "if marker.exists():\n"
            f"    assert Path('result.txt').read_text() == {expected!r}\n"
            "    Path('result.txt').write_text('new')\n"
            "    print(json.dumps(dict(status_proposto='alteracao_aplicada', "
            "arquivos_alterados=['result.txt'], "
            "hipotese_ou_duvida=None)))\n"
            "else:\n"
            "    marker.touch()\n"
            "    Path('result.txt').write_text('new')\n"
            f"    print({first_response!r})\n",
            encoding="utf-8",
        )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    branch = _git(repo, "branch", "--show-current")
    base = _git(repo, "rev-parse", "HEAD")
    args = [
        "run", "--repo", str(repo), "--isolated", "--no-decompose", "--speckit", "tasks.md",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" verify.py',
    ]
    if failure == "format_exhausted":
        assert main([*args, "--max-retries", "1"]) == 1
        journal, = (repo / ".harness/state").glob("*.json")
        state = json.loads(journal.read_text(encoding="utf-8"))
        assert (state["transition"], state["reason"]) == ("partial", "AGENT_FORMAT_ERROR")
        assert (Path(state["worktree"]) / "result.txt").read_text() == "new"
        assert (repo / "result.txt").read_text() == "old"
        assert _git(repo, "rev-parse", "HEAD") == base
        return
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
        assert _git(repo, "show", "HEAD:tasks.md").startswith("- [x]")
        assert _git(repo, "status", "--porcelain") == ""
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
    assert _git(repo, "show", "HEAD:tasks.md").startswith("- [x]")
    assert _git(repo, "status", "--porcelain") == ""
    state_path, = (repo / ".harness/state").glob("*.json")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["evoharness_version"] == package_version()
    assert state["transition"] == "completed"
    if failure == "prevalidated":
        assert _git(repo, "diff", "--name-only", base, "HEAD") == "tasks.md"
        assert state["result"]["attempts"] == []
    if failure == "format":
        assert [attempt["stage_failed"] for attempt in state["attempts"]] == ["agent_format", ""]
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


def test_isolated_rejects_dirty_repository_before_creating_branch(tmp_path, capsys):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    _git(tmp_path, "commit", "--allow-empty", "-m", "base")
    (tmp_path / "local.txt").write_text("trabalho local", encoding="utf-8")
    with pytest.raises(ValueError, match="alterações locais"):
        original_state(tmp_path)
    assert main([
        "run", "--repo", str(tmp_path), "--isolated", "--non-interactive", "--task", "Atualizar resultado",
        "--verify", "git status", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]) == 1
    error = capsys.readouterr().err
    assert "A árvore de trabalho do Git está suja" in error
    assert "?? local.txt" in error
    assert "Próxima ação: Revise git status --short" in error
    assert _git(tmp_path, "branch", "--list", "evoharness/*") == ""
    assert (tmp_path / "local.txt").read_text(encoding="utf-8") == "trabalho local"


@pytest.mark.parametrize("writer", ["agent-timeout", "validation", "checklist"])
def test_isolated_blocks_edits_to_original_checkout(tmp_path, capsys, writer):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    checklist = "- [ ] T01 Atualizar resultado\n- [ ] T02 Outra tarefa\n"
    (repo / "tasks.md").write_text(checklist, encoding="utf-8")
    (repo / "value.txt").write_text("original", encoding="utf-8")
    command = repo / "command.py"
    # Embed the original path to reproduce writes that ignore the agent's cwd.
    command.write_text(
        "from pathlib import Path\nfrom time import sleep\n"
        f"original = Path({str(repo)!r})\n"
        "Path('tests').mkdir(exist_ok=True)\n"
        "Path('tests/worktree-evidence').write_text('candidate')\n"
        + (
            "(original / 'tasks.md').write_text('- [x] T01 Alterada\\n- [ ] T02 Outra tarefa\\n', encoding='utf-8')\n"
            if writer == "checklist" else
            "(original / 'value.txt').write_text('external edit')\n"
            "(original / 'external-test.txt').write_text('preserved')\n"
        )
        + ("sleep(30)\n" if writer == "agent-timeout" else ""),
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base")
    base = _git(repo, "rev-parse", "HEAD")
    args = [
        "run", "--repo", str(repo), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        "--batch-policy", "skip-dependents", "--timeout", "2", "--max-retries", "3",
        "--agent-cmd", f'"{sys.executable}" command.py "{{prompt_file}}"',
    ]
    if writer == "validation":
        args += ["--verify", f'"{sys.executable}" command.py']
    assert main(args) == 1
    journal, = (repo / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    assert state["transition"] == "blocked"
    assert state["result"]["diagnosis"] == "ORIGINAL_CHECKOUT_CHANGED"
    assert _git(repo, "rev-parse", "HEAD") == base
    assert (Path(state["worktree"]) / "tests/worktree-evidence").read_text() == "candidate"
    output = capsys.readouterr().out
    assert "O checkout principal foi alterado" in output
    assert "Tarefa 2/2" not in output
    if writer == "checklist":
        assert state["original_checkout_changes"] == [" M tasks.md"]
        assert "[x] T01 Alterada" in (repo / "tasks.md").read_text(encoding="utf-8")
    else:
        assert set(state["original_checkout_changes"]) == {" M value.txt", "?? external-test.txt"}
        assert (repo / "value.txt").read_text() == "external edit"
        assert (repo / "external-test.txt").read_text() == "preserved"
        assert (repo / "tasks.md").read_text(encoding="utf-8") == checklist
    if writer == "validation":
        assert "Executando agente" not in output
    else:
        assert state["attempt_number"] == 1
        attempt, = state["attempts"]
        assert attempt["stage_failed"] == "ORIGINAL_CHECKOUT_CHANGED"
        assert attempt["agent_exit_code"] == (124 if writer == "agent-timeout" else 0)


@pytest.mark.parametrize("error_type", [
    "SyntaxError", "RuntimeError", "ModuleNotFoundError", "exit_without_assertion", "sibling_criterion",
])
def test_speckit_guides_one_criterion_at_a_time_and_repairs_broken_test(tmp_path, error_type):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Atualizar resultados\n- [ ] Atualizar primeiro resultado (FR-001)\n- [ ] Atualizar segundo resultado (FR-002)\n",
        encoding="utf-8",
    )
    (tmp_path / "spec.md").write_text(
        "CONTEXTO INTEGRAL DA ESPECIFICAÇÃO\n- **FR-001**: marcador alfa\n- **FR-002**: marcador beta\n",
        encoding="utf-8",
    )
    broken_test = {
        "SyntaxError": "assert (\n",
        "RuntimeError": 'from pathlib import Path\nassert Path.cwd()\nraise RuntimeError("runner indisponivel")\n',
        "ModuleNotFoundError": "import missing_acceptance_support\nassert missing_acceptance_support.ready\n",
        "exit_without_assertion": "raise SystemExit(1)\n\ndef uncalled():\n    assert Path('result').exists()\n",
        "sibling_criterion": "",
    }[error_type]
    error_marker = {
        "exit_without_assertion": "No failing assertion ran",
        "sibling_criterion": "Arquivos de outros critérios",
    }.get(error_type, error_type)
    (tmp_path / ".agent.py").write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "first = 'T01-C01' in prompt\n"
        "assert 'CONTEXTO INTEGRAL' not in prompt\n"
        "assert ('marcador alfa' in prompt) is first\n"
        "assert ('marcador beta' in prompt) is not first\n"
        "assert ('Atualizar segundo resultado' not in prompt) if first else Path('a.txt').exists()\n"
        "result = Path('a.txt' if first else 'b.txt')\n"
        "if 'Test-first phase' in prompt:\n"
        "    test = Path('tests/acceptance') / ('T01-C01.py' if first else 'T01-C02.py')\n"
        "    test.parent.mkdir(parents=True, exist_ok=True)\n"
        f"    if first and {error_type!r} == 'sibling_criterion' and {error_marker!r} not in prompt:\n"
        "        with test.with_name('T01-C02.py').open('w') as sibling:\n"
        "            sibling.write('assert 1 == 2\\n')\n"
        "        print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=['tests/acceptance/T01-C02.py'], hipotese_ou_duvida=None)))\n"
        "        raise SystemExit(0)\n"
        f"    if first and not test.exists() and {error_type!r} != 'sibling_criterion':\n"
        f"        test.write_text({broken_test!r})\n"
        "    else:\n"
        "        if first:\n"
        f"            assert {error_marker!r} in prompt\n"
        f"            if {error_type!r} != 'sibling_criterion':\n"
        "                assert 'Fix the error below in the preserved test' in prompt and 'T01-C01.py' in prompt\n"
        "            else:\n"
        "                assert not test.with_name('T01-C02.py').exists()\n"
        "        test.write_text('import sys\\nfrom pathlib import Path\\n'"
        " + f'p = Path({result.name!r})\\ntry:\\n    assert p.exists()\\n'"
        " + 'except AssertionError:\\n    print(\"resultado ausente\")\\n    sys.exit(1)\\n')\n"
        "    changed = test.as_posix()\n"
        "else:\n"
        "    assert 'resultado ausente' in prompt\n"
        "    result.write_text('ok')\n"
        "    changed = result.as_posix()\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[changed], "
        "resumo_alteracao='Atualizado', hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "base")
    assert main([
        "run", "--repo", str(tmp_path), "--isolated", "--no-decompose", "--speckit", "tasks.md", "--max-retries", "2",
        "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"',
    ]) == 0
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    assert [(a["task_id"], a["phase"], a["passed"]) for a in state["attempts"]] == [
        ("T01-C01", "test_first", False), ("T01-C01", "test_first", True),
        ("T01-C01", "implementation", True),
        ("T01-C02", "test_first", True), ("T01-C02", "implementation", True),
    ]
    assert (tmp_path / "tasks.md").read_text(encoding="utf-8").count("[x]") == 2


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js indisponível")
@pytest.mark.parametrize("missing", [True, False])
def test_explicit_node_acceptance_blocks_missing_file_but_implements_on_assertion(tmp_path, capsys, missing):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (tmp_path / "evo.yaml").write_text("locale: en\nmax_envelope_text_chars: 1000\n", encoding="utf-8")
    (tmp_path / "value.txt").write_text("antes", encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "from pathlib import Path\n"
        "import json\n"
        "Path('value.txt').write_text('ok')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=['value.txt'], "
        "resumo_alteracao='x' * 1063, hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    if not missing:
        (tmp_path / "target.test.cjs").write_text(
            "const { test } = require('node:test');\n"
            "const assert = require('node:assert/strict');\n"
            "const fs = require('node:fs');\n"
            "test('resultado', () => assert.equal(fs.readFileSync('value.txt', 'utf8'), 'ok'));\n",
            encoding="utf-8",
        )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "base")
    code = main([
        "run", "--repo", str(tmp_path), "--isolated", "--non-interactive", "--task", "Atualizar resultado",
        "--verify", "node --test target.test.cjs", "--max-retries", "1",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--config", str(tmp_path / "evo.yaml"),
    ])
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    evidence, = state["result"]["preflight_criteria_results"]
    output = capsys.readouterr().out
    assert "Task 1/1" in output
    if missing:
        assert code == 1
        assert evidence["status"] == "INCONCLUSIVE"
        assert evidence["exit_code"] == 1
        assert state["reason"] == "ACCEPTANCE_TEST_NOT_FOUND"
        assert not state.get("attempts")
        assert "Status: Blocked" in output
        assert "The acceptance test file is missing" in output
        assert "target.test.cjs" in output
    else:
        assert code == 0
        assert evidence["status"] == "FAILED"
        assert "Status: Completed" in output
        assert f"Agent summary: {'x' * 999}…" in output
        assert "x" * 1001 not in output
        assert [item["phase"] for item in state["attempts"]] == ["implementation"]
        assert (tmp_path / "value.txt").read_text() == "ok"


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


def test_test_authoring_timeout_reports_cause_to_next_attempt(tmp_path, capsys):
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (repo / "tasks.md").write_text("- [ ] T01 Atualizar resultado\n", encoding="utf-8")
    (repo / "agent.py").write_text(
        "import sys, time\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        f"marker = Path({str(tmp_path / 'feedback')!r})\n"
        "if marker.exists():\n"
        "    marker.write_text(prompt, encoding='utf-8')\n"
        "else:\n"
        "    marker.touch()\n"
        "time.sleep(10)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    assert main([
        "run", "--repo", str(repo), "--isolated", "--no-decompose", "--speckit", "tasks.md", "--max-retries", "2",
        "--timeout", "2", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]) == 1
    assert "atingiu o timeout de 2s na criação do aceite" in (tmp_path / "feedback").read_text(encoding="utf-8")
    assert "TIMEOUT_EXCEEDED" in capsys.readouterr().out
    state_file, = (repo / ".harness/state").glob("*.json")
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert [item["stage_failed"] for item in state["attempts"]] == ["agent_timeout", "agent_timeout"]
    assert [item["agent_exit_code"] for item in state["attempts"]] == [124, 124]


@pytest.mark.parametrize("recovers", [False, True])
def test_acceptance_scope_retry_focuses_test_and_stops_at_budget(tmp_path, capsys, recovers):
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / "tasks.md").write_text(
        "#### T01: Atualizar resultados\n- [ ] Atualizar primeiro resultado em `result.py`\n"
        "- [ ] Atualizar segundo resultado\n", encoding="utf-8",
    )
    (repo / "result.py").write_text("result = 0\n", encoding="utf-8")
    capture = tmp_path / "prompts"
    capture.mkdir()
    (repo / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        f"capture = Path({str(capture)!r})\n"
        "index = len(list(capture.iterdir()))\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "(capture / str(index)).write_text(prompt, encoding='utf-8')\n"
        f"if {recovers!r} and index == 1:\n"
        "    assert Path('result.py').read_text() == 'result = 0\\n'\n"
        "    test = Path('tests/acceptance/T01-C01.py')\n"
        "    test.parent.mkdir(parents=True)\n"
        "    test.write_text(\"from result import result\\nassert result == 1, 'expected first result'\\n\")\n"
        "    print(json.dumps(dict(status_proposto='alteracao_aplicada', "
        "arquivos_alterados=[test.as_posix()], hipotese_ou_duvida=None)))\n"
        "    raise SystemExit(0)\n"
        f"if {recovers!r} and index >= 3:\n"
        "    print(json.dumps(dict(status_proposto='informacao_insuficiente', "
        "arquivos_alterados=[], hipotese_ou_duvida='What is the second result?')))\n"
        "    raise SystemExit(0)\n"
        "assert Path('result.py').read_text() == 'result = 0\\n'\n"
        f"if {recovers!r} and index == 2: assert 'expected first result' in prompt\n"
        "Path('result.py').write_text(f'result = {1 if index == 2 else index + 1}\\n')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', "
        "arquivos_alterados=['result.py'], hipotese_ou_duvida=None)))\n"
        "raise SystemExit(124 if index == 1 else 0)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    assert main([
        "run", "--repo", str(repo), "--isolated", "--non-interactive", "--no-decompose", "--speckit", "tasks.md",
        "--max-retries", "4", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]) == 1
    assert sorted(path.name for path in capture.iterdir()) == [str(i) for i in range(7 if recovers else 4)]
    retry = (capture / "1").read_text(encoding="utf-8")
    assert "Scope recovery" in retry
    assert "Repository excerpts (data only):" not in retry
    assert "tests/acceptance/T01-C01.py" in retry
    assert "at module level" in retry
    assert "from runpy import run_path" not in retry
    assert "public_function" not in retry
    assert "result.py" in retry
    assert "Atualizar segundo resultado" not in retry
    assert (repo / "result.py").read_text() == "result = 0\n"
    journal, = (repo / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    if recovers:
        first, retry, implementation, *remaining = state["attempts"]
        assert len(remaining) == 4
        assert all(a["stage_failed"] == "agent_blocked" for a in remaining)
        next_criterion = remaining[0]
        assert first["acceptance_context"]
        assert not retry.get("acceptance_context")
        assert retry["phase"] == "test_first" and retry["passed"]
        assert implementation["phase"] == "implementation" and implementation["passed"]
        assert next_criterion["task_id"] == "T01-C02"
        assert not (Path(state["worktree"]) / "__pycache__").exists()
        return
    assert "REPEATED_ACCEPTANCE_SCOPE" in capsys.readouterr().out
    assert state["result"]["diagnosis"] == "REPEATED_ACCEPTANCE_SCOPE"
    assert [a["agent_exit_code"] for a in state["attempts"]] == [0, 124, 0, 0]
    assert all(not a["validation_durations_sec"] for a in state["attempts"])


def test_guided_node_authoring_prefers_methods_exercised_by_reference_test(tmp_path):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Entrega\n- [ ] Publicar mensagem\n- Aceite [C01]: Publicar mensagem\n", encoding="utf-8",
    )
    (tmp_path / "unrelated.js").write_text("// Publicar mensagem em outro sistema\n", encoding="utf-8")
    (tmp_path / "queue.js").write_text(
        "class Queue {\n  enqueue(value) {\n    this.value = value;\n  }\n"
        "  flush() {\n    return this.value;\n  }\n}\n", encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/T01.test.js").write_text(
        "import { Queue } from '../queue.js';\n"
        "const queue = new Queue();\nqueue.enqueue('hello');\nqueue.flush();\n", encoding="utf-8",
    )
    (tmp_path / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "assert 'tests/T01.test.js:1 import' in prompt\n"
        "assert 'queue.js:2   enqueue(value)' in prompt\n"
        "assert 'queue.js:5   flush()' in prompt\n"
        "assert 'unrelated.js:1' not in prompt\n"
        "print(json.dumps(dict(status_proposto='informacao_insuficiente', arquivos_alterados=[], "
        "hipotese_ou_duvida='Where should the message be published?')))\n", encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    assert main([
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        "--max-retries", "1", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]) == 1
    journal, = (tmp_path / ".harness/state").glob("*.json")
    attempt, = json.loads(journal.read_text(encoding="utf-8"))["attempts"]
    assert attempt["task_id"] == "T01-C01"
    assert attempt["stage_failed"] == "agent_blocked"
    assert {excerpt["path"] for excerpt in attempt["acceptance_context"]} == {"tests/T01.test.js", "queue.js"}


def test_guided_acceptance_retries_when_agent_delivers_no_test(tmp_path):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Entrega\n- [ ] Publicar valor\n- Aceite [C01]: Entregar valor\n", encoding="utf-8",
    )
    (tmp_path / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "if 'Test-first phase' not in prompt:\n"
        "    path = Path('result.txt')\n"
        "    path.write_text('ready')\n"
        "elif 'No acceptance test was delivered' in prompt:\n"
        "    assert 'Scope recovery' not in prompt\n"
        "    path = Path('tests/acceptance/T01-C01.py')\n"
        "    path.parent.mkdir(parents=True)\n"
        "    path.write_text(\"from pathlib import Path\\nassert Path('result.txt').exists()\\n\")\n"
        "else:\n"
        "    print('Explored the project.')\n"
        "    raise SystemExit(0)\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], "
        "hipotese_ou_duvida=None)))\n", encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    assert main([
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        "--max-retries", "2", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]) == 0
    journal, = (tmp_path / ".harness/state").glob("*.json")
    first, retry, implementation = json.loads(journal.read_text(encoding="utf-8"))["attempts"]
    assert first["stage_failed"] == "acceptance_not_delivered"
    assert not first["validation_durations_sec"]
    assert retry["phase"] == "test_first" and retry["passed"]
    assert "red_check" in retry["validation_durations_sec"]
    assert implementation["phase"] == "implementation" and implementation["passed"]
    assert (tmp_path / "result.txt").read_text() == "ready"


@pytest.mark.parametrize(("first", "recognized"), [("result === 1", True), ("false", False)])
def test_node_authoring_recognizes_multiline_native_assertion(tmp_path, first, recognized):
    test = tmp_path / "tests/T01-C01.test.js"
    test.parent.mkdir()
    test.write_text(
        "test('T01-C01: observes the result', () => {\n"
        "  const result = operation();\n"
        "  assert.ok(\n"
        f"    {first},\n"
        "    'expected a result',\n"
        "  );\n"
        "});\n", encoding="utf-8",
    )
    assert new_test_has_assertion(tmp_path, {"tests/T01-C01.test.js"}, "T01-C01") is recognized


@pytest.mark.parametrize("log_output", [False, True])
def test_guided_red_check_uses_git_tree_without_empty_production_directory(tmp_path, log_output):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Preparar estrutura\n- [ ] Criar diretório\n- Aceite [C01]: Diretório presente\n", encoding="utf-8",
    )
    check = "from pathlib import Path\n"
    if log_output:
        check += "print('Running acceptance')\n"
    check += "assert Path('output').is_dir(), 'output missing\\nCreate the directory'\n"
    (tmp_path / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "directory = Path('output')\n"
        "directory.mkdir(exist_ok=True)\n"
        "if 'Test-first phase' in prompt:\n"
        "    path = Path('tests/acceptance/T01-C01.py')\n"
        "    path.parent.mkdir(parents=True, exist_ok=True)\n"
        f"    path.write_text({check!r})\n"
        "else:\n"
        "    assert 'output missing' in prompt\n"
        "    path = directory / 'README.md'\n"
        "    path.write_text('Output directory')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], "
        "hipotese_ou_duvida=None)))\n", encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    assert main([
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        "--max-retries", "1", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]) == 0
    journal, = (tmp_path / ".harness/state").glob("*.json")
    red, implementation = json.loads(journal.read_text(encoding="utf-8"))["attempts"]
    assert red["phase"] == "test_first" and red["passed"]
    assert "output missing" in red["error_output"]
    assert "red_check" in red["validation_durations_sec"]
    assert implementation["phase"] == "implementation" and implementation["passed"]
    assert (tmp_path / "output/README.md").read_text() == "Output directory"


def test_guided_acceptance_uses_dedicated_qa_command_only_for_authoring(tmp_path):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Entrega\n- [ ] Publicar valor\n- Aceite [C01]: Entregar valor\n", encoding="utf-8",
    )
    (tmp_path / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "role, prompt_file = sys.argv[1:]\n"
        "prompt = Path(prompt_file).read_text(encoding='utf-8')\n"
        "if role == 'qa':\n"
        "    assert 'Test-first phase' in prompt and 'black-box unit tests' in prompt\n"
        "    assert 'Arrange, Act, Assert' in prompt and 'private state' in prompt\n"
        "    path = Path('tests/acceptance/T01-C01.py')\n"
        "    path.parent.mkdir(parents=True)\n"
        "    path.write_text(\"from pathlib import Path\\nassert Path('result.txt').exists(), 'missing result'\\n\")\n"
        "else:\n"
        "    assert 'Implementation phase' in prompt and 'missing result' in prompt\n"
        "    assert 'black-box unit tests' not in prompt\n"
        "    path = Path('result.txt')\n"
        "    path.write_text('ready')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], "
        "hipotese_ou_duvida=None)))\n", encoding="utf-8",
    )
    config = tmp_path / ".harness/config.yaml"
    config.parent.mkdir()
    command = f'"{sys.executable}" agent.py qa "{{prompt_file}}"'
    config.write_text(f"test_agent_cmd: '{command}'\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    assert main([
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        "--max-retries", "1", "--agent-cmd", f'"{sys.executable}" agent.py dev "{{prompt_file}}"',
    ]) == 0
    journal, = (tmp_path / ".harness/state").glob("*.json")
    attempts = json.loads(journal.read_text(encoding="utf-8"))["attempts"]
    assert [(attempt["phase"], attempt["passed"]) for attempt in attempts] == [
        ("test_first", True), ("implementation", True),
    ]


def test_node_authoring_uses_project_test_as_reference(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "T-001.test.js").touch()
    (tests / "T-032.test.js").write_text("export const fixture = 'project-owned';", encoding="utf-8")

    instructions = authoring_instructions(tmp_path, "T-032-C01")
    assert "tests/T-032-C01.test.js" in instructions
    assert "Read tests/T-032.test.js for runner conventions only" in instructions
    assert "project-owned" not in instructions
    assert "import test" not in instructions
    assert 'node --test --test-reporter=tap --test-name-pattern "^T-032-C01:" tests/T-032-C01.test.js' in instructions


@pytest.mark.parametrize("missing_decision", [False, True])
def test_speckit_derives_test_plan_from_unannotated_criterion(tmp_path, capsys, missing_decision):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n__pycache__/\n", encoding="utf-8")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Entregar resultados\n- [ ] Entregar total correto\n"
        "- Aceite [C01]: Total corresponde ao resultado do servidor\n",
        encoding="utf-8",
    )
    (tmp_path / "product.py").write_text("def total(): return 0\n", encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "if 'Test-first phase' in prompt:\n"
        "    assert 'Identify the project entry point' in prompt\n"
        "    assert 'observable result' in prompt\n"
        f"    if {missing_decision!r}:\n"
        "        print(json.dumps(dict(status_proposto='informacao_insuficiente', arquivos_alterados=[], "
        "hipotese_ou_duvida='Qual total o servidor deve expor?')))\n"
        "        raise SystemExit(0)\n"
        "    path = Path('tests/acceptance/T01-C01.py')\n"
        "    path.parent.mkdir(parents=True)\n"
        "    path.write_text('from product import total\\nassert total() == 1\\n')\n"
        "else:\n"
        "    path = Path('product.py')\n"
        "    path.write_text('def total(): return 1\\n')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    args = [
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        "--require-readiness", "--batch-size", "1", "--max-retries", "1",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]
    assert main([*args, "--plan-only"]) == 0
    assert "Total corresponde ao resultado do servidor" in capsys.readouterr().out
    assert not (tmp_path / ".harness/state").exists()

    assert main(args) == int(missing_decision)
    output = capsys.readouterr().out
    assert output.count("Executando agente") == (1 if missing_decision else 2)
    report = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))
    result, = report["results"]
    if missing_decision:
        assert result["status"] == "BLOCKED"
        assert result["criteria_results"][0]["output"] == "Qual total o servidor deve expor?"
        assert "[C01] Qual total o servidor deve expor?" in output
    else:
        assert result["status"] == "PASSED"
        assert result["criteria_results"][0]["status"] == "PASSED"
    assert (tmp_path / "tests/acceptance/T01-C01.py").is_file() is not missing_decision
    checkbox = " " if missing_decision else "x"
    assert (tmp_path / "tasks.md").read_text(encoding="utf-8") == (
        f"#### T01: Entregar resultados\n- [{checkbox}] Entregar total correto\n"
        "- Aceite [C01]: Total corresponde ao resultado do servidor\n"
    )


@pytest.mark.parametrize("exit_style", ["uncaught", "setup-error", "swallowed", "exit-success", "runtime-error"])
def test_native_python_acceptance_imports_module_from_project_root(tmp_path, exit_style):
    (tmp_path / "product.py").write_text("def value(): return 0\n", encoding="utf-8")
    test = tmp_path / "tests/acceptance/T01.py"
    test.parent.mkdir(parents=True)
    assertion = "assert value() == 1, 'product result mismatch'\n"
    handler = {"setup-error": "raise SystemExit(2)", "swallowed": "pass", "exit-success": "raise SystemExit(0)"}
    body = assertion
    if exit_style in handler:
        body = "try:\n    " + assertion + f"except AssertionError:\n    {handler[exit_style]}\n"
    elif exit_style == "runtime-error":
        body = "raise RuntimeError('setup failed')\n"
    test.write_text("from product import value\n" + body, encoding="utf-8")
    runner = Path(__file__).resolve().parents[1] / "adapters/python_acceptance.py"
    result = subprocess.run(
        [sys.executable, "-I", str(runner), str(test)], cwd=tmp_path, capture_output=True, text=True,
        check=False, timeout=10,
    )
    if exit_style == "runtime-error":
        assert result.returncode == 2
        assert "RuntimeError: setup failed" in result.stderr
    elif exit_style != "uncaught":
        assert result.returncode == 2
        assert "Leave the assertion uncaught" in result.stdout
    else:
        assert result.returncode == 1
        assert "AssertionError: product result mismatch" in result.stderr


@pytest.mark.parametrize("mode", ["no-envelope", "no-assertion", "writes-production", "explicit-block"])
def test_native_acceptance_evidence_and_live_scope(tmp_path, capsys, mode):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / "tasks.md").write_text("- [ ] T01 Entregar resultado\n", encoding="utf-8")
    (tmp_path / "value.txt").write_text("old", encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "import json, sys, time\nfrom pathlib import Path\n"
        f"mode = {mode!r}\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "target = Path('value.txt')\n"
        "if 'Test-first phase' in prompt:\n"
        "    test = Path('tests/acceptance/T01.py')\n"
        "    test.parent.mkdir(parents=True, exist_ok=True)\n"
        "    check = 'from pathlib import Path\\nassert Path(\"value.txt\").read_text() == \"new\"\\n'\n"
        "    test.write_text('raise SystemExit(1)\\n' + check if mode == 'no-assertion' else check)\n"
        "    if mode == 'writes-production':\n"
        "        target.write_text('new')\n"
        "        time.sleep(30)\n"
        "    if mode == 'explicit-block':\n"
        "        print(json.dumps(dict(status_proposto='informacao_insuficiente', "
        "arquivos_alterados=[test.as_posix()], hipotese_ou_duvida='Missing project contract')))\n"
        "    else:\n"
        "        print('Test drafted.')\n"
        "else:\n"
        "    target.write_text('new')\n"
        "    print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=['value.txt'], hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    code = main([
        "run", "--repo", str(tmp_path), "--isolated", "--no-decompose", "--speckit", "tasks.md",
        "--timeout", "5", "--max-retries", "1",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ])
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    attempts = state["attempts"]
    assert code == (0 if mode == "no-envelope" else 1)
    if mode == "no-envelope":
        assert [item["phase"] for item in attempts] == ["test_first", "implementation"]
        assert all(item["passed"] for item in attempts)
        assert (tmp_path / "value.txt").read_text() == "new"
    else:
        attempt, = attempts
        assert (tmp_path / "value.txt").read_text() == "old"
        if mode == "writes-production":
            assert attempt["stage_failed"] == "agent_scope"
            assert attempt["agent_exit_code"] == 125
            assert attempt["agent_duration_sec"] < 5
            assert "value.txt" in attempt["error_output"]
            assert state["result"]["diagnosis"] == "ACCEPTANCE_SCOPE_CHANGED"
        elif mode == "no-assertion":
            assert attempt["stage_failed"] == "acceptance"
            assert "No failing assertion ran" in attempt["error_output"]
        else:
            assert attempt["stage_failed"] == "agent_blocked"
            assert not attempt["validation_durations_sec"]
            assert "Missing project contract" in attempt["error_output"]


@pytest.mark.parametrize("change_base", [False, True, "disabled"])
def test_new_isolated_round_recovers_feedback_only_for_matching_base(tmp_path, change_base):
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (repo / "tasks.md").write_text("- [ ] T01 Atualizar resultado\n", encoding="utf-8")
    (repo / "agent.py").write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "test = Path('tests/acceptance/T01.py')\n"
        "assert not test.exists()\n"
        f"marker = Path({str(tmp_path / 'started')!r})\n"
        "if marker.exists():\n"
        "    expected = 'Evidence from the previous isolated run' in prompt\n"
        f"    Path({str(tmp_path / 'feedback')!r}).write_text(str(expected and 'ERR_MODULE_NOT_FOUND' in prompt))\n"
        "else:\n"
        "    marker.touch()\n"
        "test.parent.mkdir(parents=True, exist_ok=True)\n"
        "test.write_text(\"from pathlib import Path\\nassert Path.cwd()\\nprint('ERR_MODULE_NOT_FOUND')\\nraise SystemExit(2)\\n\")\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[test.as_posix()], "
        "resumo_alteracao='Teste', hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    args = [
        "run", "--repo", str(repo), "--isolated", "--no-decompose", "--speckit", "tasks.md", "--max-retries", "1",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]
    assert main(args) == 1
    if change_base == "disabled":
        args.append("--no-reuse-candidate")
        change_base = False
    if change_base:
        _git(repo, "commit", "--allow-empty", "-m", "nova base")
    assert main(args) == 1
    assert (tmp_path / "feedback").read_text() == str(not change_base)
    assert _git(repo, "status", "--porcelain") == ""


@pytest.mark.parametrize(("retries", "configured_limit"), [(1, None), (2, 650)])
def test_speckit_ignores_unbound_preflight_and_preserves_test_on_format_error(tmp_path, capsys, retries, configured_limit):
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
    limit = configured_limit or 500
    if configured_limit is not None:
        (repo / "evo.yaml").write_text(f"max_envelope_text_chars: {limit}\n", encoding="utf-8")
    (repo / "agent.py").write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        f"assert 'abbreviated to {limit} characters' in prompt\n"
        "test = Path('tests/acceptance/T01.py')\n"
        "regression = \"from pathlib import Path\\nassert Path('result.txt').read_text() == 'new'\\n\"\n"
        "if 'Test-first phase' in prompt:\n"
        "    files = [test.as_posix()]\n"
        "    if 'The diff was preserved' in prompt:\n"
        "        assert test.read_text() == regression\n"
        "    else:\n"
        "        test.write_text(regression)\n"
        "        print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=files)))\n"
        "        raise SystemExit(0)\n"
        "else:\n"
        "    assert test.read_text() == regression\n"
        "    files = ['result.txt']\n"
        "    Path(files[0]).write_text('new')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=files,\n"
        "                      hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    result = main([
        "run", "--repo", str(repo), "--isolated", "--no-decompose", "--speckit", "tasks.md",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--max-retries", str(retries),
        *([] if configured_limit is None else ["--config", str(repo / "evo.yaml")]),
    ])
    output = capsys.readouterr().out
    assert "Campos obrigatórios ausentes no envelope: hipotese_ou_duvida." in output
    if retries == 1:
        assert result == 1
        assert "AGENT_FORMAT_ERROR" in output
        worktree, = (repo / ".harness/worktrees").iterdir()
        assert "result.txt" in (worktree / acceptance.relative_to(repo)).read_text()
        assert (repo / "result.txt").read_text() == "old"
    else:
        assert result == 0
        assert (repo / "result.txt").read_text() == "new"
        assert "[x]" in (repo / "tasks.md").read_text()


@pytest.mark.parametrize("initial_test", ["simulation", "assign_result", "missing_operation", "undefined_contract"])
def test_speckit_repairs_acceptance_without_evidence_of_behavior(tmp_path, initial_test, capsys):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n__pycache__/\n", encoding="utf-8")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Atualizar registro\n- [ ] Ativar o registro\n- Aceite [C01]: A operação ativa o registro\n",
        encoding="utf-8",
    )
    (tmp_path / "product.py").write_text("def activate(record): pass\n", encoding="utf-8")
    test_setup = "from product import activate\nrecord = {'active': False}\n"
    invalid_act = {
        "simulation": "def fake_activate(record): record['active'] = True\nfake_activate(record)\n",
        "assign_result": "record['active'] = True\n",
        "missing_operation": "import product\nproduct.missing_activate(record)\n",
        "undefined_contract": "import product\nproduct.missing_activate(record)\n",
    }[initial_test]
    assertion = "assert record['active'] is True\n"
    invalid_test = test_setup + invalid_act + assertion
    functional_test = test_setup + "activate(record)\n" + assertion
    implementation = "def activate(record): record['active'] = True\n"
    (tmp_path / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "if 'Test-first phase' in prompt:\n"
        "    path = Path('tests/acceptance/T01-C01.py')\n"
        "    assert 'Set up only the initial conditions' in prompt\n"
        "    if not path.exists():\n"
        "        path.parent.mkdir(parents=True)\n"
        f"        path.write_text({invalid_test!r}, encoding='utf-8')\n"
        "    else:\n"
        f"        if {initial_test!r} in ('missing_operation', 'undefined_contract'):\n"
        "            assert 'Use an existing project entry point' in prompt\n"
        "            assert 'missing_activate' in prompt and 'informacao_insuficiente' in prompt\n"
        "        else:\n"
        "            assert 'The preserved test passed before implementation' in prompt\n"
        "            assert 'actual project entry point' in prompt\n"
        "            assert 'Remove direct assignments to the expected result' in prompt\n"
        "        assert path.as_posix() in prompt\n"
        f"        assert path.read_text(encoding='utf-8') == {invalid_test!r}\n"
        f"        if {initial_test!r} == 'undefined_contract':\n"
        "            print(json.dumps(dict(status_proposto='informacao_insuficiente', "
        "arquivos_alterados=[path.as_posix()], hipotese_ou_duvida='Qual entrada ativa o registro?')))\n"
        "            raise SystemExit(0)\n"
        f"        path.write_text({functional_test!r}, encoding='utf-8')\n"
        "        print(json.dumps({'tool_result': 'edited test'}))\n"
        "        raise SystemExit(0)\n"
        "else:\n"
        "    path = Path('product.py')\n"
        f"    path.write_text({implementation!r}, encoding='utf-8')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], "
        "hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")

    exit_code = main([
        "run", "--repo", str(tmp_path), "--isolated", "--no-decompose", "--speckit", "tasks.md", "--max-retries", "2",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ])
    report = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))
    result, = report["results"]
    output = capsys.readouterr().out
    milestones = [
        "Atividade [T01-C01] | Criando aceite | Executando agente",
        "Atividade [T01-C01] | Verificando o teste de aceite antes da implementação",
        "Atividade [T01-C01] | Revisando aceite preservado | Executando agente",
    ]
    if initial_test != "undefined_contract":
        milestones.extend((
            "Atividade [T01-C01] | Implementando | Executando agente",
            "Atividade [T01-C01] | Validando (acceptance:C01)",
            "Atividade [T01] | Integrando no checkout principal",
            "Atividade [T01] | Atualizando a fonte de tarefas",
        ))
    positions = [output.index(milestone) for milestone in milestones]
    assert positions == sorted(positions)
    if initial_test == "undefined_contract":
        assert exit_code == 1
        assert [(a["phase"], a["stage_failed"]) for a in result["attempts"]] == [
            ("test_first", "acceptance"), ("test_first", "agent_blocked"),
        ]
        assert result["criteria_results"][0]["output"] == "Qual entrada ativa o registro?"
        assert "[ ]" in (tmp_path / "tasks.md").read_text(encoding="utf-8")
        assert not (tmp_path / "tests/acceptance/T01-C01.py").exists()
        return

    assert exit_code == 0
    assert [(a["phase"], a["stage_failed"], a["passed"]) for a in result["attempts"]] == [
        ("test_first", "acceptance", False), ("test_first", "", True), ("implementation", "", True),
    ]
    assert (tmp_path / "tests/acceptance/T01-C01.py").read_text(encoding="utf-8") == functional_test


@pytest.mark.parametrize("decision", [
    "direct", "ready", "missing_contract", "invalid_reference", "recover_reference", "repeat_reference", "writes",
])
def test_speckit_investigation_controls_handoff_to_acceptance(tmp_path, decision):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n__pycache__/\n", encoding="utf-8")
    tasks = "#### T01: Atualizar total\n- [ ] Atualizar total\n- Aceite [C01]: A consulta devolve 1 (FR-001)\n"
    (tmp_path / "tasks.md").write_text(tasks, encoding="utf-8")
    (tmp_path / "spec.md").write_text("- **FR-001**: A consulta devolve o total publicado.\n", encoding="utf-8")
    (tmp_path / "product.py").write_text("def total(): return 0\n", encoding="utf-8")
    (tmp_path / "client.py").write_text("def request_total(): return 'get-current'\n", encoding="utf-8")
    (tmp_path / "gateway.py").write_text("ROUTE = 'get-current'\n", encoding="utf-8")
    plan = {
        "status": "missing_contract" if decision == "missing_contract" else "ready",
        "references": [{"path": "product.py", "line": 999 if decision == "invalid_reference" else 1}],
        "entry_point": "total()",
        "expected_effect": "returns the published total",
        "missing_contract": "Qual operação publica o total?",
    }
    (tmp_path / ".agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "if 'Read-only acceptance investigation' in prompt:\n"
        f"    assert {decision!r} != 'direct'\n"
        "    assert 'A consulta devolve o total publicado' in prompt\n"
        "    assert 'client.py:1' in prompt and 'def request_total()' in prompt\n"
        "    assert 'gateway.py:1' in prompt and \"ROUTE = 'get-current'\" in prompt\n"
        f"    if {decision!r} == 'writes': Path('leak.txt').touch()\n"
        f"    plan = {plan!r}\n"
        f"    if {decision!r} in ('recover_reference', 'repeat_reference'):\n"
        "        if '\\nPrevious investigation rejected:' in prompt:\n"
        "            assert 'invented/entry.py:27' in prompt and '- product.py' in prompt\n"
        f"            if {decision!r} == 'repeat_reference':\n"
        "                plan['references'] = [{'path': 'invented/entry.py', 'line': 27}]\n"
        "        else:\n"
        "            plan['references'] = [{'path': 'invented/entry.py', 'line': 27}]\n"
        "    print(json.dumps(plan))\n"
        "    raise SystemExit(0)\n"
        f"if {decision!r} != 'direct':\n"
        "    assert 'Investigated entry point: total()' in prompt\n"
        "    assert 'Investigated observable effect: returns the published total' in prompt\n"
        "    assert 'product.py:1 def total(): return 0' in prompt\n"
        "if 'Test-first phase' in prompt:\n"
        f"    if {decision!r} == 'direct':\n"
        "        assert 'client.py:1 def request_total()' in prompt\n"
        "        assert \"gateway.py:1 ROUTE = 'get-current'\" in prompt\n"
        "    path = Path('tests/acceptance/T01-C01.py')\n"
        "    path.parent.mkdir(parents=True)\n"
        "    path.write_text('from product import total\\nassert total() == 1\\n')\n"
        "else:\n"
        "    path = Path('product.py')\n"
        "    path.write_text('def total(): return 1\\n')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], "
        "hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    code = main([
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        *([] if decision == "direct" else ["--investigate-acceptance"]), "--max-retries",
        "3" if decision in ("recover_reference", "repeat_reference", "missing_contract", "writes") else "1",
        "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"',
    ])
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    phases = [a["phase"] for a in state["attempts"]]
    if decision == "direct":
        assert code == 0 and phases == ["test_first", "implementation"]
        assert {"client.py", "gateway.py"} <= {
            snippet["path"] for snippet in state["attempts"][0]["acceptance_context"]
        }
        assert "red_check" in state["attempts"][0]["validation_durations_sec"]
        assert state["result"]["criteria_results"][0]["status"] == "PASSED"
        return
    contexts = [a["investigation_context"] for a in state["attempts"] if a["phase"] == "acceptance_investigation"]
    assert {"client.py", "gateway.py"} <= {snippet["path"] for snippet in contexts[0]}
    assert all(context == contexts[0] for context in contexts)
    if decision in ("ready", "recover_reference"):
        assert code == 0
        n = 2 if decision == "recover_reference" else 1
        assert phases == ["acceptance_investigation"] * n + ["test_first", "implementation"]
        assert state["attempts"][n - 1]["investigation"]["references"][0]["excerpt"] == "def total(): return 0"
        if n == 2:
            assert "invented/entry.py:27" in state["attempts"][0]["error_output"]
        assert state["result"]["criteria_results"][0]["status"] == "PASSED"
        return
    assert code == 1 and phases == ["acceptance_investigation"] * (3 if decision == "repeat_reference" else 1)
    assert (tmp_path / "tasks.md").read_text(encoding="utf-8") == tasks
    assert not (Path(state["worktree"]) / "leak.txt").exists()
    assert state["reason"] == {
        "missing_contract": "INVESTIGATION_MISSING_CONTRACT",
        "invalid_reference": "INVESTIGATION_FORMAT",
        "repeat_reference": "INVESTIGATION_FORMAT",
        "writes": "INVESTIGATION_SCOPE",
    }[decision]
    if decision == "missing_contract":
        assert state["result"]["criteria_results"][0]["output"] == "Qual operação publica o total?"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js indisponível")
@pytest.mark.parametrize("unconditional", [True, False])
def test_isolated_repairs_acceptance_with_terminal_failure(tmp_path, unconditional):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (tmp_path / "package.json").write_text('{"type":"module"}\n', encoding="utf-8")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Atualizar total\n- [ ] Atualizar total\n- Aceite [C01]: A consulta devolve 1\n",
        encoding="utf-8",
    )
    product = tmp_path / "product.js"
    product.write_text("export function total() { return 0; }\n", encoding="utf-8")
    header = (
        "import { describe, test } from 'node:test';\n"
        "import assert from 'node:assert/strict';\n"
        "import { total } from '../product.js';\n"
        "describe('Group', () => {\n"
        "  test('T01-C01: total', () => {\n"
    )
    valid = header + (
        "    assert.equal(typeof total(), 'number');\n"
        "    if (total() !== 1) {\n      assert.fail('wrong total');\n    }\n  });\n});\n"
    )
    invalid = header + (
        "    assert.equal(total(), 1);\n"
        "    assert.fail(\n"
        "      'Fails after the behavior is fixed'\n"
        "    );\n"
        "  });\n});\n"
    )
    (tmp_path / ".agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "if 'Test-first phase' in prompt:\n"
        "    path = Path('tests/T01-C01.test.js')\n"
        "    if path.exists():\n"
        "        assert 'unconditional failure' in prompt and 'T01-C01.test.js' in prompt\n"
        f"        path.write_text({valid!r}, encoding='utf-8')\n"
        "    else:\n"
        "        path.parent.mkdir()\n"
        f"        path.write_text({(invalid if unconditional else valid)!r}, encoding='utf-8')\n"
        "else:\n"
        "    path = Path('product.js')\n"
        "    path.write_text('export function total() { return 1; }\\n', encoding='utf-8')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], "
        "hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    assert main([
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        "--max-retries", "2", "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"',
    ]) == 0
    result, = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))["results"]
    attempts = [(item["phase"], item["passed"]) for item in result["attempts"]]
    assert attempts == ([("test_first", False)] if unconditional else []) + [
        ("test_first", True), ("implementation", True),
    ]
    assert result["attempts"][-2]["red_check_outcome"] == "BEHAVIOR_FAILURE"
    if unconditional:
        assert result["attempts"][0]["red_check_outcome"] == "INVALID_TEST"
        assert "tests/T01-C01.test.js:7" in result["attempts"][0]["error_output"]
    assert (tmp_path / "tests/T01-C01.test.js").read_text(encoding="utf-8") == valid


@pytest.mark.parametrize(("source", "lines"), [
    ("assert value == 1\nassert False\n", [2]),
    ("def test_value():\n    assert value == 1\n    assert False\n", [3]),
    ("def test_value():\n    if value == 1:\n        return\n    assert False\n", []),
    ("if value != 1:\n    assert False\n", []),
])
def test_python_terminal_failure_does_not_treat_conditional_failure_as_unconditional(tmp_path, source, lines):
    name = "tests/acceptance/T01.py"
    path = tmp_path / name
    path.parent.mkdir(parents=True)
    path.write_text(source, encoding="utf-8")
    assert terminal_acceptance_failures(tmp_path, {name}, "T01") == [f"{name}:{line}" for line in lines]


@pytest.mark.parametrize("outcome", ["repair", "timeout_repair", "same_failure", "scope_violation", "omitted", "extra"])
def test_isolated_implementation_retries_from_valid_partial_diff(tmp_path, outcome):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    test = tmp_path / "tests/accept.py"
    test.parent.mkdir()
    check = (
        "from pathlib import Path\n"
        "assert Path('first.txt').is_file(), 'first result missing'\n"
        "assert Path('second.txt').is_file(), 'second result missing'\n"
    )
    test.write_text(check, encoding="utf-8")
    (tmp_path / ".agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "first = Path('first.txt')\n"
        "files = ['first.txt']\n"
        "if not first.exists():\n"
        "    assert 'first result missing' in prompt\n"
        "    first.write_text('preserved')\n"
        f"    if {outcome!r} == 'timeout_repair': raise SystemExit(124)\n"
        "else:\n"
        "    assert first.read_text() == 'preserved'\n"
        "    assert 'Continue from the preserved implementation' in prompt\n"
        "    assert 'second result missing' in prompt\n"
        f"    if {outcome!r} in ('repair', 'timeout_repair'):\n"
        "        Path('second.txt').write_text('done')\n"
        "        files.append('second.txt')\n"
        f"    if {outcome!r} in ('omitted', 'extra'):\n"
        "        Path('second.txt').write_text('done')\n"
        "        files = ['second.txt']\n"
        f"        if {outcome!r} == 'extra': files.append('unknown.txt')\n"
        f"    if {outcome!r} == 'scope_violation':\n"
        "        Path('tests/accept.py').write_text('assert True')\n"
        "        files.append('tests/accept.py')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=files, "
        "hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    repaired = outcome in ("repair", "timeout_repair", "omitted")
    code = main([
        "run", "--repo", str(tmp_path), "--task", "Produce two results", "--isolated", "--non-interactive",
        "--verify", f'"{sys.executable}" tests/accept.py', "--max-retries",
        "3" if outcome == "same_failure" else "2",
        "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"',
    ])
    assert code == (0 if repaired else 1)
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    attempts = state["attempts"]
    assert len(attempts) == (3 if outcome == "same_failure" else 2)
    if outcome == "omitted":
        assert attempts[1]["reconciled_paths"] == ["first.txt"]
    assert attempts[0]["stage_failed"] == "acceptance"
    assert attempts[0]["agent_exit_code"] == (124 if outcome == "timeout_repair" else 0)
    assert attempts[1]["stage_failed"] == ("" if repaired else "agent_scope" if outcome in ("scope_violation", "extra") else "acceptance")
    assert state["transition"] == ("completed" if repaired else "partial")
    candidate = tmp_path if repaired else Path(state["worktree"])
    assert (candidate / "first.txt").read_text() == "preserved"
    assert (candidate / "tests/accept.py").read_text(encoding="utf-8") == check
    assert (tmp_path / "second.txt").exists() is repaired


@pytest.mark.parametrize("regress", [False, True, "reviewed"])
def test_guided_criterion_repairs_project_regression_before_next_criterion(tmp_path, regress):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (tmp_path / "tasks.md").write_text(
        "#### T01: Produce results\n- [ ] First result\n- Aceite [C01]: First exists\n"
        "- [ ] Second result\n- Aceite [C02]: Second exists\n", encoding="utf-8",
    )
    (tmp_path / "existing.txt").write_text("working", encoding="utf-8")
    (tmp_path / "verify.py").write_text(
        "from pathlib import Path\n"
        "assert Path('existing.txt').read_text() == 'working', 'existing behavior regressed'\n",
        encoding="utf-8",
    )
    (tmp_path / ".agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "first, second, existing = map(Path, ('first.txt', 'second.txt', 'existing.txt'))\n"
        "if 'Test-first phase' in prompt:\n"
        "    criterion = 'C02' if 'T01-C02' in prompt else 'C01'\n"
        "    result = second if criterion == 'C02' else first\n"
        "    if result == second: assert existing.read_text() == 'working'\n"
        "    test = Path(f'tests/acceptance/T01-{criterion}.py')\n"
        "    test.parent.mkdir(parents=True, exist_ok=True)\n"
        "    test.write_text(f'from pathlib import Path\\nassert Path({str(result)!r}).exists()\\n')\n"
        "    files = [test.as_posix()]\n"
        "elif not first.exists():\n"
        "    first.write_text('preserved')\n"
        "    existing.write_text('broken')\n"
        "    files = ['first.txt', 'existing.txt']\n"
        f"elif {bool(regress)} and not Path('.harness/once').exists():\n"
        "    Path('.harness').mkdir(exist_ok=True)\n"
        "    Path('.harness/once').touch()\n"
        "    first.unlink()\n"
        "    files = ['existing.txt']\n"
        "elif existing.read_text() == 'broken':\n"
        "    assert 'Continue from the preserved implementation' in prompt\n"
        "    assert 'existing behavior regressed' in prompt\n"
        "    assert first.read_text() == 'preserved'\n"
        "    existing.write_text('working')\n"
        "    files = ['first.txt']\n"
        "else:\n"
        "    second.write_text('done')\n"
        "    files = ['second.txt']\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=files, "
        "hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    assert main([
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        "--max-retries", "2", "--verify-suite", f'"{sys.executable}" verify.py',
        "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"',
    ]) == int(bool(regress))
    if regress:
        journal, = (tmp_path / ".harness/state").glob("*.json")
        before = json.loads(journal.read_text(encoding="utf-8"))
        assert before["attempts"][-1]["stage_failed"] == "acceptance"
        assert before["checkpoint"] == before["attempts"][1]["tree"]
        if regress == "reviewed":
            # Simula a evidência do runner após a revisão do teste pelo QA.
            before["attempts"][1].update(phase="revalidation", agent_called=False, acceptance_review=True)
            journal.write_text(json.dumps(before), encoding="utf-8")
        assert main(["run", "--repo", str(tmp_path), "--resume", journal.stem, "--continue-implementation"]) == 0
    journal, = (tmp_path / ".harness/state").glob("*.json")
    attempts = json.loads(journal.read_text(encoding="utf-8"))["attempts"]
    assert [(item["task_id"], item["phase"], item["stage_failed"]) for item in attempts] == [
        ("T01-C01", "test_first", ""),
        ("T01-C01", "revalidation" if regress == "reviewed" else "implementation", "verify_suite"),
        *([("T01-C01", "implementation", "acceptance")] if regress else []),
        ("T01-C01", "implementation", ""),
        ("T01-C02", "test_first", ""),
        ("T01-C02", "implementation", ""),
    ]
    assert attempts[1]["criteria_results"][0]["status"] == "PASSED"
    assert (tmp_path / "second.txt").read_text(encoding="utf-8") == "done"


@pytest.mark.parametrize("outcome", ["publish", "next_pending", "changed_tree", "budget"])
def test_resume_guided_implementation_after_original_checkout_changed(tmp_path, outcome):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    tasks = "#### T01: Atualizar resultados\n- [ ] Atualizar primeiro resultado\n- Aceite [C01]: Entregar os dois arquivos\n"
    if outcome == "next_pending":
        tasks += "- [ ] Atualizar segundo resultado\n- Aceite [C02]: Comunicar o resultado\n"
    (tmp_path / "tasks.md").write_text(tasks, encoding="utf-8")
    (tmp_path / ".agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "if 'Test-first phase' in prompt:\n"
        "    if '[C02]' in prompt or 'T01-C02' in prompt:\n"
        "        print(json.dumps(dict(status_proposto='informacao_insuficiente', arquivos_alterados=[], "
        "hipotese_ou_duvida='Qual canal?')))\n"
        "        raise SystemExit(0)\n"
        "    path = Path('tests/acceptance/T01-C01.py')\n"
        "    assert not path.exists()\n"
        "    path.parent.mkdir(parents=True)\n"
        "    path.write_text(\"from pathlib import Path\\nassert Path('first').exists()\\n"
        "assert Path('second').exists(), 'second is missing'\\n\")\n"
        "elif not Path('first').exists():\n"
        "    path = Path('first')\n"
        "    path.write_text('preserved')\n"
        "else:\n"
        "    assert 'Continue from the preserved implementation' in prompt\n"
        "    assert 'second is missing' in prompt\n"
        "    root = Path.cwd().parents[2]\n"
        "    marker = root / '.harness' / 'checkout-interrupted'\n"
        "    if not marker.exists():\n"
        "        marker.touch()\n"
        "        (root / 'outside.txt').touch()\n"
        "        raise SystemExit(0)\n"
        "    path = Path('second')\n"
        "    path.write_text('completed')\n"
        "files = ['first', 'second'] if path.name == 'second' else [path.as_posix()]\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=files, "
        "hipotese_ou_duvida=None)))\n",
        encoding="utf-8",
    )
    if outcome == "budget":
        script = tmp_path / ".agent.py"
        script.write_text(script.read_text().replace("path.write_text('preserved')",
                          "path.write_text('preserved'); import time; time.sleep(2)"))
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    assert main([
        "run", "--repo", str(tmp_path), "--no-decompose", "--speckit", "tasks.md", "--isolated", "--non-interactive",
        *(["--active-limit", "2"] if outcome == "budget" else []),
        "--max-retries", "2", "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"',
    ]) == 1
    journal, = (tmp_path / ".harness/state").glob("*.json")
    before = json.loads(journal.read_text(encoding="utf-8"))
    tree = Path(before["worktree"])
    if outcome == "budget":
        assert before["result"]["diagnosis"] == "ACTIVE_LIMIT"
        assert [a["phase"] for a in before["attempts"]] == ["test_first","implementation"]
        (tmp_path / ".harness/checkout-interrupted").touch()
    else:
        assert before["result"]["diagnosis"] == "ORIGINAL_CHECKOUT_CHANGED"
        assert [item["phase"] for item in before["attempts"]] == ["test_first", "implementation", "implementation"]
        (tmp_path / "outside.txt").unlink()
    if outcome == "changed_tree":
        (tree / "first").write_text("changed")

    assert main(["run", "--repo", str(tmp_path), "--resume", journal.stem, *([] if outcome == "budget" else ["--continue-implementation"])]) == (
        0 if outcome in ("publish", "budget") else 1
    )
    after = json.loads(journal.read_text(encoding="utf-8"))
    if outcome == "changed_tree":
        assert after == before
        assert not (tree / "second").exists()
        return
    resumed = after["attempts"][len(before["attempts"]):]
    assert resumed[0]["phase"] == "implementation" and resumed[0]["passed"]
    assert resumed[0]["attempt"] == len(before["attempts"]) + 1
    if outcome == "next_pending":
        assert (tmp_path / "tasks.md").read_text(encoding="utf-8") == tasks
        assert not (tmp_path / "second").exists()
        assert (tree / "second").read_text() == "completed"
        assert [(item["criterion_id"], item["status"]) for item in after["result"]["criteria_results"]] == [
            ("C01", "PASSED"), ("C02", "INCONCLUSIVE"),
        ]
    else:
        assert (tmp_path / "first").read_text() == "preserved"
        assert (tmp_path / "second").read_text() == "completed"
        assert (tmp_path / "tasks.md").read_text(encoding="utf-8") == tasks.replace("[ ]", "[x]")

    if outcome == "budget":
        assert after["budget_start"] == 2
        assert sum(a["phase"] == "test_first" for a in after["attempts"]) == 1
        head = _git(tmp_path, "rev-parse", "HEAD")
        assert main(["run", "--repo", str(tmp_path), "--resume", journal.stem]) == 0
        assert _git(tmp_path, "rev-parse", "HEAD") == head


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


@pytest.mark.parametrize("mode", ["success", "invalid", "scope", "resume", "regression", "after_test", "between", "after_second"])
def test_planned_units_preserve_source_and_require_all_acceptances(tmp_path, mode, monkeypatch):
    from adapters.runner import AgentRunner
    pause = {"after_test": 2, "between": 3, "after_second": 4}.get(mode)
    calls = []
    original = AgentRunner.run

    def timed(self, prompt):
        calls.append(prompt)
        result = original(self, prompt)
        result.duration_sec = 120 if len(calls) == pause else 0
        return result

    if pause:
        monkeypatch.setattr(AgentRunner, "run", timed)
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    source = "- [ ] T001 Entregar resultados: publicar alfa, publicar beta\n"
    (tmp_path / "tasks.md").write_text(source, encoding="utf-8")
    (tmp_path / ".agent.py").write_text(
        f"mode = {mode!r}\n" + r"""
import json, sys
from pathlib import Path
prompt = Path(sys.argv[1]).read_text(encoding="utf-8")
if "Task decomposition" in prompt:
    if mode == "scope":
        Path("unexpected").touch()
    print(json.dumps({"shared":[1], "units":[[2],[2 if mode == "invalid" else 3]]}))
    sys.exit()
key = "alfa" if "T001-C01" in prompt else "beta"
if key == "alfa":
    assert "publicar beta" not in prompt
else:
    assert Path("alfa").exists()
if "Test-first phase" in prompt:
    path = Path("tests/acceptance/T001-" + ("C01" if key == "alfa" else "C02") + ".py")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"from pathlib import Path\nassert Path('{key}').exists(), 'missing {key}'\n")
else:
    path = Path(key)
    if mode == "resume" and key == "beta" and not Path("partial").exists():
        path = Path("partial")
    path.touch()
files = [path.as_posix()]
if path.name == "beta" and mode == "resume":
    files.append("partial")
if path.name == "beta" and mode == "regression":
    Path("alfa").unlink()
    files.append("alfa")
print(json.dumps(dict(status_proposto="alteracao_aplicada", arquivos_alterados=files, hipotese_ou_duvida=None)))
""", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    code = main(["run", "--repo", str(tmp_path), *(["--active-limit", "90"] if pause else []), "--isolated", "--speckit", "tasks.md",
                 "--non-interactive", "--max-retries", "1",
                 "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"'])
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    if pause:
        assert code == 1 and state["reason"] == "ACTIVE_LIMIT"
        assert len(calls) == pause
        assert (tmp_path / "tasks.md").read_text() == source
        resume = ["run", "--repo", str(tmp_path), "--resume", journal.stem]
        code = main(resume)
        assert code == 0 and main(resume) == 0
        assert len(calls) == 5
        state = json.loads(journal.read_text(encoding="utf-8"))
        checks = [a for a in state["attempts"] if a["phase"] == "revalidation"]
        assert len(checks) == (2 if pause == 4 else 1)
        assert all(not a["agent_called"] for a in checks)
    if mode in ("invalid", "scope"):
        assert code == 1
        assert state["attempts"][0]["stage_failed"] == ("planning_scope" if mode == "scope" else "planning_format")
        assert not (Path(state["worktree"]) / "unexpected").exists()
        assert (tmp_path / "tasks.md").read_text() == source
        return
    assert [a["phase"] for a in state["attempts"] if a["agent_called"]] == ["planning", "test_first", "implementation", "test_first", "implementation"]
    assert [step["obligations"] for step in state["execution_plan"]] == [["C01"], ["C02"]]
    if mode == "regression":
        assert code == 1 and not (tmp_path / "beta").exists()
        assert {e["criterion_id"]: e["status"] for e in state["attempts"][-1]["criteria_results"]} == {
            "C01": "FAILED", "C02": "PASSED",
        }
        return
    if mode == "resume":
        assert code == 1 and not (tmp_path / "alfa").exists()
        code = main(["run", "--repo", str(tmp_path), "--resume", journal.stem, "--continue-implementation"])
    assert code == 0
    assert (tmp_path / "alfa").exists() and (tmp_path / "beta").exists()
    assert (tmp_path / "tasks.md").read_text() == source.replace("[ ]", "[x]")


@pytest.mark.parametrize("classified", [False, True])
def test_short_task_retries_planning_then_keeps_original_acceptance(tmp_path, classified):
    plan = {"atomic": True}
    rejected = {}
    if classified:
        item = dict(row=1, name="Somar", target=None, kind="value", availability="unknown")
        plan["deliveries"] = [item]
        rejected = {"atomic": True, "deliveries": [dict(item, kind="invalid")]}
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / ".agent.py").write_text(
        "from pathlib import Path\nimport sys\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "assert 'Task decomposition' in prompt\n"
        f"print({json.dumps(plan)!r} if 'Previous plan rejected' in prompt else {json.dumps(rejected)!r})\n",
        encoding="utf-8",
    )
    (tmp_path / "verify.py").write_text("assert 2 + 2 == 4\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    code = main(["run", "--repo", str(tmp_path), "--isolated", "--task", "Somar", "--tdd",
                 "--verify", f'"{sys.executable}" verify.py', "--max-retries", "2",
                 "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"'])
    assert code == 0
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    assert state["decomposition"] == plan
    assert [(a["phase"], a["passed"]) for a in state["attempts"]] == [("planning", False), ("planning", True)]
    assert state["result"]["criteria_results"][0]["status"] == "PASSED"


@pytest.mark.parametrize("case", ["missing", "retry", "empty", "repair", "scope", "blocked", "exit_error"])
def test_isolated_format_recovery_respects_yaml_and_requires_valid_evidence(tmp_path, case):
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / ".harness").mkdir()
    limit = 4 if case in ("retry", "empty") else 2 if case == "repair" else 1
    (repo / ".harness/config.yaml").write_text(f"max_retries: {limit}\n", encoding="utf-8")
    (repo / ".gitignore").write_text(".harness/\n")
    (repo / "result").write_text("old")
    (repo / "tests").mkdir()
    (repo / "tests/check.py").write_text(
        "from pathlib import Path\nassert Path('result').read_text() == 'new', 'wrong result'\n"
    )
    (repo / "agent.py").write_text(f"case = {case!r}\ncount = {str(tmp_path / 'calls')!r}\n" + r"""
from pathlib import Path
import sys, json
log = Path(count)
log.write_text((log.read_text() if log.exists() else '') + 'x')
n = len(log.read_text())
if case == 'empty' and n < 4:
    print('no response')
    sys.exit()
if case == 'repair' and n == 2:
    assert Path('result').read_text() == 'partial'
    assert 'wrong result' in Path(sys.argv[1]).read_text(encoding='utf-8')
Path('result').write_text('partial' if case == 'repair' and n == 1 else 'new')
if case == 'scope':
    Path('tests/check.py').write_text('assert True')
if case == 'blocked':
    print(json.dumps(dict(status_proposto='informacao_insuficiente', arquivos_alterados=['result'], hipotese_ou_duvida='Which value?')))
elif case == 'retry' and n < 4:
    print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=['result'])))
elif case in ('retry', 'empty'):
    print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=['result'], hipotese_ou_duvida=None)))
else:
    print('not JSON')
sys.exit(2 if case == 'exit_error' else 0)
""", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base")

    code = main(["run", "--repo", str(repo), "--isolated", "--task", "Atualizar resultado",
                 "--verify", f'"{sys.executable}" tests/check.py',
                 "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"'])

    journal, = (repo / ".harness/state").glob("*.json")
    attempts = json.loads(journal.read_text(encoding="utf-8"))["attempts"]
    assert len(attempts) == limit
    if case in ("scope", "blocked", "exit_error"):
        assert code == 1 and (repo / "result").read_text() == "old"
        assert attempts[0]["stage_failed"] == {"scope":"agent_scope", "blocked":"agent_blocked", "exit_error":"agent_format"}[case]
        return
    assert code == 0 and (repo / "result").read_text() == "new"
    assert attempts[-1]["criteria_results"][0]["status"] == "PASSED"
    if case == "repair":
        assert attempts[0]["stage_failed"] == "acceptance"
    if case in ("missing", "repair"):
        assert attempts[-1]["validated_without_envelope"]


@pytest.mark.parametrize("files,lines", [(2, 5), (1, 6), (1, 5)])
def test_diff_limit_shows_full_counts_on_test_first_block(tmp_path, capsys, files, lines):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / "tasks.md").write_text("- [ ] T01 Atualizar o resultado\n", encoding="utf8")
    (tmp_path / "evo.yaml").write_text(
        f"max_changed_files: {files}\nmax_changed_lines: {lines}\n", encoding="utf8")
    (tmp_path / "agent.py").write_text(
        "from pathlib import Path\nimport json\n"
        "paths = ['tests/T01.py', 'tests/extra.py']\n"
        "Path('tests').mkdir(exist_ok=True)\n"
        "for path in paths: Path(path).write_text('assert False\\n' * 3)\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=paths, "
        "hipotese_ou_duvida=None)))\n", encoding="utf8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")

    result = main(["run", "--repo", str(tmp_path), "--speckit", "tasks.md", "--isolated",
                   "--no-decompose", "--non-interactive", "--config", str(tmp_path / "evo.yaml"), "--max-retries", "3",
                   "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"'])

    assert result == 1
    output = capsys.readouterr().out
    log = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf8"))["results"][0]
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf8"))
    assert log["diagnosis"] == state["reason"] == "DIFF_LIMIT_EXCEEDED"
    assert sum(a["agent_called"] for a in log["attempts"]) == 3
    expected = {"files": 2, "max_files": files, "lines": 6, "max_lines": lines}
    assert log["attempts"][-1]["stage_failed"] == "diff_limit"
    assert log["attempts"][-1]["task_id"] == "T01"
    assert not log["attempts"][-1]["agent_called"]
    assert "DIFF_LIMIT_EXCEEDED" in output
    assert "tests/extra.py" not in log["attempts"][0]["diff"]
    for attempt in (log["attempts"][0], log["attempts"][-1], state["attempts"][0]):
        assert attempt["diff_limit"] == expected
        for value in ("test_first", f"2/{files}", f"6/{lines}"):
            assert value in attempt["error_output"] and value in output
    assert not (tmp_path / "tests").exists()


@pytest.mark.parametrize("violation,budget", [
    ("oversize", 3), ("shadow", 3), ("production", 3), ("shadow", 2),
])
def test_qa_restores_scope_before_retry_and_validates_real_change(tmp_path, violation, budget):
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Evo Test")
    (repo / "tasks.md").write_text("- [ ] T01 Atualizar \x60result.py\x60\n", encoding="utf8")
    (repo / "result.py").write_text("result = 0\n", encoding="utf8")
    (repo / "evo.yaml").write_text("max_changed_lines: 4\n", encoding="utf8")
    (repo / "agent.py").write_text(
        f"kind = {violation!r}\n"
        f"capture = {str(tmp_path)!r}\n" + r"""
from pathlib import Path
import json, sys
prompt = Path(sys.argv[1]).read_text(encoding='utf8')
test = Path('tests/acceptance/T01.py')
product = Path('result.py')
helper = test.with_name('result.py')
assert product.read_text() == 'result = 0\n'
if 'Test-first phase' in prompt:
    n = len(list(Path(capture).glob('prompt-*')))
    (Path(capture)/f'prompt-{n}').write_text(prompt, encoding='utf8')
    assert not test.exists() and not helper.exists()
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text("from result import result\nassert result == 1, 'real behavior'\n")
    paths = [test]
    if n < 2:
        if kind == 'production':
            product.write_text('result = 1\n')
            paths.append(product)
        elif kind == 'oversize':
            test.write_text('assert False\n' * 5)
        else:
            helper.write_text('result = 1\n')
            paths.append(helper)
else:
    assert 'real behavior' in prompt and not helper.exists()
    product.write_text('result = 1\n')
    paths = [product]
print(json.dumps(dict(status_proposto='alteracao_aplicada',
                      arquivos_alterados=[p.as_posix() for p in paths], hipotese_ou_duvida=None)))
""", encoding="utf8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base")

    code = main(["run", "--repo", str(repo), "--no-decompose", "--speckit", "tasks.md", "--isolated",
                 "--non-interactive", "--config", str(repo / "evo.yaml"), "--max-retries", str(budget),
                 "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"'])

    result = json.loads((repo / ".harness/run_log.json").read_text(encoding="utf8"))["results"][0]
    if budget == 2:
        assert code == 1 and result["diagnosis"] == "ACCEPTANCE_PRODUCT_COPY"
        assert len(result["attempts"]) == budget
        for attempt in result["attempts"]:
            assert attempt["phase"] == "test_first" and not attempt["validation_durations_sec"]
            assert attempt["stage_failed"] == "acceptance_product_copy"
        assert not (repo / "tests").exists()
        assert _git(repo, "show", "HEAD:result.py") == "result = 0"
        return
    assert code == 0
    first, second, test, implementation = [a for a in result["attempts"] if a["agent_called"]]
    assert [a["phase_attempt"] for a in (first, second, test)] == [1, 2, 3]
    for n, attempt in enumerate((first, second), 1):
        assert not attempt["passed"] and not attempt["validation_durations_sec"]
        assert attempt["tree"]
        retry = (tmp_path / f"prompt-{n}").read_text(encoding="utf8")
        assert "Scope recovery" in retry and "tests/acceptance/T01.py" in retry
        if violation == "oversize":
            assert attempt["diff_limit"]["lines"] == 5 and "5/4" in retry
        elif violation == "shadow":
            assert "tests/acceptance/result.py" in attempt["error_output"]
    assert test["passed"] and test["phase"] == "test_first"
    assert implementation["passed"] and implementation["phase"] == "implementation"
    assert _git(repo, "show", "HEAD:result.py") == "result = 1"
    assert not (repo / "tests/acceptance/result.py").exists()
