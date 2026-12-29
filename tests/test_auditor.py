"""
<summary>
Testes unitários para o módulo de auditoria e auto-evolução (core/auditor.py).
Valida a geração determinística de melhorias a partir de telemetria, a construção
do prompt de auditoria para modelos LLM e o fallback offline em caso de erro do agente.
</summary>
"""

import sys
from pathlib import Path
from adapters.runner import AgentRunner
from core.auditor import HarnessAuditor
from core.models import AttemptRecord, RunConfig, TaskResult
from core.telemetry import TelemetryStore


def test_auditor_generates_heuristic_report(tmp_path: Path) -> None:
    """
    <summary>
    Verifica se generate_heuristic_report lê .harness/run_log.json e grava
    recomendações específicas para cada categoria de falha registrada.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    store = TelemetryStore(tmp_path)
    results = [
        TaskResult(
            task_id="T01",
            title="Importar módulo",
            status="FAILED",
            attempts=[AttemptRecord(attempt=1, passed=False, stage_failed="acceptance", error_output="ModuleNotFoundError")],
            diagnosis="MISSING_CONTEXT_OR_DEPENDENCY",
        ),
        TaskResult(
            task_id="T02",
            title="Compilar módulo",
            status="FAILED",
            attempts=[AttemptRecord(attempt=1, passed=False, stage_failed="fast_check", error_output="SyntaxError")],
            diagnosis="SYNTAX_OR_BUILD_ERROR",
        ),
    ]
    store.save_run(RunConfig(), results)

    auditor = HarnessAuditor(tmp_path)
    report_path = auditor.generate_heuristic_report()

    assert report_path.exists()
    content = report_path.read_text(encoding="utf-8")
    assert "MISSING_CONTEXT_OR_DEPENDENCY" in content
    assert "SYNTAX_OR_BUILD_ERROR" in content
    assert "fast_check" in content


def test_auditor_llm_audit_and_fallback(tmp_path: Path) -> None:
    """
    <summary>
    Valida a execução assistida por LLM e o fallback determinístico quando o
    agente auditor retorna código de saída diferente de zero.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    store = TelemetryStore(tmp_path)
    store.save_run(
        RunConfig(),
        [
            TaskResult(
                task_id="T03",
                title="Teste lento",
                status="FAILED",
                attempts=[AttemptRecord(attempt=1, passed=False, stage_failed="verify_suite", error_output="TIMEOUT: 60s")],
                diagnosis="TIMEOUT_EXCEEDED",
            )
        ],
    )

    auditor = HarnessAuditor(tmp_path)
    prompt = auditor.build_audit_prompt()
    assert "[T03] Teste lento" in prompt
    assert "TIMEOUT_EXCEEDED" in prompt

    # Simula agente auditor bem-sucedido
    ok_script = tmp_path / "audit_ok.py"
    ok_script.write_text("print('# Sugestao Customizada\\nAumentar timeout_sec para 120.')\n", encoding="utf-8")
    ok_runner = AgentRunner(tmp_path, f'"{sys.executable}" "{ok_script}" "{{prompt_file}}"')
    out_ok = auditor.run_llm_audit(ok_runner)
    assert "Sugestao Customizada" in out_ok.read_text(encoding="utf-8")

    # Simula falha do agente auditor -> deve cair no relatório heurístico
    fail_script = tmp_path / "audit_fail.py"
    fail_script.write_text("import sys; sys.exit(1)\n", encoding="utf-8")
    fail_runner = AgentRunner(tmp_path, f'"{sys.executable}" "{fail_script}" "{{prompt_file}}"')
    out_fallback = auditor.run_llm_audit(fail_runner)
    assert "Relatório de Auditoria do EvoHarness" in out_fallback.read_text(encoding="utf-8")

def test_audit_guides_planning_recovery_for_old_and_new_reports(tmp_path):
    import json

    path = tmp_path / ".harness/run_log.json"
    path.parent.mkdir()
    for diagnosis in ("PLANNING_FORMAT", "PLANNING_CYCLE"):
        path.write_text(json.dumps({
            "summary": {"blocked_tasks": 1},
            "results": [{"status": "BLOCKED", "diagnosis": diagnosis,
                         "attempts": [{"phase": "planning", "error_output": "invalid layout"}]}],
        }))
        text = HarnessAuditor(tmp_path).generate_heuristic_report().read_text(encoding="utf8")
        assert "planning_rejection" in text and "error_output" in text
        assert "Aceites inconclusivos" not in text and "Inconclusive Acceptance" not in text
