"""Contrato de opções de execução. Uma flag nova é local até revisão explícita."""

import argparse
from pathlib import Path

NEW = ["task", "tasks-file", "speckit"]
SOURCES = NEW + ["resume"]
FIXED = {"--repo", "--non-interactive", "--isolated", "--questions", "--question-hook",
         "--question-run", *("--" + key for key in SOURCES)}
# chave da interface, padrão, mínimo, máximo, chave do projeto
EDITABLE = {
    "--batch-size": ("batch", 1, 1, 20, None),
    "--progressive-recovery": ("progressive", False, None, None, None),
    "--slice-context": ("slice", False, None, None, None),
    "--related-context": ("related", False, None, None, None),
    "--prompt-format": ("compact", "standard", None, None, None),
    "--timeout": ("timeout", 180, 1, None, "timeout_sec"),
    "--extend-timeout": ("extend", 0, 0, None, "extend_timeout_sec"),
    "--auto-calibration": ("calibrate", False, None, None, "auto_calibration"),
    "--task-delay": ("delay", 30, 0, 999999, "task_delay_sec"),
    "--active-limit": ("active", None, 1, 999999, None),
    "--validation-timeout": ("validation", None, 1, None, "validation_timeout_sec"),
}


def catalog(parser):
    run = parser._subparsers._group_actions[0].choices["run"]
    options = {}
    for flag, action in run._option_string_actions.items():
        if action.dest == "help":
            continue
        key, default, minimum, maximum, config = EDITABLE.get(
            flag, (None, action.default, None, None, None))
        policy = "editable" if key else "fixed" if flag in FIXED else "local"
        sources = NEW if key else SOURCES
        if flag[2:] in SOURCES:
            sources = [flag[2:]]
        if action.dest == "task_delay":
            sources = ["tasks-file", "speckit"]
        if action.dest in ("batch_size", "batch_policy", "plan_only"):
            sources = ["speckit"]
        options[flag] = dict(
            key=key, policy=policy, sources=sources, modes=["cli"],
            type="boolean" if action.nargs == 0 else "integer" if action.type is int else "string",
            choices=list(action.choices or ()), minimum=minimum, maximum=maximum,
            default=str(default) if isinstance(default, Path) else default,
            origin="project" if config else "profile" if key == "batch" else "cli",
            config=config, effect=action.help if action.help != argparse.SUPPRESS else "Uso interno da CLI.",
            conflicts=["--" + s for s in SOURCES if s != flag[2:]] if flag[2:] in SOURCES else [],
        )
    return {"version": 1, "options": options}


def resolve(contract, source, project, profile, choices, inactive=()):
    """Resolve a prévia sem executar a tarefa ou escrever no projeto."""
    if contract.get("version") != 1 or source not in SOURCES or not isinstance(choices, dict):
        raise ValueError("Contrato, fonte ou opções inválidas.")
    options = contract["options"]
    required = {"--repo", "--isolated", "--non-interactive", "--" + source}
    if source == "speckit":
        required.update(("--batch-size", "--plan-only"))
    if not required <= options.keys():
        raise ValueError("A CLI não oferece as opções obrigatórias.")
    rows, args = [], []
    unknown = set(choices)
    for flag, (key, default, minimum, maximum, config) in EDITABLE.items():
        spec = options.get(flag, {})
        supported = spec.get("policy") == "editable" and source in spec["sources"]
        if key == "calibrate":
            supported = supported and source in options.get("--no-auto-calibration", {}).get("sources", [])
        if not supported or key in inactive:
            if key in profile:
                rows.append(dict(flag=flag, key=key, value=profile[key], origin="profile",
                                 inactive=True, sent=False, supported=supported))
            continue
        unknown.discard(key)
        if key == "compact":
            default = False
        value, origin = default, "default"
        if config and project.get(config) is not None:
            value, origin = project[config], "project"
        if key in profile:
            value, origin = profile[key], "profile"
        if key in choices:
            value, origin = choices[key], "explicit"
        if key == "validation" and origin == "default":
            value = sum(r["value"] for r in rows if r["key"] in ("timeout", "extend"))
            value = value or None
        if minimum is None:
            if type(value) is not bool:
                raise ValueError(flag)
            extra = ([flag, "compact"] if key == "compact" else [flag]) if value else []
            if key == "calibrate":
                if origin in ("explicit", "profile"):
                    flag = flag if value else "--no-auto-calibration"
                    if flag not in options:
                        raise ValueError(flag)
                    extra = [flag]
                else:
                    extra = []
        else:
            if value is None and origin == "default":
                extra = []
            elif type(value) is not int or value < minimum or (maximum is not None and value > maximum):
                raise ValueError(flag)
            else:
                extra = [flag, str(value)] if key == "batch" or origin in ("explicit", "profile") else []
        args.extend(extra)
        rows.append(dict(flag=flag, key=key, value=value, origin=origin, sent=bool(extra),
                         inactive=False, minimum=minimum, maximum=maximum, effect=spec["effect"]))
    for row in rows:
        if row["key"] == "calibrate" and not row["inactive"]:
            row["suspended"] = bool(row["value"] and any(
                r["key"] in ("timeout", "extend") and r["sent"] for r in rows))
    if unknown:
        raise ValueError("Opção incompatível com a fonte ou a CLI.")
    return args, rows


def recommend(histories, task, limit):
    """Sugere margem de 25% somente com dois resultados comparáveis independentes."""
    samples = []
    for history in histories:
        calls = [r for r in history if r["kind"] == "agent" and r["task"] == task
                 and r.get("timeout") == limit and r["phase"] == "implementation"]
        if not calls:
            return {"reason": "insufficient"}
        samples.append({r["status"] for r in calls})
    if len(samples) != 2:
        return {"reason": "insufficient"}
    if all(result == {"timeout"} for result in samples):
        return dict(reason="timeout", phase="implementation", extra=(limit + 3) // 4)
    return {"reason": "mixed" if any("timeout" in result for result in samples) else "no_timeout"}
