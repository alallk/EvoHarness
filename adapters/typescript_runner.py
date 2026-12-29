"""Descoberta do compilador e aceite estático de tipos."""
from pathlib import Path
import re

from adapters.typescript_mutations import equivalent_names, field_mutations
from adapters.typescript_evidence import missing_type
from adapters.validation_defaults import _quote
from core.acceptance_adapter import AcceptanceAdapter, AcceptanceRequest, Unavailable


def _type_checker(repo: Path) -> Path | None:
    project = repo.parents[2] if repo.parent.name == "worktrees" and repo.parent.parent.name == ".harness" else repo
    compiler = project / "node_modules/typescript/bin/tsc"
    return compiler if compiler.is_file() else None


def _typescript(request: AcceptanceRequest) -> str | Unavailable | None:
    relative = f"tests/acceptance/{request.task_id}.ts"
    if not request.includes(relative) or not (request.repo / relative).is_file():
        return None
    compiler = _type_checker(request.repo)
    if not compiler:
        return Unavailable("Compilador local node_modules/typescript/bin/tsc indisponível.")
    return (
        f"node {_quote(str(compiler))} --noEmit --pretty false --allowImportingTsExtensions "
        f"--skipLibCheck --strict --target esnext --module nodenext {_quote(relative)}"
    )


def supplement(repo: Path, task_id: str) -> str:
    if not (repo / "package.json").is_file() or not _type_checker(repo):
        return ""
    return (
        f" For a new public type only, use tests/acceptance/{task_id}.ts instead. "
        "Use a single-line import type { Name } from '../../path.ts'; and check the required shape "
        "statically with TypeScript. Do not require a runtime value. "
    )


def sibling(prefix: str, task_id: str, name: str) -> bool:
    return (name.startswith((f"tests/acceptance/{prefix}-", f"tests/test_{prefix.lower().replace('-', '_')}_"))
            and name.endswith(".ts") and name != f"tests/acceptance/{task_id}.ts")


def diagnostics(output: str) -> tuple[str, ...]:
    """Preserva origem e mensagem do compilador mesmo se a edição mover a linha."""
    messages = set()
    for line in output.splitlines():
        match = re.fullmatch(r"(?:(.+?)\(\d+,\d+\):\s*)?error (TS\d+: .+)", line.strip())
        if match:
            path, message = match.groups()
            messages.add(f"{path}: {message}" if path else message)
    return tuple(sorted(messages))


ADAPTER = AcceptanceAdapter(
    "typescript", _typescript, diagnostics=diagnostics, supplement=supplement, sibling=sibling, contract=missing_type, mutations=field_mutations,
    equivalents=equivalent_names,
)
