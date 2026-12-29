"""Comando para executar um runner que emite TAP pelo leitor compartilhado."""
from pathlib import Path
import sys

from adapters.validation_defaults import _quote


def tap_command(task_id: str, assertion_code: str, command: str) -> str:
    reader = Path(__file__).with_name("tap_acceptance.py")
    return (
        f"{_quote(sys.executable)} {_quote(str(reader))} --prefix {task_id}: "
        f"--assertion-code {assertion_code} -- {command}"
    )
