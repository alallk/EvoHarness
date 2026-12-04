"""Seleciona lotes de tarefas do Spec Kit em ordem de dependências."""

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from core.harness_files import write_snapshot
from core.models import AcceptanceCriterion, SourceReference, Task


_ID = r"T-?\d+"
_HEADING = re.compile(rf"^\s*#{{1,6}}\s+({_ID})\s*:\s*(.+)$")
_CHECKBOX = re.compile(r"^\s*-\s*\[([ xX])\]\s+(.+)$")
_FLAT_TASK = re.compile(rf"^(?:\*\*)?({_ID})(?:\*\*)?:?\s+(.+)$")
_DEPENDENCY = re.compile(rf"^\s*({_ID}[^→\n]*?)\s*(?:→|->)\s*({_ID}[^\n]*)$")
_REFERENCE = re.compile(rf"({_ID})(?:\s*(?:\.{{2,3}}|…)\s*({_ID}))?")
_FILE = re.compile(r"`([^`]+\.[a-zA-Z0-9]+)`")
_CRITERION = re.compile(r"^\s*-\s*Aceite\s+\[([A-Za-z0-9_-]+)\]\s*:\s*(\S.*)$", re.IGNORECASE)


@dataclass
class _Entry:
    title: str
    line: int
    checks: list[tuple[bool, str, int]] = field(default_factory=list)
    criteria: list[tuple[str, str, int]] = field(default_factory=list)


def _read_entries(lines: list[str]) -> dict[str, _Entry]:
    grouped = any(_HEADING.match(line) for line in lines)
    entries: dict[str, _Entry] = {}
    current = None
    for number, line in enumerate(lines, start=1):
        heading = _HEADING.match(line)
        if line.lstrip().startswith("#"):
            current = None
        if heading:
            task_id, title = heading.groups()
            if task_id in entries:
                raise ValueError(f"Tarefa duplicada no Spec Kit: {task_id}")
            current = entries[task_id] = _Entry(title, number)
        if criterion := _CRITERION.match(line):
            if current is None:
                raise ValueError(f"Linha {number}: critério de aceite sem tarefa associada.")
            criterion_id, description = criterion.groups()
            if any(item[0].casefold() == criterion_id.casefold() for item in current.criteria):
                raise ValueError(f"Linha {number}: critério de aceite duplicado: {criterion_id}.")
            current.criteria.append((criterion_id, description.strip(), number))
            continue
        checkbox = _CHECKBOX.match(line)
        if not checkbox:
            continue
        mark, description = checkbox.groups()
        done = mark.lower() == "x"
        if grouped:
            if current is not None:
                current.checks.append((done, description, number))
            continue
        flat = _FLAT_TASK.match(description)
        if flat:
            task_id, description = flat.groups()
        else:
            task_id = f"T{len(entries) + 1:02d}"
        if task_id in entries:
            raise ValueError(f"Tarefa duplicada no Spec Kit: {task_id}")
        current = entries[task_id] = _Entry(description, number, [(done, description, number)])
    return entries


class SpecKitProgress:
    """Registra aprovações para uma versão dos documentos, fora da especificação."""

    def __init__(self, repo: Path, checklist: Path):
        self.path = repo / ".harness/speckit-progress.json"
        self.checklist = checklist.resolve()
        if not self.checklist.is_relative_to(repo.resolve()):
            raise ValueError("O arquivo de tarefas do Spec Kit precisa estar dentro do repositório.")
        self.revision = self._revision()
        self.completed: set[str] = set()
        entry = self._read().get(str(self.checklist), {})
        if entry.get("revision") == self.revision:
            self.completed = set(entry.get("completed", []))

    def _revision(self) -> str:
        digest = hashlib.sha256()
        for path in (self.checklist, self.checklist.with_name("spec.md"), self.checklist.with_name("plan.md")):
            digest.update(f"{path.name}\0".encode())
            if path.is_file():
                digest.update(hashlib.sha256(path.read_bytes()).digest())
        return digest.hexdigest()

    def _read(self) -> dict:
        if not self.path.is_file():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def complete(self, task_ids: set[str]) -> None:
        if self.revision != self._revision():
            raise ValueError("Os documentos mudaram durante o lote. Rode novamente com a nova versão.")
        original = self.checklist.read_bytes()
        lines = original.decode("utf-8-sig").splitlines(keepends=True)
        entries = _read_entries([line.rstrip("\r\n") for line in lines])
        for task_id in sorted(task_ids):
            for done, _, number in entries[task_id].checks:
                if not done:
                    line = lines[number - 1]
                    offset = _CHECKBOX.match(line).start(1)
                    lines[number - 1] = line[:offset] + "x" + line[offset + 1:]
        encoding = "utf-8-sig" if original.startswith(b"\xef\xbb\xbf") else "utf-8"
        updated = "".join(lines).encode(encoding)
        if updated == original and task_ids <= self.completed:
            return
        if updated != original:
            if self.revision != self._revision() or self.checklist.read_bytes() != original:
                raise ValueError("Os documentos mudaram durante o lote. Rode novamente com a nova versão.")
            write_snapshot(self.checklist, updated)
            self.revision = self._revision()

        data = self._read()
        self.completed.update(task_ids)
        data[str(self.checklist)] = {"revision": self.revision, "completed": sorted(self.completed)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_snapshot(self.path, json.dumps(data, indent=2, ensure_ascii=False))


def _expand_references(text: str, known: set[str]) -> set[str]:
    references = set()
    for first, last in _REFERENCE.findall(text.split("(", 1)[0]):
        if first not in known or (last and last not in known):
            raise ValueError(f"Dependência aponta para tarefa desconhecida: {first}{f'...{last}' if last else ''}")
        if not last:
            references.add(first)
            continue
        start, end = int(first.lstrip("T-")), int(last.lstrip("T-"))
        references.update(
            task_id for task_id in known
            if re.fullmatch(_ID, task_id) and start <= int(task_id.lstrip("T-")) <= end
        )
    return references


def _read_dependencies(lines: list[str], entries: dict[str, _Entry]) -> dict[str, set[str]]:
    dependencies: dict[str, set[str]] = defaultdict(set)
    known = set(entries)
    for line in lines:
        match = _DEPENDENCY.match(line)
        if match:
            before, after = match.groups()
            required = _expand_references(before, known)
            for task_id in _expand_references(after, known):
                dependencies[task_id].update(required)
    return dependencies


def plan_speckit_batch(
    path: Path, size: int | None, verify_cmd: str = "", *, completed: set[str] | None = None,
) -> list[Task]:
    """Seleciona até size tarefas, usando a ordem do documento para desempates."""
    if size is not None and size < 1:
        raise ValueError("--batch-size precisa ser maior que zero.")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    entries = _read_entries(lines)
    dependencies = _read_dependencies(lines, entries)
    completed = completed or set()
    pending = [
        task_id for task_id, entry in entries.items()
        if task_id not in completed and any(not done for done, _, _ in entry.checks)
    ]
    ready = set(entries) - set(pending)
    ordered = []
    while pending:
        next_task = next((task_id for task_id in pending if dependencies[task_id] <= ready), None)
        if next_task is None:
            raise ValueError(f"Dependências circulares ou bloqueadas no Spec Kit: {', '.join(pending)}")
        ordered.append(next_task)
        pending.remove(next_task)
        ready.add(next_task)

    shared = [str(path.parent / name) for name in ("spec.md", "plan.md") if (path.parent / name).is_file()]
    tasks = []
    for task_id in ordered[:size]:
        entry = entries[task_id]
        remaining = [description for done, description, _ in entry.checks if not done]
        objective = entry.title
        if remaining != [entry.title]:
            objective += "\n" + "\n".join(f"- {description}" for description in remaining)
        tasks.append(Task(
            id=task_id,
            title=entry.title[:60],
            objective=objective,
            context_files=list(dict.fromkeys(_FILE.findall(objective) + shared)),
            acceptance_cmd=verify_cmd,
            origin=SourceReference(str(path), task_id, entry.line),
            criteria=[
                AcceptanceCriterion(criterion_id, description, origin=SourceReference(str(path), task_id, number))
                for criterion_id, description, number in entry.criteria
            ],
        ))
    return tasks
