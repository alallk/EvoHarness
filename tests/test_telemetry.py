"""
<summary>
Testes unitários para o motor de telemetria (core/telemetry.py).
Valida a classificação automática de diferentes categorias de falha e a persistência
de métricas consolidadas em arquivo JSON (.harness/run_log.json).
</summary>
"""

import json
from pathlib import Path
from core.models import AttemptRecord, RunConfig, TaskResult
from core.release import package_version
from core.telemetry import TelemetryStore, classify_failure


def test_classify_failure_categories() -> None:
    """
    <summary>
    Garante que classify_failure identifique corretamente aprovação de primeira,
    recuperação após retentativa, timeout, sintaxe, contexto ausente e falha de asserção.
    </summary>
    """
    assert classify_failure([AttemptRecord(attempt=1, passed=True)]) == ""

    assert (
        classify_failure(
            [
                AttemptRecord(attempt=1, passed=False, stage_failed="acceptance", error_output="AssertionError"),
                AttemptRecord(attempt=2, passed=True),
            ]
        )
        == "RECOVERED_AFTER_RETRY"
    )

    assert (
        classify_failure(
            [AttemptRecord(attempt=1, passed=False, stage_failed="verify_suite", error_output="TIMEOUT: Comando excedeu 60s")]
        )
        == "TIMEOUT_EXCEEDED"
    )

    assert (
        classify_failure(
            [AttemptRecord(attempt=1, passed=False, stage_failed="fast_check", error_output="SyntaxError: invalid syntax")]
        )
        == "SYNTAX_OR_BUILD_ERROR"
    )

    assert (
        classify_failure(
            [AttemptRecord(attempt=1, passed=False, stage_failed="acceptance", error_output="ImportError: cannot import name X")]
        )
        == "MISSING_CONTEXT_OR_DEPENDENCY"
    )

    assert (
        classify_failure(
            [AttemptRecord(attempt=1, passed=False, stage_failed="acceptance", error_output="AssertionError: 1 != 2")]
        )
        == "TEST_ASSERTION_FAILURE"
    )


def test_telemetry_store_saves_aggregated_report(tmp_path: Path) -> None:
    """
    <summary>
    Valida a gravação em disco do JSON de telemetria com cálculo correto de taxa de sucesso
    e aprovação na primeira tentativa.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    store = TelemetryStore(tmp_path)
    config = RunConfig(max_retries=2)
    results = [
        TaskResult(
            task_id="T01",
            title="Tarefa 1",
            status="PASSED",
            attempts=[AttemptRecord(attempt=1, passed=True, duration_sec=1.5)],
        ),
        TaskResult(
            task_id="T02",
            title="Tarefa 2",
            status="FAILED",
            attempts=[
                AttemptRecord(attempt=1, passed=False, stage_failed="acceptance", error_output="AssertionError"),
                AttemptRecord(attempt=2, passed=False, stage_failed="acceptance", error_output="AssertionError"),
            ],
            diagnosis="TEST_ASSERTION_FAILURE",
        ),
    ]

    saved_path = store.save_run(config, results)
    assert saved_path.exists()

    data = json.loads(saved_path.read_text(encoding="utf-8"))
    assert data["evoharness_version"] == package_version()
    archived = tmp_path / ".harness/runs" / f'{data["run_id"]}.json'
    assert json.loads(archived.read_text(encoding="utf-8"))["evoharness_version"] == package_version()
    assert data["summary"]["total_tasks"] == 2
    assert data["summary"]["passed_tasks"] == 1
    assert data["summary"]["failed_tasks"] == 1
    assert data["summary"]["first_try_passed"] == 1
    assert data["summary"]["total_attempts"] == 3
    assert data["summary"]["success_rate"] == 0.5
    assert data["results"][1]["diagnosis"] == "TEST_ASSERTION_FAILURE"

    store.save_run(config, [
        TaskResult("T03", "Aceite inicial", "PASSED", preflight_durations_sec={"acceptance": 0.1}),
        TaskResult("T04", "Reparo", "PASSED", attempts=[
            AttemptRecord(attempt=1, passed=False),
            AttemptRecord(attempt=2, passed=True, agent_exit_code=0),
        ]),
        TaskResult("T05", "Trabalho após timeout", "PASSED", attempts=[
            AttemptRecord(attempt=1, passed=True, agent_exit_code=124),
        ]),
    ])
    runs_dir = saved_path.parent / "runs"
    latest = json.loads(saved_path.read_text(encoding="utf-8"))
    assert latest["run_id"] != data["run_id"]
    for run in (data, latest):
        assert json.loads((runs_dir / f"{run['run_id']}.json").read_text(encoding="utf-8")) == run
    assert latest["summary"]["passed_by"] == {
        "preflight": 1, "agent": 0, "after_retry": 1, "after_timeout": 1,
    }
def test_telemetry_limits_history_and_can_skip_creating_archive_directory(tmp_path):
    store = TelemetryStore(tmp_path)
    latest = store.save_run(RunConfig(keep_runs=0), [])
    runs = latest.parent / "runs"
    assert latest.is_file()
    assert not runs.exists()

    ids = []
    for _ in range(3):
        store.save_run(RunConfig(keep_runs=2), [])
        ids.append(json.loads(latest.read_text(encoding="utf-8"))["run_id"])
    assert {file.stem for file in runs.glob("*.json")} == set(ids[-2:])
    assert not list(latest.parent.glob(".evoharness-*.tmp"))


def test_planning_and_distinct_units_are_not_retries(tmp_path):
    attempts = [
        AttemptRecord(1, True, phase="planning", task_id="T"),
        AttemptRecord(2, True, task_id="T-C01"),
        AttemptRecord(3, True, task_id="T-C02"),
    ]
    task = TaskResult("T", "Entrega", "PASSED", attempts)
    report = TelemetryStore(tmp_path).save_run(RunConfig(agent_cmd="agent"), [task])
    data = json.loads(report.read_text(encoding="utf-8"))
    assert classify_failure(attempts) == ""
    assert data["summary"]["first_try_passed"] == 1
    assert data["summary"]["agent_calls"] == 3
    assert data["results"][0]["completion_mode"] == "agent"


def test_control_and_context_diagnoses_are_specific():
    for stage, diagnosis in [
        ("weak_acceptance", "WEAK_ACCEPTANCE"),
        ("control_error", "INCONCLUSIVE_ACCEPTANCE"),
        ("context_limit", "CONTEXT_LIMIT"),
    ]:
        record = AttemptRecord(attempt=1, passed=False, stage_failed=stage)
        assert classify_failure([record]) == diagnosis
