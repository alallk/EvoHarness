"""Seleciona lotes de tarefas do Spec Kit em ordem de dependências."""

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from core.harness_files import write_snapshot
from adapters.document_context import document_names
from core.models import AcceptanceCriterion, SourceReference, Task


_ID = r"T-?\d+"
_HEADING = re.compile(rf"^\s*#{{1,6}}\s+({_ID})\s*:\s*(.+)$")
_CHECKBOX = re.compile(r"^\s*-\s*\[([ xX])\]\s+(.+)$")
_AUXILIARY = re.compile(
    r"^\s*#{1,6}\s+(?:checklist (?:auxiliar|(?:de )?conformidade(?: constitucional)?|constitucional)"
    r"|(?:auxiliary|compliance|constitution(?:al)?(?: compliance)?) checklist|constitution check)\s*:?[ \t]*$",
    re.IGNORECASE,
)
_MARKER_LEGEND = re.compile(r"^\s*[-*+]\s+\[(?:P|Story|US\d+)\](?=\s|$)", re.IGNORECASE)
_FLAT_TASK = re.compile(rf"^(?:\*\*)?({_ID})(?:\*\*)?:?\s+(.+)$")
_DEPENDENCY = re.compile(rf"^\s*({_ID}[^→\n]*?)\s*(?:→|->)\s*({_ID}[^\n]*)$")
_REFERENCE = re.compile(rf"({_ID})(?:\s*(?:\.{{2,3}}|…)\s*({_ID}))?")
_FILE = re.compile(r"`([^`]+\.[a-zA-Z0-9]+)`")
_CRITERION = re.compile(r"^\s*-\s*Aceite\s+\[([A-Za-z0-9_-]+)\]\s*:\s*(\S.*)$", re.IGNORECASE)
_READINESS = re.compile(r"^\s*-\s*(Interface|Observável)\s+\[([A-Za-z0-9_-]+)\]\s*:\s*(\S.*)$", re.IGNORECASE)


@dataclass
class _Entry:
    title: str
    line: int
    checks: list[tuple[bool, str, int]] = field(default_factory=list)
    criteria: list[tuple[str, str, int]] = field(default_factory=list)
    readiness: dict[str, dict[str, tuple[str, int]]] = field(default_factory=dict)


class PlanIssue(ValueError):
    """Diagnóstico estruturado sem incluir a descrição privada da tarefa."""

    def __init__(self, message, kind, line=None, tasks=()):
        super().__init__(message)
        self.issue = {"kind": kind, "line": line, "tasks": list(tasks[:8])}


def empty_plan_reason(path: Path) -> str:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return "complete" if any(_CHECKBOX.match(line) for line in lines) else "no_tasks"


def _read_entries(lines: list[str], *, strict: bool = False) -> dict[str, _Entry]:
    grouped = any(_HEADING.match(line) for line in lines)
    entries: dict[str, _Entry] = {}
    current = None
    auxiliary = False
    for number, line in enumerate(lines, start=1):
        heading = _HEADING.match(line)
        if line.lstrip().startswith("#"):
            current = None
            auxiliary = bool(_AUXILIARY.match(line))
        if heading:
            task_id, title = heading.groups()
            if task_id in entries:
                raise PlanIssue(f"Tarefa duplicada no Spec Kit: {task_id}", "duplicate_task", number, [task_id])
            current = entries[task_id] = _Entry(title, number)
        if criterion := _CRITERION.match(line):
            if current is None:
                raise PlanIssue(f"Linha {number}: critério de aceite sem tarefa associada.", "orphan", number)
            criterion_id, description = criterion.groups()
            if any(item[0].casefold() == criterion_id.casefold() for item in current.criteria):
                raise PlanIssue(f"Linha {number}: critério de aceite duplicado: {criterion_id}.", "duplicate_field", number)
            current.criteria.append((criterion_id, description.strip(), number))
            continue
        if readiness := _READINESS.match(line):
            if current is None:
                raise PlanIssue(f"Linha {number}: prontidão sem tarefa associada.", "orphan", number)
            label, criterion_id, description = readiness.groups()
            field_name = "interface" if label.casefold() == "interface" else "observable"
            fields = current.readiness.setdefault(criterion_id.casefold(), {})
            if field_name in fields:
                raise PlanIssue(f"Linha {number}: prontidão duplicada para {label} [{criterion_id}].", "duplicate_field", number)
            fields[field_name] = (description.strip(), number)
            continue
        checkbox = _CHECKBOX.match(line)
        if not checkbox:
            if strict and re.match(r"^\s*[-*+]\s*\[", line) and not _MARKER_LEGEND.match(line):
                raise PlanIssue(f"Linha {number}: checkbox fora do formato de tarefas suportado.", "checkbox_format", number)
            continue
        mark, description = checkbox.groups()
        if auxiliary:
            if not _FLAT_TASK.match(description):
                continue
            auxiliary = False
        done = mark.lower() == "x"
        if grouped:
            if current is not None:
                current.checks.append((done, description, number))
            elif strict:
                raise PlanIssue(f"Linha {number}: checkbox sem tarefa associada.", "orphan", number)
            continue
        flat = _FLAT_TASK.match(description)
        if flat:
            task_id, description = flat.groups()
        else:
            task_id = f"T{len(entries) + 1:02d}"
        if task_id in entries:
            raise PlanIssue(f"Tarefa duplicada no Spec Kit: {task_id}", "duplicate_task", number, [task_id])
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
        self._task_lines = self._signatures(self.checklist.read_bytes())
        self._context = self._revision(include_checklist=False)
        self.completed: set[str] = set()
        entry = self._read().get(str(self.checklist), {})
        if entry.get("revision") == self.revision:
            self.completed = set(entry.get("completed", []))

    def _revision(self, *, include_checklist: bool = True) -> str:
        digest = hashlib.sha256()
        for path in (self.checklist, self.checklist.with_name("spec.md"), self.checklist.with_name("plan.md")):
            if path == self.checklist and not include_checklist:
                continue
            digest.update(f"{path.name}\0".encode())
            if path.is_file():
                digest.update(hashlib.sha256(path.read_bytes()).digest())
        return digest.hexdigest()

    def _read(self) -> dict:
        if not self.path.is_file():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    @staticmethod
    def _signatures(contents: bytes) -> dict[str, tuple]:
        lines = contents.decode("utf-8-sig").splitlines()
        entries = _read_entries(lines)
        dependencies = _read_dependencies(lines, entries)
        return {
            task_id: (
                lines[entry.line - 1],
                tuple(lines[number - 1] for _, _, number in entry.checks + entry.criteria),
                tuple(lines[number - 1] for fields in entry.readiness.values() for _, number in fields.values()),
                tuple(sorted(dependencies[task_id])),
            )
            for task_id, entry in entries.items()
        }

    @staticmethod
    def _mark(original: bytes, task_ids: set[str]) -> bytes:
        lines = original.decode("utf-8-sig").splitlines(keepends=True)
        entries = _read_entries([line.rstrip("\r\n") for line in lines])
        for task_id in sorted(task_ids):
            for done, _, number in entries[task_id].checks:
                if not done:
                    line = lines[number - 1]
                    offset = _CHECKBOX.match(line).start(1)
                    lines[number - 1] = line[:offset] + "x" + line[offset + 1:]
        encoding = "utf-8-sig" if original.startswith(b"\xef\xbb\xbf") else "utf-8"
        return "".join(lines).encode(encoding)

    @classmethod
    def prepare_commit(cls, path: Path, task_id: str, original: bytes, publication: dict) -> None:
        if path.is_symlink() or not path.is_file():
            raise ValueError("O checklist precisa ser um arquivo rastreado na worktree.")
        contents = path.read_bytes()
        if (contents.replace(b"\r\n", b"\n") != original.replace(b"\r\n", b"\n")
                or hashlib.sha256(original).hexdigest() != publication["before"]):
            raise ValueError("O checklist divergiu antes do commit da tarefa.")
        updated = cls._mark(contents, {task_id})
        publication["after"] = hashlib.sha256(updated).hexdigest()
        write_snapshot(path, updated)

    def publication(self, task_id: str) -> dict:
        original = self.checklist.read_bytes()
        self.validate({task_id}, allow_other_edits=True, contents=original)
        return {
            "path": str(self.checklist),
            "context": self._context,
            "before": hashlib.sha256(original).hexdigest(),
            "after": hashlib.sha256(self._mark(original, {task_id})).hexdigest(),
        }

    def recover_publication(self, task_id: str, publication: dict) -> None:
        contents = self.checklist.read_bytes()
        digest = hashlib.sha256(contents).hexdigest()
        if self._context != publication["context"] or digest not in (publication["before"], publication["after"]):
            raise ValueError("A fonte mudou após o preparo. Reconcilie o checklist antes de retomar.")
        if digest == publication["after"]:
            self.revision = self._revision()
            self._task_lines[task_id] = self._signatures(contents)[task_id]
        self.complete({task_id}, allow_other_edits=True, expected=contents)

    def complete(
        self, task_ids: set[str], *, allow_other_edits: bool = False, expected: bytes | None = None,
    ) -> None:
        original = self.checklist.read_bytes()
        if expected is not None and expected != original:
            raise ValueError("O checklist mudou durante a recuperação.")
        self.validate(task_ids, allow_other_edits=allow_other_edits, contents=original)
        updated = self._mark(original, task_ids)
        if updated == original and task_ids <= self.completed:
            return
        if updated != original:
            if self.checklist.read_bytes() != original:
                raise ValueError("Os documentos mudaram durante o lote. Rode novamente com a nova versão.")
            write_snapshot(self.checklist, updated)
            self.revision = self._revision()
            signatures = self._signatures(updated)
            self._task_lines.update({task_id: signatures[task_id] for task_id in task_ids})

        data = self._read()
        self.completed.update(task_ids)
        data[str(self.checklist)] = {"revision": self.revision, "completed": sorted(self.completed)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_snapshot(self.path, json.dumps(data, indent=2, ensure_ascii=False))

    def validate(
        self, task_ids: set[str], *, allow_other_edits: bool = False, contents: bytes | None = None,
    ) -> None:
        if not allow_other_edits and self.revision != self._revision():
            raise ValueError("Os documentos mudaram durante o lote. Rode novamente com a nova versão.")
        if allow_other_edits and self._context != self._revision(include_checklist=False):
            raise ValueError("A especificação ou o plano mudaram durante o lote.")
        current = self._signatures(self.checklist.read_bytes() if contents is None else contents)
        for task_id in task_ids:
            if task_id not in current or self._task_lines.get(task_id) != current[task_id]:
                raise ValueError(f"A linha da tarefa {task_id} mudou em {self.checklist}.")


def _expand_references(text: str, known: set[str]) -> set[str]:
    references = set()
    for first, last in _REFERENCE.findall(text.split("(", 1)[0]):
        if first not in known or (last and last not in known):
            raise PlanIssue(f"Dependência aponta para tarefa desconhecida: {first}{f'...{last}' if last else ''}", "unknown_dependency", tasks=[first if first not in known else last])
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
    path: Path, size: int | None, verify_cmd: str = "", *, completed: set[str] | None = None, strict: bool = False,
    infer_criteria: bool = False,
) -> list[Task]:
    """Seleciona até size tarefas, usando a ordem do documento para desempates."""
    if size is not None and size < 1:
        raise ValueError("--batch-size precisa ser maior que zero.")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    entries = _read_entries(lines, strict=strict)
    dependencies = _read_dependencies(lines, entries)
    completed = completed or set()
    pending = [
        task_id for task_id, entry in entries.items()
        if task_id not in completed and any(not done for done, _, _ in entry.checks)
    ]
    ready = set(entries) - set(pending)
    initially_ready = ready.copy()
    ordered = []
    while pending:
        next_task = next((task_id for task_id in pending if dependencies[task_id] <= ready), None)
        if next_task is None:
            raise PlanIssue(f"Dependências circulares ou bloqueadas no Spec Kit: {', '.join(pending)}", "cycle", tasks=pending)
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
        criteria = entry.criteria
        if infer_criteria and not verify_cmd and not criteria and len(entry.checks) > 1:
            criteria = [
                (f"C{index:02d}", description, number)
                for index, (done, description, number) in enumerate(entry.checks, 1) if not done
            ]
        tasks.append(Task(
            id=task_id,
            title=entry.title[:60],
            objective=objective,
            context_files=list(dict.fromkeys(
                [name for name in _FILE.findall(objective) if not name.lower().endswith(".md")] + shared
            )),
            document_references=document_names(objective),
            acceptance_cmd=verify_cmd,
            dependencies=sorted(dependencies[task_id] - initially_ready),
            origin=SourceReference(str(path), task_id, entry.line, lines[entry.line - 1]),
            source_format="speckit",
            original_text="\n".join(dict.fromkeys([
                lines[entry.line - 1], *(lines[number - 1] for _, _, number in entry.checks + entry.criteria),
                *(lines[number - 1] for fields in entry.readiness.values() for _, number in fields.values()),
            ])),
            criteria=[
                AcceptanceCriterion(
                    criterion_id, description, origin=SourceReference(str(path), task_id, number, lines[number - 1]),
                    **{name: value for name, (value, _) in entry.readiness.get(criterion_id.casefold(), {}).items()},
                )
                for criterion_id, description, number in criteria
            ],
        ))
    return tasks
