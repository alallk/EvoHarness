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
    "--related-context": ("related", False, None, None, None),
    "--prompt-format": ("compact", "standard", None, None, None),
    "--timeout": ("timeout", 180, 1, None, "timeout_sec"),
    "--extend-timeout": ("extend", 0, 0, None, "extend_timeout_sec"),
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
