"""Versão e migração explícita da configuração de projeto."""

import json
from pathlib import Path

import yaml

from core.harness_files import write_snapshot


CONFIG_SCHEMA_VERSION = 1
SCHEMA_KEY = "config_schema_version"


def validate_config_schema(config: dict) -> None:
    if SCHEMA_KEY not in config:
        return
    schema = config[SCHEMA_KEY]
    if type(schema) is not int or schema < 1:
        raise ValueError(f"{SCHEMA_KEY} deve ser um número inteiro positivo.")
    if schema > CONFIG_SCHEMA_VERSION:
        raise ValueError(
            f"Esquema YAML {schema} mais recente que o EvoHarness instalado "
            f"(até {CONFIG_SCHEMA_VERSION}). Atualize o EvoHarness."
        )


def migrate_config(path: Path, template: Path) -> bool:
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(f"Migre apenas a configuração local do projeto: {path}.")
    original = path.read_bytes().decode("utf-8")
    config = yaml.safe_load(original)
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(f"A configuração deve ser um mapeamento YAML: {path}.")
    validate_config_schema(config)

    defaults = yaml.safe_load(template.read_text(encoding="utf-8"))
    # As chaves antes ausentes continuam com o comportamento de projetos antigos.
    defaults.update(
        config_schema_version=CONFIG_SCHEMA_VERSION, agent_cmd="", isolated=False,
        max_context_chars=16000, rules_files=["AGENTS.md", "CLAUDE.md", "constitution.md"],
        agent_restart=config.get("agent_restart_once", False),
    )
    additions = {key: value for key, value in defaults.items() if key not in config}
    if not additions:
        return False
    root = yaml.compose(original)
    if isinstance(root, yaml.MappingNode) and root.flow_style:
        tokens = list(yaml.scan(original))
        end = root.end_mark.index - 1
        terminator = next(i for i, token in enumerate(tokens) if token.start_mark.index == end)
        trailing_comma = isinstance(tokens[terminator - 1], yaml.FlowEntryToken)
        separator = ", " if root.value and not trailing_comma else ""
        updated = original[:end] + separator + json.dumps(additions, ensure_ascii=False)[1:-1] + original[end:]
    else:
        end = next((token.start_mark.index for token in yaml.scan(original)
                    if isinstance(token, yaml.DocumentEndToken)), len(original))
        newline = "\r\n" if "\r\n" in original else "\n"
        indent = " " * (root.value[0][0].start_mark.column if isinstance(root, yaml.MappingNode) else 0)
        entries = yaml.safe_dump(additions, sort_keys=False, allow_unicode=True).splitlines()
        prefix = original[:end]
        if prefix and not prefix.endswith(("\n", "\r")):
            prefix += newline
        updated = prefix + newline.join(indent + line for line in entries) + newline + original[end:]
    if yaml.safe_load(updated) != {**config, **additions}:
        raise ValueError(f"Não foi possível acrescentar os padrões sem mudar o YAML existente: {path}.")
    write_snapshot(path, updated.encode("utf-8"))
    return True
