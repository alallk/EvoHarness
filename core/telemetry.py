"""
<summary>
Motor de telemetria e classificação determinística de falhas do EvoHarness.
Registra métricas por tentativa e por tarefa em formato JSON estruturado,
permitindo auditar gargalos de contexto, alucinações de API e taxa de sucesso.
</summary>
"""

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from core.models import AttemptRecord, RunConfig, TaskResult


def classify_failure(attempts: list[AttemptRecord]) -> str:
    """
    <summary>
    Analisa o histórico de tentativas de uma tarefa e classifica a causa raiz
    predominante da falha ou atrito para orientar a evolução do harness.
    </summary>
    <param name="attempts">Lista ordenada de registros de tentativas da tarefa.</param>
    <returns>Código padronizado de diagnóstico ou string vazia se passou de primeira.</returns>
    """
    if not attempts:
        return "NO_ATTEMPTS"

    if len(attempts) == 1 and attempts[0].passed:
        return ""

    if attempts[-1].passed:
        return "RECOVERED_AFTER_RETRY"

    failed_attempts = [a for a in attempts if not a.passed]
    last_fail = failed_attempts[-1]
    err = last_fail.error_output.lower()

    if "timeout:" in err:
        return "TIMEOUT_EXCEEDED"

    if last_fail.stage_failed == "agent":
        return "AGENT_CLI_ERROR"

    if any(token in err for token in ("syntaxerror", "indentationerror", "compile", "build failed", "cs1", "ts2")):
        return "SYNTAX_OR_BUILD_ERROR"

    if any(token in err for token in ("modulenotfounderror", "importerror", "cannot find module", "no such file")):
        return "MISSING_CONTEXT_OR_DEPENDENCY"

    if last_fail.stage_failed in ("acceptance", "verify_suite"):
        return "TEST_ASSERTION_FAILURE"

    return "UNKNOWN_FAILURE"


class TelemetryStore:
    """
    <summary>
    Persiste os resultados consolidados da execução do orquestrador em arquivo JSON
    dentro do diretório de trabalho (.harness/run_log.json).
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="log_rel_path">Caminho relativo do arquivo de telemetria.</param>
    """

    def __init__(self, repo_path: Path, log_rel_path: str = ".harness/run_log.json"):
        self.repo_path = Path(repo_path)
        self.log_path = self.repo_path / log_rel_path

    def save_run(self, config: RunConfig, results: list[TaskResult]) -> Path:
        """
        <summary>
        Calcula métricas agregadas da rodada e grava o relatório completo em disco.
        </summary>
        <param name="config">Configuração utilizada na execução.</param>
        <param name="results">Lista de resultados das tarefas processadas.</param>
        <returns>Caminho absoluto do arquivo JSON salvo.</returns>
        """
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

        total = len(results)
        passed = sum(1 for r in results if r.status == "PASSED")
        first_try = sum(
            1 for r in results if r.status == "PASSED" and len(r.attempts) == 1
        )
        total_attempts = sum(len(r.attempts) for r in results)

        payload = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "config": asdict(config),
            "summary": {
                "total_tasks": total,
                "passed_tasks": passed,
                "failed_tasks": total - passed,
                "first_try_passed": first_try,
                "total_attempts": total_attempts,
                "success_rate": round((passed / total) if total else 0.0, 4),
            },
            "results": [asdict(r) for r in results],
        }

        self.log_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return self.log_path