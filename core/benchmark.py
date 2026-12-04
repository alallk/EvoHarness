"""Compara evidências arquivadas de um experimento do EvoHarness."""

import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

from core.harness_files import write_snapshot


CHAOS_CASES = {
    "merge_conflict", "malformed_json", "orphan_timeout", "concurrent_checklist",
}
CHAOS_ALIASES = {
    "runner_timeout_ends_shell_and_child_and_preserves_partial_output": "orphan_timeout",
    "speckit_isolated_update_preserves_edits_to_other_tasks": "concurrent_checklist",
    "isolated_validates_and_integrates_before_marking_checklist[merge_conflict]": "merge_conflict",
}


def evaluate_benchmark(repo: Path, baseline: Path, candidate: Path, chaos: Path) -> tuple[Path, bool]:
    original, proposed, chaos_xml = [path.read_bytes() for path in (baseline, candidate, chaos)]
    before, after = json.loads(original), json.loads(proposed)
    baseline_tasks = {task["task_id"]: task for task in before["results"]}
    candidate_tasks = {task["task_id"]: task for task in after["results"]}
    if not baseline_tasks or baseline_tasks.keys() != candidate_tasks.keys():
        raise ValueError("As rodadas do benchmark devem cobrir os mesmos IDs de tarefa.")
    if len(baseline_tasks) != len(before["results"]) or len(candidate_tasks) != len(after["results"]):
        raise ValueError("Há IDs de tarefa duplicados no benchmark.")
    if before["config"]["agent_cmd"] != after["config"]["agent_cmd"]:
        raise ValueError("Use o mesmo comando de agente nas duas rodadas do benchmark.")
    if not any(task["status"] == "PASSED" for task in baseline_tasks.values()):
        raise ValueError("A linha de base precisa ter pelo menos uma tarefa aprovada.")
    for key in ("fast_check", "verify_suite"):
        if before["config"].get(key) != after["config"].get(key):
            raise ValueError(f"As duas rodadas devem usar a mesma configuração de {key}.")
    for task_id, old in baseline_tasks.items():
        new = candidate_tasks[task_id]
        for field in ("contract", "acceptance_cmd"):
            if old.get(field) != new.get(field):
                raise ValueError(f"O contrato de {task_id} divergiu entre as rodadas.")
    regressions = sorted(
        name for name, task in baseline_tasks.items()
        if task["status"] == "PASSED" and candidate_tasks[name]["status"] != "PASSED"
    )
    chaos_results = ElementTree.fromstring(chaos_xml)
    passed_cases: set[str] = set()
    failed_cases: set[str] = set()
    for case in chaos_results.iter("testcase"):
        name = case.get("name", "").removeprefix("test_")
        name = CHAOS_ALIASES.get(name, name)
        if name not in CHAOS_CASES:
            continue
        if any(child.tag in {"failure", "error", "skipped"} for child in case):
            failed_cases.add(name)
        else:
            passed_cases.add(name)

    def agent_calls(tasks: dict) -> int:
        return sum(
            attempt.get("agent_called", True)
            for task in tasks.values() for attempt in task["attempts"]
        )

    before_calls, after_calls = agent_calls(baseline_tasks), agent_calls(candidate_tasks)
    missing_chaos = sorted(CHAOS_CASES - passed_cases)
    improved = after_calls < before_calls
    approved = improved and not regressions and not missing_chaos and not failed_cases
    report = {
        "schema_version": 1, "passed": approved, "metric": "agent_calls",
        "baseline_calls": before_calls, "candidate_calls": after_calls,
        "regressions": regressions, "missing_chaos": missing_chaos, "failed_chaos": sorted(failed_cases),
        "evidence_sha256": [hashlib.sha256(item).hexdigest() for item in (original, proposed, chaos_xml)],
    }
    output = repo / ".harness" / "benchmarks"
    output.mkdir(parents=True, exist_ok=True)
    report_id = hashlib.sha256("".join(report["evidence_sha256"]).encode()).hexdigest()
    destination = output / f"{report_id}.json"
    write_snapshot(destination, json.dumps(report, ensure_ascii=False, indent=2))
    return destination, approved
