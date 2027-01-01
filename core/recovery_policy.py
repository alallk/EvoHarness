"""Decisões reproduzíveis a partir dos registros da própria execução."""


def identity(row):
    if row.get("phase") != "implementation" or row.get("stage_failed") != "acceptance" or not row.get("tree"):
        return None
    evidence = []
    for item in row.get("criteria_results", []):
        criterion, status = item["criterion_id"], item["status"]
        cases = tuple(sorted(item.get("failed_cases") or ()))
        sites = tuple(sorted(item.get("failure_sites") or ()))
        fallback = "" if cases or sites or status == "PASSED" else " ".join(item.get("output", "").split())
        evidence.append((criterion, status, item.get("command"), cases, sites, fallback))
    if not any(item[1] == "FAILED" for item in evidence):
        return None
    return row.get("task_id"), row.get("restart"), row["tree"], row.get("restored_tree"), sorted(evidence)


def inconclusive_identity(row):
    from adapters.diagnostic_codes import diagnostic_codes

    if (row.get("phase") != "implementation" or row.get("stage_failed") != "acceptance"
            or not row.get("tree") or not row.get("task_id")):
        return None
    evidence = row.get("criteria_results") or []
    unresolved = [item for item in evidence if item.get("status") != "PASSED"]
    if len(unresolved) != 1 or unresolved[0].get("status") != "INCONCLUSIVE":
        return None
    item = unresolved[0]
    codes = diagnostic_codes(item.get("output"))
    if not codes or not item.get("criterion_id") or not item.get("command") or item.get("exit_code") in (None, 0, 124):
        return None
    scope = tuple((c.get("criterion_id"), c.get("command"), c.get("status")) for c in evidence)
    return row["task_id"], row.get("restart"), scope, item["exit_code"], codes


def recurrence(window):
    if len(window) != 3:
        return ""
    diagnostic = inconclusive_identity(window[-1])
    if diagnostic and all(inconclusive_identity(row) == diagnostic for row in window[:-1]):
        return "inconclusive_repeated"
    key = identity(window[-1])
    if key is None or any(identity(row) != key for row in window[:-1]):
        return ""
    return "acceptance_regression" if window[-1].get("restored_tree") else "acceptance_repeated"


def attempt_data(row):
    return dict(vars(row), criteria_results=[vars(c) for c in row.criteria_results])


def live_reason(attempts):
    return recurrence([attempt_data(row) for row in attempts[-3:]])


def active_seconds(row):
    return (row.get("agent_duration_sec") or 0) + sum((row.get("validation_durations_sec") or {}).values())


def simulate(root, run_id, task=None, limit=None):
    import json
    import re
    from core.command_log import safe

    if not re.fullmatch(r"[0-9]{8}T[0-9]{12}Z-[a-f0-9]{32}", run_id) or (limit is not None and limit < 1):
        raise ValueError("Identificador ou limite inválido.")
    file = root.resolve() / ".harness" / "runs" / (run_id + ".json")
    if file.resolve() != file or not file.is_file():
        raise ValueError("Histórico indisponível.")
    data = json.loads(file.read_text(encoding="utf8"))
    if data.get("run_id") != run_id:
        raise ValueError("Histórico divergente.")
    results = []
    for result in data["results"]:
        if task and result["task_id"] != task:
            continue
        attempts = result["attempts"]
        total = sum(map(active_seconds, attempts))
        elapsed = 0
        action = None
        after = None
        for i, row in enumerate(attempts):
            elapsed += active_seconds(row)
            if i + 1 == len(attempts):
                break
            reason = recurrence(attempts[max(0, i-2):i+1])
            if reason or (limit and elapsed >= limit):
                action = reason or "active_limit"
                after = row["attempt"]
                break
        results.append(dict(task=safe(result["task_id"]), status=safe(result["status"]),
                            attempts=len(attempts), action=action, after_attempt=after,
                            observed_active_seconds=round(total, 3),
                            observed_later_seconds=round(total-elapsed, 3)))
    if not results:
        raise ValueError("Tarefa ausente no histórico.")
    return dict(version=1, run=run_id, tasks=results)
