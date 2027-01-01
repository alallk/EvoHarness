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


def recurrence(window):
    if len(window) != 3:
        return ""
    key = identity(window[-1])
    if key is None or any(identity(row) != key for row in window[:-1]):
        return ""
    return "acceptance_regression" if window[-1].get("restored_tree") else "acceptance_repeated"


def live_reason(attempts):
    return recurrence([dict(vars(row), criteria_results=[vars(c) for c in row.criteria_results])
                       for row in attempts[-3:]])
