"""Controles independentes sobre uma candidata Git sem escrever na árvore do agente."""
from dataclasses import replace
from pathlib import Path
import re

from adapters.task_acceptance import registered_adapters
from adapters.protected_paths import PROTECTED_DIRECTORIES
from core.locale import tr


def unexpected_artifacts(task, verifier, base, paths):
    """Respeita arquivos rastreados e entregas nomeadas explicitamente no contrato."""
    description = "\n".join([task.objective, *(c.description for c in task.criteria)])
    suspects = set()
    for name in paths:
        path = Path(name)
        leaf = path.name.casefold()
        temporary = leaf.endswith((".tmp", ".temp", ".swp", ".bak", "~"))
        scratch = path.parent == Path("tests") and (
            (leaf.startswith(".") and leaf not in {".gitignore", ".gitkeep", ".gitattributes"})
            or (leaf.endswith(".txt") and (verifier.repo_path / name).is_file()
                and not (verifier.repo_path / name).is_symlink()
                and (verifier.repo_path / name).stat().st_size == 0)
        )
        if not (temporary or scratch):
            continue
        if name in task.allowed_paths or re.search(r"(?<![\w./-])" + re.escape(name) + r"(?![\w./-])", description):
            continue
        suspects.add(name)
    if not suspects:
        return []
    tracked = verifier.git_output("--literal-pathspecs", "ls-tree", "-r", "--name-only", "-z",
                                  base, "--", *sorted(suspects))
    return sorted(suspects.difference(tracked.split("\0")))


def _mutations(repo, paths, description):
    for name in sorted(paths):
        relative = Path(name)
        if any(part.casefold() in (*PROTECTED_DIRECTORIES, ".git", ".harness", "tests", "..")
               for part in relative.parts):
            continue
        path = repo / relative
        if (relative.is_absolute() or path.resolve() != path or not path.is_file()
                or path.stat().st_size > 1_048_576):
            continue
        content = path.read_bytes()
        for adapter in registered_adapters():
            if adapter.mutations and (not adapter.supports or adapter.supports(repo)):
                for label, mutated in adapter.mutations(name, content, description):
                    yield name, label, mutated


def check_sensitivity(repo, verifier, guard, task, tree, paths, validation, *, report=None):
    """Só uma falha funcional na cópia alterada comprova sensibilidade."""
    if not validation.passed:
        return

    def inconclusive(criterion_id, message):
        validation.missing_required_evidence = True
        for i, item in enumerate(validation.criteria):
            if item.criterion_id == criterion_id:
                validation.criteria[i] = replace(item, status="INCONCLUSIVE",
                                                 output=message + "\n" + item.output)

    failures = []
    for criterion in task.acceptance_criteria():
        if not criterion.required or criterion.human_review or not criterion.acceptance_cmd:
            continue
        description = criterion.description
        checked = False
        for name, label, contents in _mutations(repo, paths, description):
            if contents is None:
                validation.failed_stage = "control_error"
                validation.error = (
                    f"[{criterion.id}] " + tr(
                        f"Não foi possível verificar {label} em {name}. Confira a grafia exata e a declaração do campo.",
                        f"Could not verify {label} in {name}. Check the exact spelling and field declaration.",
                    )
                )
                inconclusive(criterion.id, validation.error)
                return
            key = f"mutation:{criterion.id}:{label}"
            if report:
                report(tr(f"[{criterion.id}] Verificando se o aceite detecta a ausência de {label} em {name}.",
                          f"[{criterion.id}] Checking whether the test detects missing {label} in {name}."))
            if not checked:
                with guard():
                    baseline = verifier.run_command_in_tree(criterion.acceptance_cmd, tree)
                validation.durations[f"control:{criterion.id}"] = baseline.duration_sec
                if not baseline.passed:
                    validation.failed_stage = "control_error"
                    validation.error = f"[{criterion.id}] Falha na cópia sem mutação.\n{baseline.output}"
                    inconclusive(criterion.id, validation.error)
                    validation.timed_out = baseline.exit_code == 124
                    return
                checked = True
            with guard():
                probe = verifier.run_command_in_tree(criterion.acceptance_cmd, tree, control=(name, contents))
            validation.durations[key] = probe.duration_sec
            if probe.functional_failure and not probe.test_execution_error and not probe.environment_failure:
                continue
            if not probe.passed:
                validation.failed_stage = "control_error"
                validation.error = f"[{criterion.id}] Controle inconclusivo em {name} ({label}).\n{probe.output}"
                inconclusive(criterion.id, validation.error)
                validation.timed_out = probe.exit_code == 124
                return
            message = f"[{criterion.id}] O aceite passou sem {label} em {name}."
            inconclusive(criterion.id, message)
            failures.append(message)
    if failures:
        validation.failed_stage = "weak_acceptance"
        validation.error = "\n".join(failures)
