"""Validação experimental de contratos já decodificados de JSON, sem executar expressões."""

from dataclasses import dataclass
import json
from typing import Literal


@dataclass(frozen=True)
class ContractResult:
    status: Literal["valid", "invalid", "missing", "contradiction", "review", "unresolved"]
    issues: tuple[str, ...] = ()


_FIELDS = {"task_id", "unit_id", "interface", "inputs", "cases", "constraints", "questions"}
_INTERFACE = {"target", "operation", "access", "availability"}
_OUTCOMES = {"returns", "effect", "error"}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _fields(obj, required, prefix=""):
    return [f"{prefix}{key}: missing or unexpected field" for key in sorted(required ^ obj.keys())]


def _shape(obj, task_id, unit_id, criteria):
    if not isinstance(obj, dict):
        return ["Expected a JSON object"]
    issues = _fields(obj, _FIELDS)
    for key, expected in (("task_id", task_id), ("unit_id", unit_id)):
        if obj.get(key) != expected:
            issues.append(f"{key}: expected {expected}")
    interface = obj.get("interface")
    if not isinstance(interface, dict):
        issues.append("interface: expected object")
    else:
        issues.extend(_fields(interface, _INTERFACE, "interface."))
        for key in sorted(_INTERFACE & interface.keys()):
            if not _text(interface[key]):
                issues.append(f"interface.{key}: expected nonempty text")
        if interface.get("availability") not in ("new", "existing"):
            issues.append("interface.availability: expected new or existing")

    for key in ("cases", "inputs", "constraints", "questions"):
        if not isinstance(obj.get(key), list):
            issues.append(f"{key}: expected array")
    if issues:
        return issues
    if not obj["cases"]:
        issues.append("cases: expected at least one case")
    for key in ("constraints", "questions"):
        for i, value in enumerate(obj[key]):
            if not _text(value):
                issues.append(f"{key}[{i}]: expected nonempty text")
            elif key == "questions":
                identity, _, question = value.partition(":")
                if identity not in criteria or not question.strip():
                    issues.append(f"questions[{i}]: expected criterion ID followed by ': question'")

    names = set()
    for i, item in enumerate(obj["inputs"]):
        if (not isinstance(item, dict) or item.keys() != {"name", "domain", "required"}
                or not _text(item["name"]) or not _text(item["domain"])
                or type(item["required"]) is not bool):
            issues.append(f"inputs[{i}]: expected name, domain and boolean required")
        elif item["name"].strip() in names:
            issues.append(f"inputs[{i}]: duplicate name")
        else:
            names.add(item["name"].strip())

    for i, case in enumerate(obj["cases"]):
        if (not isinstance(case, dict) or not _text(case.get("criterion"))
                or case["criterion"] not in criteria or not _text(case.get("when"))
                or len(case) != 3 or len(_OUTCOMES & case.keys()) != 1):
            issues.append(f"cases[{i}]: expected known criterion, when and exactly one outcome")
            continue
        key, = _OUTCOMES & case.keys()
        if key != "returns" and not _text(case[key]):
            issues.append(f"cases[{i}].{key}: expected nonempty text")
        try:
            json.dumps(case[key], allow_nan=False, sort_keys=True)
        except (ValueError, TypeError):
            issues.append(f"cases[{i}].{key}: expected JSON value")
    return issues


def _outcome(case):
    key, = _OUTCOMES & case.keys()
    # JSON distingue false de 0 mesmo dentro de listas e objetos.
    return key, json.dumps(case[key], sort_keys=True, allow_nan=False)


def _rules(obj):
    return {(case["criterion"], case["when"].strip()): _outcome(case) for case in obj["cases"]}


def _ambiguous(left, right):
    # Efeitos podem acompanhar retornos. Descrições diferentes podem ser paráfrases.
    return ("effect" in (left[0], right[0]) or
            (left[0] == right[0] and left[1].startswith('"') and right[1].startswith('"')))


def _inspect(obj, task_id, unit_id, criteria, constraints):
    issues = _shape(obj, task_id, unit_id, criteria)
    if issues:
        return ContractResult("invalid", tuple(issues))

    missing = [f"Missing criterion {key}" for key in criteria
               if not any(c["criterion"] == key for c in obj["cases"])]
    missing.extend(f"Missing constraint: {text}" for text in constraints if text not in obj["constraints"])
    if missing:
        return ContractResult("missing", tuple(missing))

    review = list(obj["questions"])
    seen = {}
    for case in obj["cases"]:
        when = case["when"].strip()
        result = _outcome(case)
        criterion = case["criterion"]
        previous = seen.setdefault(when, {})
        for other, origin in previous.items():
            if result == other:
                continue
            if _ambiguous(result, other):
                review.append(f"{origin}, {criterion}: check outcomes for {when!r}")
            else:
                message = f"{origin}, {criterion}: incompatible outcomes for {when!r}"
                return ContractResult("contradiction", (message,))
        previous[result] = criterion
    if review:
        return ContractResult("review", tuple(review))
    return None


def validate_contract(proposal: object, *, task_id: str, unit_id: str,
                      criteria: list[str] | tuple[str, ...],
                      constraints: list[str] | tuple[str, ...] = (),
                      reference: dict | None = None) -> ContractResult:
    """Compare one proposal with trusted source IDs and an optional independently approved contract."""
    if (not _text(task_id) or not _text(unit_id) or not isinstance(criteria, (list, tuple))
            or not criteria or not all(map(_text, criteria)) or len(set(criteria)) != len(criteria)
            or not isinstance(constraints, (list, tuple)) or not all(map(_text, constraints))):
        raise ValueError("Invalid task, unit, criteria or constraints supplied by the caller")
    source = (task_id, unit_id, criteria, constraints)
    if reference is not None and (failure := _inspect(reference, *source)):
        raise ValueError(f"Invalid reference: {failure.issues}")
    if failure := _inspect(proposal, *source):
        return failure
    if reference is None:
        return ContractResult("review", ("Independent semantic review required",))

    expected, actual = _rules(reference), _rules(proposal)
    changes = []
    for criterion, when in sorted(expected.keys() & actual.keys()):
        if expected[criterion, when] != actual[criterion, when]:
            if _ambiguous(expected[criterion, when], actual[criterion, when]):
                changes.append(f"{criterion}: outcome for {when!r}")
            else:
                return ContractResult("contradiction", (f"{criterion}: different outcome for {when!r}",))
    missing = expected.keys() - actual.keys()
    extra = actual.keys() - expected.keys()
    for criterion, when in sorted(missing):
        if not any(key == criterion for key, _ in extra):
            return ContractResult("missing", (f"{criterion}: missing case {when!r}",))
    changes.extend(key for key in ("interface", "inputs") if reference[key] != proposal[key])
    absent = set(reference["constraints"]) - set(proposal["constraints"])
    if absent:
        return ContractResult("missing", tuple(f"Missing constraint: {item}" for item in sorted(absent)))
    if set(reference["constraints"]) != set(proposal["constraints"]):
        changes.append("constraints")
    if missing or extra:
        changes.append("cases")
    if changes:
        return ContractResult("review", ("Check differences in " + ", ".join(changes),))
    return ContractResult("valid")


def validate_behaviors(proposal, *, criteria):
    """Check coverage by ID only. Meaning always requires independent review."""
    ids = tuple(criteria)
    if not ids or not all(map(_text, ids)) or len(set(ids)) != len(ids):
        raise ValueError("Expected unique nonempty source IDs")
    if not isinstance(proposal, dict):
        return ContractResult("invalid", ("Expected a JSON object",))
    issues = _fields(proposal, {"target", "behaviors", "questions"})
    if not _text(proposal.get("target")):
        issues.append("target: expected nonempty text")
    questions = proposal.get("questions")
    if not isinstance(questions, list) or not all(map(_text, questions)):
        issues.append("questions: expected a list of nonempty strings")
    behaviors = proposal.get("behaviors")
    if not isinstance(behaviors, dict) or not all(map(_text, behaviors.values())):
        issues.append("behaviors: expected an object with nonempty string values")
    elif behaviors.keys() - set(ids):
        issues.append("Use only these behavior keys: " + ", ".join(ids))
    if issues:
        return ContractResult("invalid", tuple(issues))
    missing = [key for key in ids if key not in behaviors]
    if missing:
        return ContractResult("missing", ("Missing behaviors: " + ", ".join(missing),))
    if questions:
        return ContractResult("unresolved", tuple(questions))
    return ContractResult("review", ("Independent semantic review required",))
