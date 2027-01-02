"""Comparações descritivas separadas por contrato, fase e perfil."""

import json
from collections import defaultdict
from hashlib import sha256

from core.redaction import redact


def _label(value):
    return redact(" ".join(str(value or "indisponível").split()))[:100].replace(
        "|", "/"
    )


def _number(value):
    return isinstance(value, (int, float)) and value >= 0


def comparison(history):
    groups = defaultdict(lambda: defaultdict(list))
    for run in history:
        source = _label(run.get("run_id") or run.get("timestamp_utc"))
        cfg = dict(run.get("config") or {})
        calibration = cfg.pop("calibration", None)
        if isinstance(calibration, dict):
            cfg["phase_limits"] = {phase: row.get("effective") for phase, row in calibration.items()
                                   if isinstance(row, dict)}
        mode = (
            cfg.pop("slice_context", False),
            cfg.pop("prompt_format", "standard"),
            cfg.pop("progressive_recovery", False),
            cfg.pop("related_context", False),
        )
        for task in run["results"]:
            contract = task.get("contract")
            key = sha256(
                json.dumps([contract or source, cfg], sort_keys=True).encode()
            ).hexdigest()[:16]
            by_phase = defaultdict(list)
            for a in task.get("attempts", []):
                profile = (
                    _label(a.get("phase")),
                    _label(a.get("agent_profile")),
                    _label(a.get("reported_model") or a.get("configured_model")),
                )
                by_phase[profile].append(a)
            for profile, attempts in by_phase.items():
                groups[(_label(task.get("task_id")), key, *profile)][mode].append(
                    (source, task.get("status"), attempts)
                )
    lines = [
        "",
        "## Comparação por tarefa e fase",
        "",
        "Compare variantes apenas dentro do mesmo grupo. Contratos ou configurações diferentes ficam separados. Valores indisponíveis limitam a comparação. Tempos excluem chamadas com tempo limite. As taxas são descritivas.",
        "",
    ]
    for (task, key, phase, profile, model), variants in groups.items():
        lines.append(f"### {task} · {phase} · {profile} · {model} · {key}")
        if model != "indisponível":
            lines.extend(_pairs(variants))
        for (sliced, fmt, recovery, related), rows in variants.items():
            attempts = [a for _, _, batch in rows for a in batch]
            calls = [a for a in attempts if a.get("agent_called", True)]
            passed = sum(status == "PASSED" for _, status, _ in rows)
            blocked = sum(status == "BLOCKED" for _, status, _ in rows)
            first = sum(
                status == "PASSED"
                and len(batch) == 1
                and batch[0].get("passed") is True
                for _, status, batch in rows
            )
            timed = [
                a
                for a in attempts
                if a.get("agent_exit_code") == 124
                or a.get("stage_failed") == "agent_timeout"
            ]
            durations = [a.get("duration_sec") for a in attempts if a not in timed]
            seconds = (
                f"{sum(durations):.1f}s"
                if durations and all(map(_number, durations))
                else "indisponível"
            )
            tokens = [a.get("tokens") for a in calls]
            chars = [(a.get("retry_memory") or {}).get("prompt_chars") for a in calls]

            def per_pass(total, approved=passed):
                return f"{total / approved:.1f}" if approved else "indisponível"

            size = len(rows)
            sources = ", ".join(r[0] for r in rows)
            lines.extend(
                [
                    "",
                    f"- Formato `{_label(fmt)}`, recuperação progressiva {bool(recovery)}, pistas {bool(related)}, recorte {bool(sliced)}. "
                    f"n={size}" + (" (amostra pequena)" if size < 3 else ""),
                    f"- Aprovações {passed}/{size}, com uma tentativa nesta fase {first}/{size}, bloqueios {blocked}, tempo limite {len(timed)}.",
                    f"- Duração acumulada sem limites atingidos {seconds}, chamadas {len(calls)}, chamadas por aprovação {per_pass(len(calls))}.",
                    "- Tokens por aprovação "
                    + (
                        per_pass(sum(tokens))
                        if tokens and all(map(_number, tokens))
                        else "indisponível"
                    )
                    + ", caracteres dos prompts "
                    + (
                        str(sum(chars))
                        if chars and all(map(_number, chars))
                        else "indisponível"
                    )
                    + ".",
                    f"- Rodadas: {sources}",
                ]
            )
            issues = defaultdict(set)
            for source, _, batch in rows:
                for a in batch:
                    if a.get("stage_failed"):
                        issues[_label(a["stage_failed"])].add(source)
            for stage, ids in issues.items():
                if len(ids) >= 3:
                    advice = {
                        "acceptance": "revisar o critério e a capacidade do teste de distinguir resultados",
                        "agent_timeout": "reduzir o contexto antes de alterar o limite da etapa",
                        "agent_scope": "restringir os arquivos indicados ao agente",
                    }.get(stage, "revisar o escopo da etapa e o diagnóstico do runner")
                    lines.append(
                        f"- Hipótese para `{stage}` em {', '.join(sorted(ids))}: {advice}. Comparar duração, chamadas e aprovações na próxima amostra equivalente."
                    )
        lines.append("")
    return lines


def _pairs(variants):
    """Compara o primeiro cartão por atividade, sem reutilizar uma rodada no mesmo par."""
    for (sliced, fmt, recovery, related), normal in variants.items():
        if sliced:
            continue
        reduced = variants.get((True, fmt, recovery, related), [])
        def cards(rows):
            by_task = defaultdict(list)
            for source, status, attempts in rows:
                seen = set()
                for attempt in attempts:
                    task = attempt.get("task_id")
                    size = attempt.get("context_chars")
                    if not task or task in seen or not attempt.get("agent_called"):
                        continue
                    seen.add(task)
                    if type(size) is int and size > 0:
                        by_task[task].append((source, size, status))
            return by_task
        windows = cards(reduced)
        for task, originals in cards(normal).items():
            for left, right in zip(originals, windows.get(task, [])):
                if left[0] == right[0]:
                    continue
                yield (f"- Par {_label(task)} · completo {left[0]} ({left[1]}, {_label(left[2])}) "
                       f"→ recorte {right[0]} ({right[1]}, {_label(right[2])}) "
                       f"· diferença {right[1] - left[1]:+d} caracteres no primeiro cartão.")
