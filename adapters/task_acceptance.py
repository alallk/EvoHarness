"""Coordena os adaptadores de aceite sem interpretar sintaxe ou relatórios."""
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import re

from adapters import node_runner, python_runner, typescript_runner
from core.acceptance_adapter import (
    AcceptanceAdapter, AcceptanceReference, AcceptanceRequest, AcceptanceSelection, choose_acceptance,
)
from core.validation_outcome import ContractEvidence


ACCEPTANCE_ADAPTERS = (
    python_runner.SCRIPT, node_runner.ADAPTER, python_runner.PYTEST, typescript_runner.ADAPTER,
)


_extensions: ContextVar[tuple[AcceptanceAdapter, ...]] = ContextVar("acceptance_extensions", default=())


def registered_adapters() -> tuple[AcceptanceAdapter, ...]:
    return ACCEPTANCE_ADAPTERS + _extensions.get()


@contextmanager
def register_adapter(adapter: AcceptanceAdapter) -> Iterator[None]:
    """Adiciona um adaptador confiável somente ao contexto da chamada da CLI."""
    if not adapter.name.strip() or adapter.name != adapter.name.strip():
        raise ValueError("Nome de adaptador inválido.")
    if any(item.name == adapter.name for item in registered_adapters()):
        raise ValueError(f"Adaptador já registrado: {adapter.name}")
    token = _extensions.set((*_extensions.get(), adapter))
    try:
        yield
    finally:
        _extensions.reset(token)


def select_acceptance(
    repo: Path, task_id: str, *, paths: set[str] | None = None, trace_assertions: bool = False,
    explicit: str = "", adapters: Iterable[AcceptanceAdapter] | None = None,
) -> AcceptanceSelection:
    request = AcceptanceRequest(repo, task_id, None if paths is None else frozenset(paths), trace_assertions)
    return choose_acceptance(request, registered_adapters() if adapters is None else adapters, explicit=explicit)


def detect_task_acceptance(
    repo: Path, task_id: str, *, paths: set[str] | None = None, trace_assertions: bool = False,
) -> str:
    return select_acceptance(repo, task_id, paths=paths, trace_assertions=trace_assertions).command


def discovery_hint(repo: Path, task_id: str, paths: set[str]) -> str:
    actual = ", ".join(sorted(paths)[:10])
    hints = [a for a in registered_adapters() if a.hint]
    for adapter in sorted(hints, key=lambda a: a.supports is None):
        expected = adapter.hint(repo, task_id, paths)
        if expected:
            return f"Git: {actual} | {expected}"
    return f"Git: {actual}"


def _reference_adapter(repo: Path) -> AcceptanceAdapter | None:
    return next((a for a in registered_adapters() if a.reference and a.supports and a.supports(repo)), None)


def prefers_reference(repo: Path) -> bool:
    return _reference_adapter(repo) is not None


def acceptance_reference(repo: Path, task_id: str) -> AcceptanceReference | None:
    adapter = _reference_adapter(repo)
    return adapter.reference(repo, task_id) if adapter and adapter.reference else None


def test_authoring_instructions(repo: Path, task_id: str) -> str:
    adapters = registered_adapters()
    writers = [a for a in adapters if a.instructions]
    for adapter in sorted(writers, key=lambda a: a.supports is None):
        if adapter.supports is None or adapter.supports(repo):
            return adapter.instructions(repo, task_id) + "".join(
                a.supplement(repo, task_id) for a in adapters if a.supplement
            )
    return ""


def sibling_acceptance_paths(task_id: str, paths: set[str]) -> list[str]:
    parent = re.match(r"(T-?\d+)-", task_id)
    if not parent:
        return []
    return sorted(name for name in paths if any(
        a.sibling and a.sibling(parent[1], task_id, name) for a in registered_adapters()
    ))


def new_test_has_assertion(repo: Path, paths: set[str], task_id: str = "") -> bool:
    for name in sorted(paths):
        path = repo / name
        if not name.startswith("tests/") or not path.is_file():
            continue
        content = path.read_text(encoding="utf-8", errors="replace")
        if any(a.assertion and a.assertion(name, content, task_id) for a in registered_adapters()):
            return True
    return False


def preserves_cases(original: str, reviewed: str) -> bool:
    return all(adapter.preserves_cases(original, reviewed)
               for adapter in registered_adapters() if adapter.preserves_cases)


def execution_failure_key(output: str) -> str:
    """Remove ruído de execução sem descartar o erro nem o caso afetado."""
    stable = re.sub(r"evoharness-acceptance-[\w-]+(?=[/\\])", "<run>", output)
    stable = re.sub(r"(?m)^\s*\[?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?\]?\s+", "", stable)
    stable = re.sub(r"(?m)^[ \t]*(?:#\s*)?duration_ms:?\s+[\d.]+[ \t]*\r?$", "", stable)
    return " ".join(stable.split())


def failing_test_lines(repo: Path, paths: set[str], output: str) -> str:
    """Limita a leitura aos testes da tentativa e às linhas citadas pelo runner."""
    snippets = []
    for name in sorted(paths):
        path = repo / name
        if (not name.startswith("tests/") or path.resolve() != path or not path.is_file()
                or path.stat().st_size > 1_048_576):
            continue
        locations = re.findall(re.escape(name) + r'(?::|", line )(\d{1,8})\b', output.replace("\\", "/"))
        lines = path.read_text(encoding="utf8", errors="replace").splitlines()
        for number in dict.fromkeys(map(int, locations)):
            if 0 < number <= len(lines):
                snippets.append(f"{name}:{number}: {lines[number-1][:180]}")
    return "\n".join(snippets[:4])[:900]


def runner_diagnostics(output: str) -> tuple[str, ...]:
    for adapter in registered_adapters():
        if adapter.diagnostics and (messages := adapter.diagnostics(output)):
            return messages
    return failure_identity(output)


def failure_sites(output: str) -> tuple[str, ...]:
    """Obtém identificadores opacos de asserções quando o relatório fornece evidência."""
    for adapter in registered_adapters():
        if adapter.failure_sites and (sites := adapter.failure_sites(output)):
            return tuple(sorted(sites))
    return ()


def failure_identity(output: str) -> tuple[str, ...]:
    for adapter in registered_adapters():
        if adapter.failure_identity and (identity := adapter.failure_identity(output)):
            return identity
    return ()


def contract_evidence(repo: Path, output: str, deliveries: list[dict], tests: set[str]) -> ContractEvidence | None:
    for adapter in registered_adapters():
        if adapter.contract and (evidence := adapter.contract(repo, output, deliveries, tests)):
            return evidence
    return None
