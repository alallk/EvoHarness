"""
<summary>
Motor de telemetria e classificação determinística de falhas do EvoHarness.
Registra métricas por tentativa e por tarefa em formato JSON estruturado,
permitindo auditar gargalos de contexto, alucinações de API e taxa de sucesso.
</summary>
"""

import json
import warnings
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from core.harness_files import cleanup_candidates, write_snapshot
from core.models import AttemptRecord, RunConfig, TaskResult
from core.redaction import redact_fields
from core.release import package_version


def phase_metrics(payload):
    """Lê a sequência gravada ou recupera os dados disponíveis em rodadas antigas."""
    metrics = payload.get("metrics") or {}
    if metrics.get("version") == 1:
        return metrics["phases"]
    rows = []
    for result in payload.get("results") or []:
        parent = result.get("task_id")
        for attempt in result.get("attempts") or [{}]:
            row = {key: attempt.get(key) for key in (
                "phase", "attempt", "restart", "duration_sec", "agent_duration_sec",
                "started_utc", "ended_utc", "elapsed_sec",
                "agent_exit_code", "agent_called", "validation_durations_sec", "passed",
                "stage_failed", "agent_profile", "context_mode", "context_chars", "tokens",
            )}
            row.update(sequence=len(rows) + 1, parent=parent, task=attempt.get("task_id") or parent,
                       status=result.get("status"), diagnosis=result.get("diagnosis") or None,
                       model=attempt.get("reported_model") or attempt.get("configured_model") or None,
                       timeout=attempt.get("agent_exit_code") == 124 if attempt.get("agent_exit_code") is not None else None,
                       recorded_utc=attempt.get("timestamp_utc") or None,
                       token_source="agent" if attempt.get("tokens") is not None else None)
            rows.append(row)
    return rows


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

    if attempts[-1].recovery_reason and not attempts[-1].passed:
        return "ACCEPTANCE_NO_PROGRESS"
    if all(attempt.passed for attempt in attempts):
        return ""

    if attempts[-1].passed:
        return "RECOVERED_AFTER_RETRY"

    failed_attempts = [a for a in attempts if not a.passed]
    last_fail = failed_attempts[-1]
    if last_fail.suite_origin:
        return last_fail.suite_origin
    err = last_fail.error_output.lower()

    if last_fail.stage_failed == "context_limit":
        return "CONTEXT_LIMIT"
    if last_fail.stage_failed == "weak_acceptance":
        return "WEAK_ACCEPTANCE"
    if last_fail.stage_failed in {"control_error", "line_endings"}:
        return "INCONCLUSIVE_ACCEPTANCE"
    if last_fail.stage_failed == "planning_cycle":
        return "PLANNING_CYCLE"
    if last_fail.stage_failed == "diff_limit" or last_fail.diff_limit:
        return "DIFF_LIMIT_EXCEEDED"
    if last_fail.stage_failed == "acceptance_product_copy":
        return "ACCEPTANCE_PRODUCT_COPY"
    if last_fail.stage_failed == "agent_format":
        return "AGENT_FORMAT_ERROR"
    if last_fail.stage_failed == "repeated_acceptance_scope":
        return "REPEATED_ACCEPTANCE_SCOPE"
    if last_fail.stage_failed == "acceptance_not_delivered":
        return "INCONCLUSIVE_ACCEPTANCE"
    if last_fail.stage_failed == "agent_scope" and last_fail.agent_exit_code == 125:
        return "ACCEPTANCE_SCOPE_CHANGED"
    if last_fail.stage_failed == "agent_scope":
        return "AGENT_SCOPE_ERROR"
    if last_fail.stage_failed == "agent_timeout" or "timeout:" in err:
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


def _completion_mode(result: TaskResult) -> str | None:
    if result.status != "PASSED":
        return None
    if not any(a.phase != "planning" for a in result.attempts):
        return "preflight" if result.preflight_durations_sec else None
    if result.attempts[-1].agent_exit_code == 124:
        return "after_timeout"
    implementation_steps = [attempt.task_id for attempt in result.attempts if attempt.phase == "implementation"]
    return "after_retry" if len(implementation_steps) > len(set(implementation_steps)) else "agent"


class TelemetryStore:
    """
    <summary>
    Persiste os resultados consolidados da execução do orquestrador em arquivo JSON
    dentro do diretório de trabalho e mantém um histórico em .harness/runs/.
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="log_rel_path">Caminho relativo do arquivo de telemetria.</param>
    """

    def __init__(
        self, repo_path: Path, log_rel_path: str = ".harness/run_log.json", *,
        desktop_run_id: str | None = None,
    ):
        self.repo_path = Path(repo_path)
        self.log_path = self.repo_path / log_rel_path
        self.desktop_run_id = desktop_run_id

    def save_run(self, config: RunConfig, results: list[TaskResult]) -> Path:
        """
        <summary>
        Calcula métricas agregadas da rodada e grava o relatório completo em disco.
        </summary>
        <param name="config">Configuração utilizada na execução.</param>
        <param name="results">Lista de resultados das tarefas processadas.</param>
        <returns>Caminho absoluto do arquivo JSON salvo.</returns>
        """
        directory = self.log_path.parent
        expired = cleanup_candidates(directory, config.keep_runs)
        directory.mkdir(parents=True, exist_ok=True)

        total = len(results)
        passed = sum(1 for r in results if r.status == "PASSED")
        first_try = sum(
            1 for r in results
            if r.status == "PASSED" and any(a.phase == "implementation" for a in r.attempts)
            and all(a.passed for a in r.attempts)
        )
        total_attempts = sum(len(r.attempts) for r in results)
        completed_by = dict.fromkeys(("preflight", "agent", "after_retry", "after_timeout"), 0)
        serialized_results = []
        for result in results:
            mode = _completion_mode(result)
            if mode is not None:
                completed_by[mode] += 1
            serialized_results.append({**asdict(result), "completion_mode": mode})

        timestamp = datetime.now(timezone.utc)
        run_id = f"{timestamp:%Y%m%dT%H%M%S%fZ}-{uuid4().hex}"

        payload = {
            "schema_version": 1,
            "evoharness_version": package_version(),
            "run_id": run_id,
            "timestamp_utc": timestamp.isoformat(),
            "config": asdict(config),
            "summary": {
                "total_tasks": total,
                "passed_tasks": passed,
                "failed_tasks": sum(r.status == "FAILED" for r in results),
                "blocked_tasks": sum(r.status == "BLOCKED" for r in results),
                "partial_tasks": sum(r.status == "PARTIAL" for r in results),
                "skipped_tasks": sum(r.status == "SKIPPED" for r in results),
                "interrupted_tasks": sum(r.status == "INTERRUPTED" for r in results),
                "first_try_passed": first_try,
                "total_attempts": total_attempts,
                "agent_calls": sum(attempt.agent_called for result in results for attempt in result.attempts),
                "success_rate": round((passed / total) if total else 0.0, 4),
                "passed_by": completed_by,
            },
            "results": serialized_results,
        }

        from core.command_log import current
        from core.calibration import statistics_by_phase
        from hashlib import sha256
        payload["metrics"] = {
            "version": 1,
            "project": sha256(str(self.repo_path.resolve()).encode()).hexdigest(),
            "command_run": (current.get() or {}).get("run"),
            "phases": phase_metrics(payload),
        }
        payload["metrics"]["statistics_sec"] = statistics_by_phase(payload["metrics"]["phases"])
        if self.desktop_run_id:
            payload["desktop_run_id"] = self.desktop_run_id
        contents = json.dumps(redact_fields(payload), indent=2, ensure_ascii=False)
        if config.keep_runs:
            runs_dir = directory / "runs"
            runs_dir.mkdir(exist_ok=True)
            write_snapshot(runs_dir / f"{run_id}.json", contents)
            expired = cleanup_candidates(directory, config.keep_runs)
        write_snapshot(self.log_path, contents)
        for path in expired:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                warnings.warn(f"Não foi possível limpar {path}: {exc}", stacklevel=2)
        return self.log_path
