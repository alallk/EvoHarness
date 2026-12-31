"""Controles independentes sobre uma candidata Git sem escrever na árvore do agente."""
from dataclasses import replace
from pathlib import Path
import re

from adapters.task_acceptance import preserves_cases, registered_adapters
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


def _mutations(repo, paths, description, contract):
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
            if adapter.supports and not adapter.supports(repo):
                continue
            if adapter.mutations:
                for label, mutated in adapter.mutations(name, content, description):
                    yield name, label, mutated, False
            if contract and adapter.equivalents:
                for label, equivalent in adapter.equivalents(name, content, description, contract):
                    yield name, label, equivalent, True


def check_sensitivity(repo, verifier, guard, task, tree, paths, validation, *, report=None, generated=False):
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
        contract = " ".join([task.title, task.objective, *task.constraints, *task.preserve,
                             *(text for c in task.acceptance_criteria() for text in (c.description, c.observable, c.interface))])
        for name, label, contents, equivalent in _mutations(repo, paths, description, contract if generated else ""):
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
            kind = "equivalent" if equivalent else "mutation"
            key = f"{kind}:{criterion.id}:{label}"
            if report and equivalent:
                report(tr(f"[{criterion.id}] Verificando estrutura equivalente de {label}.",
                          f"[{criterion.id}] Checking equivalent structure for {label}."))
            elif report:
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
            if equivalent and probe.passed:
                continue
            if probe.functional_failure and not probe.test_execution_error and not probe.environment_failure:
                if equivalent:
                    message = tr(f"[{criterion.id}] O aceite rejeitou uma estrutura equivalente de {label} em {name}.",
                                 f"[{criterion.id}] Acceptance rejected an equivalent structure for {label} in {name}.")
                    inconclusive(criterion.id, message)
                    validation.weak_controls.append({"criterion": criterion.id, "target": label, "kind": "equivalent"})
                    failures.append(message)
                continue
            if not probe.passed:
                validation.failed_stage = "control_error"
                validation.error = f"[{criterion.id}] Controle inconclusivo em {name} ({label}).\n{probe.output}"
                inconclusive(criterion.id, validation.error)
                validation.timed_out = probe.exit_code == 124
                return
            validation.weak_controls.append({"criterion": criterion.id, "target": label, "kind": "missing"})
            message = f"[{criterion.id}] O aceite passou sem {label} em {name}."
            inconclusive(criterion.id, message)
            failures.append(message)
    if failures:
        validation.failed_stage = "weak_acceptance"
        validation.error = "\n".join(failures)


def check_line_endings(verifier, guard, task, tree, paths, validation, *, reviewed=None):
    """Só autoriza revisão após duas comparações em cópias independentes."""
    if not validation.passed or not paths:
        return None
    pair = reviewed or verifier.checkout_line_endings(tree, paths)
    if not pair:
        return None
    name, source, original = pair
    checkout = "CRLF" if original == "LF" else "LF"
    contract = " ".join([task.title, task.objective, *task.constraints, *task.preserve,
                         *(text for c in task.acceptance_criteria() for text in (c.description, c.observable, c.interface))])
    exact = re.search(r"\b(?:lf|crlf|eol|bytes?|newline|line endings?|finais de linha|final de linha|fim de linha|quebras? de linha)\b|\\[rn]", contract, re.I)
    for criterion in task.acceptance_criteria():
        if not criterion.required or criterion.human_review or not criterion.acceptance_cmd:
            continue

        def run(label, control=None):
            with guard():
                result = verifier.run_command_in_tree(criterion.acceptance_cmd, tree, control=control)
            key = f"line_endings:{criterion.id}:{label}"
            validation.durations[key] = validation.durations.get(key, 0) + result.duration_sec
            return result

        baseline = run(checkout)
        if baseline.passed and not reviewed:
            continue
        alternate = run(original, (name, source))
        original_output = next((item.output for item in validation.criteria if item.criterion_id == criterion.id), "")
        if (baseline.passed and alternate.passed and preserves_cases(original_output, alternate.output)
                and preserves_cases(original_output, baseline.output)):
            continue

        def functional(result):
            return result.functional_failure and not result.test_execution_error and not result.environment_failure

        confirmed = False
        if not reviewed and functional(baseline) and alternate.passed:
            repeat = run(checkout)
            confirmed = (functional(repeat) and preserves_cases(baseline.output, repeat.output)
                         and run(original, (name, source)).passed)
        validation.failed_stage = "line_endings" if confirmed else "control_error"
        validation.missing_required_evidence = True
        message = (f"[{criterion.id}] {name}: {original}={alternate.exit_code}, {checkout}={baseline.exit_code}. "
                   + (tr("O resultado do aceite muda entre LF e CRLF.", "LF and CRLF change the acceptance result.")
                      if confirmed else tr("Comparação inconclusiva no checkout.", "Inconclusive checkout comparison.")))
        validation.error = message + "\n" + (alternate.output if baseline.passed else baseline.output)
        validation.criteria[:] = [
            replace(item, status="INCONCLUSIVE", output=message + "\n" + item.output)
            if item.criterion_id == criterion.id else item for item in validation.criteria
        ]
        return pair if confirmed and not exact else None
    return None
