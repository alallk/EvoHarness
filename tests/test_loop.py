"""
<summary>
Testes de integração para o motor central OrchestratorLoop (core/loop.py).
Valida o fluxo completo de execução atômica, retentativa com feedback de erro,
checkpoint Git automático em caso de sucesso, rollback em caso de falha total
e geração do relatório JSON de telemetria.
</summary>
"""

import json
import subprocess
import sys
from datetime import datetime
from itertools import chain, repeat
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from adapters.runner import AgentResult
from core import loop as loop_module
from core.loop import OrchestratorLoop
from core.models import RunConfig, Task


def _init_git_repo(tmp_path: Path) -> Path:
    """
    <summary>
    Inicializa um repositório Git limpo em diretório temporário com commit inicial.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    <returns>Caminho do repositório inicializado.</returns>
    """
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@evoharness.local"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "EvoHarness"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".harness/\n__pycache__/\nfake_agent.py\ncheck_t1.py\ncheck_t2.py\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Target Repo\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


def test_progress_reports_long_stage_and_stops_at_completion(tmp_path, monkeypatch):
    monkeypatch.setattr(loop_module, "PROGRESS_INTERVAL_SEC", 0.01)
    clock = Mock()
    clock.now.side_effect = chain([datetime(2026, 12, 11, 17, 51, 50)], repeat(datetime(2026, 12, 11, 17, 52, 20)))
    monkeypatch.setattr(loop_module, "datetime", clock)
    heartbeat = Event()
    messages = []

    def report(message):
        messages.append(message)
        if len(messages) == 3:
            heartbeat.set()

    loop = OrchestratorLoop(tmp_path, RunConfig(), progress=report)

    stage = loop._activity("T01-C01", "Criando aceite | Executando agente")
    with loop._report_stage(stage):
        assert heartbeat.wait(timeout=2)

    assert messages[0] == "Atividade [T01-C01] | Criando aceite | Executando agente"
    assert messages[1].startswith("Atividade [T01-C01] | Criando aceite | 11/12/2026 17:51:50 | Executando agente (em andamento")
    assert messages[2].startswith("Atividade [T01-C01] | Criando aceite | 11/12/2026 17:52:20 | Executando agente (em andamento")


@pytest.mark.parametrize("repaired_exit_code", [0, 1, 2])
def test_diagnoses_inconclusive_acceptance_before_implementation(tmp_path, repaired_exit_code):
    (tmp_path / "check.py").write_text(
        "from pathlib import Path\n"
        "if not Path('ready').exists():\n"
        "    print('Dependencia indisponivel')\n"
        "    raise SystemExit(2)\n"
        "raise SystemExit(int(Path('result').read_text()))\n",
        encoding="utf-8",
    )
    result_file = tmp_path / "result"
    result_file.write_text(str(repaired_exit_code))
    loop = OrchestratorLoop(tmp_path, RunConfig(auto_commit=False, rollback_on_fail=False))
    prompts = []

    def agent(prompt):
        prompts.append(prompt)
        if len(prompts) == 1:
            (tmp_path / "ready").touch()
        else:
            result_file.write_text("0")
        return AgentResult(True, 0, "", 0.01)

    loop.runner.run = agent
    task = Task("T01", "Validar serviço", "Entregar resultado", acceptance_cmd=f'"{sys.executable}" check.py')
    result = loop.run_all([task])[0]

    assert result.preflight_criteria_results[0].exit_code == 2
    assert "Diagnose why the acceptance test could not run" in prompts[0]
    assert "Dependencia indisponivel" in prompts[0]
    assert "check.py" in prompts[0]
    assert result.attempts[0].criteria_results[0].exit_code == repaired_exit_code
    assert result.status == ("BLOCKED" if repaired_exit_code == 2 else "PASSED")
    assert result.criteria_results[0].exit_code == (2 if repaired_exit_code == 2 else 0)
    assert [attempt.phase for attempt in result.attempts] == (
        ["diagnostic", "implementation"] if repaired_exit_code == 1 else ["diagnostic"]
    )


@pytest.mark.parametrize(
    ("rollback", "succeeds", "expected_rounds"),
    [
        (True, True, [0, 0, 1]),
        (True, False, [0, 0, 1, 1, 2, 2]),
        (False, False, [0, 0]),
    ],
)
def test_restarts_restore_git_and_clear_previous_error(tmp_path, rollback, succeeds, expected_rounds):
    repo = _init_git_repo(tmp_path)
    tracked = repo / "README.md"
    untracked = repo / "artifact.txt"
    calls = []
    messages = []
    config = RunConfig(max_retries=2, max_restarts=2, rollback_on_fail=rollback, auto_commit=False)
    loop = OrchestratorLoop(repo, config, progress=messages.append)

    def run_agent(prompt):
        calls.append((tracked.read_text(encoding="utf-8"), untracked.exists(), prompt))
        tracked.write_text("rascunho", encoding="utf-8")
        untracked.touch()
        success = succeeds and len(calls) == 3
        return AgentResult(success, 0 if success else 1, "falha da tentativa", 0.01)

    loop.runner.run = run_agent
    check_file = repo / "check_t1.py"
    check_file.write_text("from pathlib import Path\nassert Path('artifact.txt').exists()\n", encoding="utf-8")
    task = Task(
        id="T01", title="Simular correção", objective="Alterar o README",
        acceptance_cmd=f'"{sys.executable}" -B check_t1.py',
    )

    result = loop.run_all([task])[0]

    assert result.status == ("PASSED" if succeeds else "FAILED")
    assert result.restarts == max(expected_rounds)
    assert [attempt.restart for attempt in result.attempts] == expected_rounds
    assert [attempt.attempt for attempt in result.attempts] == list(range(1, len(calls) + 1))
    for index, (content, exists, prompt) in enumerate(calls):
        if index % 2 == 0:
            assert content == "# Target Repo\n"
            assert not exists
            assert "falha da tentativa" not in prompt
        else:
            assert content == "rascunho"
            assert exists
            assert "falha da tentativa" in prompt
    assert untracked.exists() == (succeeds or not rollback)
    assert sum("Recomeço" in message for message in messages) == result.restarts
    telemetry = json.loads((repo / ".harness/run_log.json").read_text(encoding="utf-8"))
    assert telemetry["results"][0]["restarts"] == result.restarts


def test_orchestrator_loop_retries_with_error_feedback_and_commits(tmp_path: Path) -> None:
    """
    <summary>
    Verifica se o orquestrador falha na 1ª tentativa, injeta o erro no prompt da 2ª,
    valida a correção, cria commit automático e limpa o working tree quando outra tarefa falha.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    repo = _init_git_repo(tmp_path)

    fake_agent = repo / "fake_agent.py"
    fake_agent.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "if 'math_ops.py' in prompt:\n"
        "    if 'AssertionError' in prompt:\n"
        "        Path('math_ops.py').write_text('def add(a, b): return a + b\\n', encoding='utf-8')\n"
        "    else:\n"
        "        Path('math_ops.py').write_text('def add(a, b): return a - b\\n', encoding='utf-8')\n"
        "elif 'broken.py' in prompt:\n"
        "    Path('broken.py').write_text('def fail(): raise RuntimeError(\"boom\")\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )

    check_t1 = repo / "check_t1.py"
    check_t1.write_text("from math_ops import add\nassert add(2, 3) == 5\n", encoding="utf-8")

    check_t2 = repo / "check_t2.py"
    check_t2.write_text("import broken\nbroken.fail()\n", encoding="utf-8")

    config = RunConfig(
        agent_cmd=f'"{sys.executable}" -B fake_agent.py "{{prompt_file}}"',
        max_retries=2,
        max_restarts=0,
        auto_commit=True,
        rollback_on_fail=True,
    )

    tasks = [
        Task(
            id="T01",
            title="Implementar soma",
            objective="Criar função add(a, b) em math_ops.py",
            acceptance_cmd=f'"{sys.executable}" -B check_t1.py',
        ),
        Task(
            id="T02",
            title="Tarefa impossível",
            objective="Criar broken.py válido",
            acceptance_cmd=f'"{sys.executable}" -B check_t2.py',
        ),
    ]

    loop = OrchestratorLoop(repo, config)
    results = loop.run_all(tasks)

    assert len(results) == 2

    # Valida T01: recuperou na 2ª tentativa e foi commitada
    assert results[0].status == "PASSED", f"Tentativas T01: {results[0].attempts}"
    assert len(results[0].attempts) == 2
    assert results[0].attempts[0].passed is False
    assert results[0].attempts[1].passed is True
    assert results[0].diagnosis == "RECOVERED_AFTER_RETRY"
    assert (repo / "math_ops.py").exists()

    # Valida T02: falhou nas 2 tentativas e o rollback removeu broken.py
    assert results[1].status == "FAILED"
    assert len(results[1].attempts) == 2
    assert results[1].diagnosis == "TEST_ASSERTION_FAILURE"
    assert not (repo / "broken.py").exists()

    # Valida histórico de commits e arquivo de telemetria
    git_log = subprocess.run(["git", "log", "--oneline"], cwd=repo, capture_output=True, text=True, check=True)
    assert "feat(harness): [T01] Implementar soma" in git_log.stdout

    telemetry_file = repo / ".harness" / "run_log.json"
    assert telemetry_file.exists()
    telemetry_data = json.loads(telemetry_file.read_text(encoding="utf-8"))
    assert telemetry_data["summary"]["passed_tasks"] == 1
    assert telemetry_data["summary"]["failed_tasks"] == 1
