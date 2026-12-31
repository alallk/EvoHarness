"""Contrato de descoberta. A autorização e a execução pertencem ao orquestrador."""
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
import re

from core.validation_outcome import ContractEvidence


@dataclass(frozen=True)
class AcceptanceRequest:
    repo: Path
    task_id: str
    paths: frozenset[str] | None = None
    trace_assertions: bool = False

    def includes(self, relative: str) -> bool:
        return self.paths is None or relative in self.paths


@dataclass(frozen=True)
class Unavailable:
    reason: str


@dataclass(frozen=True)
class AcceptanceReference:
    path: str
    locations: Callable[[Path, str, dict[str, list[str]]], list[tuple[str, int]]]


@dataclass(frozen=True)
class AcceptanceAdapter:
    name: str
    discover: Callable[[AcceptanceRequest], str | Unavailable | None]
    supports: Callable[[Path], bool] | None = None
    reference: Callable[[Path, str], AcceptanceReference | None] | None = None
    instructions: Callable[[Path, str], str] | None = None
    supplement: Callable[[Path, str], str] | None = None
    hint: Callable[[Path, str, set[str]], str] | None = None
    sibling: Callable[[str, str, str], bool] | None = None
    assertion: Callable[[str, str, str], bool] | None = None
    missing_target: Callable[[str, str], bool] | None = None
    execution_error: Callable[[str, str], bool] | None = None
    contract: Callable[[Path, str, list[dict], set[str]], ContractEvidence | None] | None = None
    failure_identity: Callable[[str], tuple[str, ...]] | None = None
    preserves_cases: Callable[[str, str], bool] | None = None
    # None no conteúdo identifica uma obrigação explícita sem controle aplicável.
    mutations: Callable[[str, bytes, str], Iterable[tuple[str, bytes | None]]] | None = None
    equivalents: Callable[[str, bytes, str, str], Iterable[tuple[str, bytes]]] | None = None
    diagnostics: Callable[[str], tuple[str, ...]] | None = None
    failure_sites: Callable[[str], tuple[str, ...]] | None = None


@dataclass(frozen=True)
class AcceptanceSelection:
    command: str = ""
    adapter: str | None = None
    reason: str = ""


def choose_acceptance(
    request: AcceptanceRequest, adapters: Iterable[AcceptanceAdapter], *, explicit: str = "",
) -> AcceptanceSelection:
    """Preserve explicit commands. A missing runner cannot satisfy an identified test."""
    if explicit.strip():
        return AcceptanceSelection(command=explicit)
    if not re.fullmatch(r"T-?\d+(?:-[A-Za-z0-9_-]+)?", request.task_id):
        return AcceptanceSelection(reason="Identificador de tarefa inválido.")
    for adapter in adapters:
        result = adapter.discover(request)
        if isinstance(result, Unavailable):
            return AcceptanceSelection(reason=result.reason)
        if result and result.strip():
            return AcceptanceSelection(command=result, adapter=adapter.name)
    return AcceptanceSelection(reason="Nenhum teste de aceite compatível.")
