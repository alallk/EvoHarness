"""Evidência conservadora para importações explícitas de tipos no tsc."""
from pathlib import Path
import re

from core.validation_outcome import ContractEvidence


def missing_type(root: Path, output: str, deliveries: list[dict], tests: set[str]) -> ContractEvidence | None:
    diagnostic = re.fullmatch(r"(.+?\.tsx?)\((\d+),(\d+)\): error TS(2307|2305): (.+)", output.strip())
    if not diagnostic:
        return None
    filename, line, column, code, message = diagnostic.groups()
    path = Path(filename)
    if path.as_posix() not in tests or not path.is_relative_to(Path(".")) or ".." in path.parts:
        return None
    try:
        test = (root / path).resolve()
        if not test.is_relative_to(root.resolve()) or not test.is_file():
            return None
        lines = test.read_text(encoding="utf-8-sig").splitlines()
        if not 1 <= int(line) <= len(lines):
            return None
        statement = re.fullmatch(
            r"""\s*import\s+type\s*\{\s*(\w+)\s*\}\s*from\s*(['"])(\.{1,2}/[^'"]+\.ts)\2;?\s*""",
            lines[int(line) - 1],
        )
        if not statement:
            return None
        symbol, _, module = statement.groups()
        target = (test.parent / module).resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError, RuntimeError):
        return None
    if code == "2307":
        expected_message = f"Cannot find module '{module}' or its corresponding type declarations."
        position = statement.start(2)
    else:
        expected_message = f"""Module '"{module}"' has no exported member '{symbol}'."""
        position = statement.start(1)
    if message != expected_message or int(column) != position + 1:
        return None
    for item in deliveries:
        identity = item["target"], item["name"]
        if identity == (target, symbol) and item["kind"] in ("type", "both") and item["availability"] == "new":
            return ContractEvidence(identity, (target, symbol), missing=True)
    return None
