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
from pathlib import Path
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