"""Seleciona lotes de tarefas do Spec Kit em ordem de dependências."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from core.models import Task


_ID = r"T-?\d+"
_HEADING = re.compile(rf"^\s*#{{1,6}}\s+({_ID})\s*:\s*(.+)$")
_CHECKBOX = re.compile(r"^\s*-\s*\[([ xX])\]\s+(.+)$")
_FLAT_TASK = re.compile(rf"^(?:\*\*)?({_ID})(?:\*\*)?:?\s+(.+)$")
_DEPENDENCY = re.compile(rf"^\s*({_ID}[^→\n]*?)\s*(?:→|->)\s*({_ID}[^\n]*)$")
_REFERENCE = re.compile(rf"({_ID})(?:\s*(?:\.{{2,3}}|…)\s*({_ID}))?")
_FILE = re.compile(r"`([^`]+\.[a-zA-Z0-9]+)`")


@dataclass
class _Entry:
    title: str
    checks: list[tuple[bool, str]] = field(default_factory=list)


def _read_entries(lines: list[str]) -> dict[str, _Entry]:
    grouped = any(_HEADING.match(line) for line in lines)
    entries: dict[str, _Entry] = {}
    current = None
    for line in lines:
        heading = _HEADING.match(line)
        if line.lstrip().startswith("#"):
            current = None
        if heading:
            task_id, title = heading.groups()
            if task_id in entries:
                raise ValueError(f"Tarefa duplicada no Spec Kit: {task_id}")
            current = entries[task_id] = _Entry(title)
        checkbox = _CHECKBOX.match(line)
        if not checkbox:
            continue
        mark, description = checkbox.groups()
        done = mark.lower() == "x"
        if grouped:
            if current is not None:
                current.checks.append((done, description))
            continue
        flat = _FLAT_TASK.match(description)
        if flat:
            task_id, description = flat.groups()
        else:
            task_id = f"Tarefa-{len(entries) + 1}"
        if task_id in entries:
            raise ValueError(f"Tarefa duplicada no Spec Kit: {task_id}")
        entries[task_id] = _Entry(description, [(done, description)])
    return entries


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


def plan_speckit_batch(path: Path, size: int, verify_cmd: str = "") -> list[Task]:
    """Seleciona até size tarefas, usando a ordem do documento para desempates."""
    if size < 1:
        raise ValueError("--batch-size precisa ser maior que zero.")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    entries = _read_entries(lines)
    dependencies = _read_dependencies(lines, entries)
    pending = [task_id for task_id, entry in entries.items() if any(not done for done, _ in entry.checks)]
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
        remaining = [description for done, description in entry.checks if not done]
        objective = entry.title
        if remaining != [entry.title]:
            objective += "\n" + "\n".join(f"- {description}" for description in remaining)
        tasks.append(Task(
            id=task_id,
            title=entry.title[:60],
            objective=objective,
            context_files=list(dict.fromkeys(shared + _FILE.findall(objective))),
            acceptance_cmd=verify_cmd,
        ))
    return tasks
