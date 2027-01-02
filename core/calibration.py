"""Calibração por fase com amostras locais de contratos idênticos."""
import hashlib
import json
import math
import statistics
from dataclasses import asdict

from core.telemetry import phase_metrics


def explanation(evidence):
    from core.locale import tr
    messages = {
        "explicit": ("Tempo definido na CLI", "Explicit timeout"),
        "disabled": ("Calibração desativada", "Calibration disabled"),
        "unknown_model": ("Modelo não identificado", "Unknown model"),
        "mixed_models": ("Modelos diferentes", "Mixed models"),
        "environment": ("Verifique o ambiente", "Check the environment"),
        "rollback": ("Tempo original após piora", "Restored baseline after regression"),
        "insufficient": ("Histórico insuficiente", "Insufficient history"),
        "stable": ("Sem evidência para ampliar", "No evidence to increase"),
        "timeout_with_progress": ("Tempo esgotado com progresso comprovado", "Timeout with verified progress"),
    }
    return tr(*messages[evidence["reason"]])


def decide(config, tasks, history):
    comparable = [asdict(task) for task in tasks]
    if len(comparable) == 1 and tasks[0].acceptance_cmd.strip() and tasks[0].objective.strip():
        comparable[0].pop("id")
        comparable[0].pop("title")
    contract = [config.agent_cmd, config.test_agent_cmd, config.planning_agent_cmd,
                config.verify_suite, config.fast_check, config.timeout_sec, config.execution_profile,
                config.prompt_format, config.isolated, config.decompose, config.slice_context,
                config.related_context, config.max_context_chars, config.validation_timeout_sec,
                config.skill_policy, config.progressive_recovery, comparable]
    key = hashlib.sha256(json.dumps(contract, sort_keys=True, default=str).encode()).hexdigest()
    config.calibration = {"contract": key}
    reason = "explicit" if config.explicit_timeout else "disabled" if not config.auto_calibration else ""
    samples = []
    if not reason:
        for log in history:
            prior = log.get("config") or {}
            if not isinstance(prior, dict):
                continue
            record = prior.get("calibration")
            if isinstance(record, dict) and record.get("contract") == key and log.get("run_id"):
                try:
                    rows = phase_metrics(log)
                    if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
                        samples.append((log["run_id"], record, rows))
                except (AttributeError, TypeError, KeyError):
                    continue
    for phase in ("planning", "test_first", "implementation", "diagnostic"):
        config.calibration[phase] = _phase(config.timeout_sec, samples[-10:], phase, reason)


def _phase(base, samples, phase, reason):
    result = dict(previous=base, effective=base, sample=0, timeouts=0, median=None, p90=None,
                  reason=reason or "insufficient", runs=[])
    if reason:
        return result
    durations = []
    models = set()
    rollback = environment = False
    for run, prior, rows in samples:
        calls = [r for r in rows if r.get("phase") == phase and r.get("agent_called")]
        environment |= any("ENVIRONMENT" in str(r.get("diagnosis")) or
                           r.get("stage_failed") == "environment_unavailable" for r in rows)
        if not calls:
            continue
        previous = prior.get(phase)
        if isinstance(previous, dict) and previous.get("effective", base) != base:
            rollback |= any(r.get("status") != "PASSED" for r in calls)
        result["runs"].append(run)
        proven_timeout = False
        for row in calls:
            model = row.get("model")
            if not isinstance(model, str) or not model:
                return dict(result, reason="unknown_model")
            models.add(model)
            if row.get("timeout"):
                proven_timeout |= row.get("status") == "PASSED" and bool(row.get("passed"))
            elif row.get("agent_exit_code") == 0 and row.get("passed"):
                duration = row.get("agent_duration_sec")
                if type(duration) in (int, float) and 0 < duration <= base * 2:
                    durations.append(duration)
        result["timeouts"] += int(proven_timeout)
    result["sample"] = len(result["runs"])
    if durations:
        result.update(median=statistics.median(durations),
                      p90=sorted(durations)[math.ceil(0.9 * len(durations)) - 1])
    if environment:
        result["reason"] = "environment"
    elif rollback:
        result["reason"] = "rollback"
    elif len(models) > 1:
        result["reason"] = "mixed_models"
    elif result["sample"] >= 5 and len(durations) >= 4:
        result["reason"] = "stable"
        if result["timeouts"] >= 2 and result["p90"] >= 0.9 * base and base >= 10:
            result.update(effective=base + base // 10, reason="timeout_with_progress")
    return result


def statistics_by_phase(rows):
    """Separa tempo de agente e verificações, sem incluir timeouts nos percentis."""
    groups = {}

    def record(phase, kind, seconds, timeout):
        if not timeout and (type(seconds) not in (float, int) or seconds < 0 or not math.isfinite(seconds)):
            return
        group = groups.setdefault(phase, {}).setdefault(kind, {"values": [], "timeouts": 0})
        if timeout:
            group["timeouts"] += 1
        else:
            group["values"].append(seconds)

    for row in rows:
        phase = row.get("phase")
        if not phase:
            continue
        if row.get("agent_called"):
            record(phase, "agent", row.get("agent_duration_sec"),
                   row.get("agent_exit_code") == 124 or row.get("stage_failed") == "agent_timeout")
        validations = row.get("validation_durations_sec") or {}
        expired = row.get("stage_failed") == "validation_timeout"
        if expired and len(validations) != 1:
            record(phase, "validation:unknown", None, True)
            continue
        for name, seconds in validations.items():
            record(phase, f"validation:{name}", seconds, expired)
    for commands in groups.values():
        for group in commands.values():
            values = sorted(group.pop("values"))
            group.update(sample=len(values), median=statistics.median(values) if values else None,
                         p90=values[math.ceil(0.9 * len(values)) - 1] if values else None)
    return groups
