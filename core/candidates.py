"""Seleção de checkpoints locais sem executar comandos vindos do diário."""
import json
import re
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import Path

from adapters.protected_paths import PROTECTED_DIRECTORIES
from adapters.task_acceptance import new_test_has_assertion
from adapters.verifier import Verifier
from core.decomposition import planned_criteria
from core.models import Task
from core.loop import OriginalCheckoutChanged


@dataclass
class Candidate:
    execution_id: str
    tree: str
    task: Task
    plan: dict | None
    tests: dict[str, str]
    commands: dict[str, str]


def previous_runs(journal: Path, current: dict):
    paths = sorted(
        (path for path in journal.parent.glob("*.json") if path != journal and not path.is_symlink()),
        key=lambda path: (path.stat().st_mtime_ns, path.name), reverse=True,
    )
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            continue
        keys = ("task_sha256", "original_branch", "base", "source_sha256", "input_publication")
        if all(data.get(key) == current[key] for key in keys):
            yield path.stem, data


def _tree(value) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", value))


def _candidate(worker, task, key, data, directory, *, position=None):
    tree = data.get("checkpoint")
    if not _tree(tree) or not re.fullmatch("[a-f0-9]{32}", key):
        return None
    path = directory / key
    if not path.is_dir() or path.resolve() != path or not (path / ".git").is_file():
        return None
    # Compare o índice e os arquivos sem executar git add na worktree antiga.
    old = Verifier(path)
    base = data["base"]
    if (old.git_output("symbolic-ref", "--short", "HEAD").strip() != f"evoharness/{key}"
            or old.git_output("rev-parse", "HEAD").strip() != base
            or old.git_output("diff", "--cached", "--name-only", tree, "--")
            or old.git_output("diff", "--name-only", "--")
            or old.git_output("ls-files", "--others", "--exclude-standard")):
        return None
    attempts = data["attempts"]
    if position is not None:
        if not 1 <= position <= len(attempts):
            return None
        attempts = attempts[:position]
        selected = attempts[-1]
        if selected.get("phase") not in ("implementation", "revalidation"):
            return None
        tree = selected.get("tree")
        if not _tree(tree):
            return None
    last = next((a for a in reversed(attempts) if a.get("tree") == tree), None)
    if not last or last["phase"] not in ("implementation", "test_first", "revalidation"):
        return None
    if not last.get("passed") and last.get("stage_failed") not in (
        "agent_format", "acceptance", "verify_suite", "validation_timeout", "fast_check",
    ):
        return None
    verifier = worker.verifier
    config = worker.config
    if verifier.git_output("cat-file", "-t", tree).strip() != "tree":
        return None
    paths = verifier.changed_paths(base, tree)
    if (not paths or len(paths) > config.max_changed_files
            or verifier.changed_lines(base, tree) > config.max_changed_lines):
        return None
    for name in paths:
        if any(part.casefold() in (*PROTECTED_DIRECTORIES, ".harness", ".git") for part in Path(name).parts):
            return None
        if task.allowed_paths and not any(fnmatchcase(name, pattern) for pattern in task.allowed_paths):
            return None
    plan = data.get("decomposition")
    if plan is not None:
        if not config.decompose and plan != {"atomic": True}:
            return None
        if sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest() != data.get("plan_sha256"):
            return None
        task = replace(task, criteria=planned_criteria(task, plan))
        if task.criteria:
            task.auto_acceptance = True
    elif config.decompose:
        plan = {"atomic": True}
    tests = dict(data.get("reused_tests", {}))
    tests.update({a["task_id"]: a["tree"] for a in attempts if a["phase"] == "test_first" and a["passed"]})
    expected = {f"{task.id}-{c.id}" for c in task.criteria if c.required and not c.human_review and not c.acceptance_cmd}
    if not task.criteria and not task.acceptance_cmd:
        expected.add(task.id)
    if not set(tests) <= expected or (expected and not tests):
        return None
    if last["phase"] == "test_first" and not last["passed"]:
        return None
    for red_tree in set(tests.values()):
        if not _tree(red_tree) or verifier.git_output("cat-file", "-t", red_tree).strip() != "tree":
            return None
    if verifier.git_output("diff", "--no-renames", "--name-only", "--diff-filter=MDT", base, tree, "--", "tests/"):
        return None
    return Candidate(key, tree, task, plan, tests, {})


def _check_tests(worker, candidate, base):
    verifier = worker.verifier
    # Descobrir os comandos no checkout novo. Nunca importar a allowlist da rodada anterior.
    for task_id, red_tree in candidate.tests.items():
        paths = {p for p in verifier.changed_paths(base, red_tree) if p.startswith("tests/")}
        if not paths or paths & verifier.changed_paths(red_tree, candidate.tree):
            return False
        if not new_test_has_assertion(worker.repo_path, paths, task_id):
            return False
        command = worker._discover_acceptance(task_id, paths=paths, trace_assertions=True)
        objective = next((c.description for c in candidate.task.criteria
                          if f"{candidate.task.id}-{c.id}" == task_id), candidate.task.objective)
        check = replace(candidate.task, id=task_id, objective=objective, acceptance_cmd=command)
        deliveries = (candidate.plan or {}).get("deliveries")
        context = {"deliveries": deliveries} if deliveries else {}
        passed, *_ = worker._confirm_red(check, changed_paths=paths, candidate_tree=red_tree, **context)
        if not passed:
            return False
        candidate.commands[task_id] = command
    return True


def restore_candidate(worker, task, journal, state, *, selected=None, review=None):
    verifier = worker.verifier
    base = state["base"]
    run, _, index = (selected or "").partition(":")
    selection = {"position": int(index)} if index else {}
    for key, data in previous_runs(journal, state):
        if data.get("transition") == "completed":
            break
        if selected and key != run:
            continue
        if data.get("transition") not in ("partial", "blocked", "interrupted"):
            continue
        try:
            candidate = _candidate(worker, task, key, data, worker.repo_path.parent, **selection)
        except (OSError, RuntimeError, KeyError, ValueError, AttributeError, TypeError):
            continue
        if not candidate:
            continue
        if selected:
            from core.redaction import redact
            changes = verifier.git_output("diff", "--no-ext-diff", "--no-textconv", "--stat",
                                          base, candidate.tree, "--")
            question = redact(
                f"Tarefa {task.id} | execução {selected} | árvore {candidate.tree}\n{changes}\n"
                "Restaurar em nova área isolada e revalidar? A execução poderá chamar o agente "
                "e publicar se o aceite passar. Recusar encerra a tarefa."
            )
            if not review or not review(question):
                raise ValueError("Restauração cancelada antes de aplicar a candidata.")
        allowed = verifier.allowed_commands.copy() if verifier.allowed_commands is not None else None
        accepted = False
        try:
            verifier.restore_tree(candidate.tree)
            if verifier.snapshot_tree() != candidate.tree:
                continue
            try:
                accepted = _check_tests(worker, candidate, base)
            except OriginalCheckoutChanged:
                raise
            except (OSError, ValueError):
                continue
        finally:
            if not accepted:
                verifier.allowed_commands = allowed
                verifier.restore_tree(base)
        if accepted:
            return candidate
        if selected:
            raise ValueError("A candidata não passou pela conferência da árvore ou dos testes.")
    if selected:
        raise ValueError("Candidata incompatível ou indisponível. Confira o ID, a tarefa e a base.")
    return None


def recover_budget_tests(worker, task, state):
    """Confere o teste preservado e a falha original antes de pular a autoria."""
    expected = {f"{task.id}-{c.id}" for c in task.criteria
                if c.required and not c.human_review and not c.acceptance_cmd}
    if not task.criteria and not task.acceptance_cmd:
        expected.add(task.id)
    tests = dict(state.get("reused_tests", {}))
    for attempt in state.get("attempts", []):
        if attempt.get("phase") == "test_first" and attempt.get("passed"):
            tests[attempt["task_id"]] = attempt.get("tree")
    if not tests:
        return
    if not set(tests) <= expected or not all(_tree(tree) for tree in tests.values()):
        raise ValueError("Os testes preservados divergem do plano da tarefa.")
    candidate = Candidate("", state["checkpoint"], task, state.get("decomposition"), tests, {})
    if not _check_tests(worker, candidate, state["base"]):
        raise ValueError("Não foi possível confirmar a falha original dos testes preservados.")
    worker.reused_commands = candidate.commands
    worker.reused_acceptance = {key: (state["base"], tree) for key, tree in tests.items()}
    if task.id in candidate.commands:
        task.acceptance_cmd = candidate.commands[task.id]
