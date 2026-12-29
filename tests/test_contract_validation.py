"""Contrato público experimental. O resultado é observado sem chamar modelos."""

import copy
import json
from pathlib import Path
import re

import pytest

from adapters.speckit_batch import plan_speckit_batch
from core.contracts import validate_contract


ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = (ROOT / "docs/contrato-publico-minimo.md").read_text(encoding="utf8")
GOOD, INCOMPLETE, CONFLICT = [
    json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", DOCUMENT, re.S)
]


def check(proposal, reference=GOOD, constraints=()):
    return validate_contract(proposal, task_id="T01", unit_id="U01",
                             criteria=["C01", "C02", "C03"],
                             constraints=constraints, reference=reference)


def test_documented_examples_and_no_implicit_approval():
    candidate = copy.deepcopy(GOOD)
    candidate["cases"].reverse()
    before = copy.deepcopy(candidate)
    assert check(candidate).status == "valid"
    assert candidate == before
    assert check(GOOD, None).status == "review"
    assert check(INCOMPLETE).status == "invalid"
    assert "interface.access" in str(check(INCOMPLETE).issues)
    assert check(CONFLICT).status == "contradiction"
    assert "C02" in str(check(CONFLICT).issues)


@pytest.mark.parametrize("path,value", [
    ("task_id", "T99"), ("unit_id", "X"), ("interface", []),
    ("interface.operation", " "), ("interface.availability", "maybe"),
    ("interface.target", None), ("inputs", {}), ("cases", []),
    ("constraints", [42]), ("questions", ["C88: unknown?"]),
    ("questions", ["C01: "]), ("questions", None), ("extra", True),
])
def test_invalid_fields(path, value):
    proposal = copy.deepcopy(GOOD)
    obj = proposal
    *parents, key = path.split(".")
    for parent in parents:
        obj = obj[parent]
    obj[key] = value
    result = check(proposal)
    assert result.status == "invalid"
    assert path in str(result.issues)


@pytest.mark.parametrize("field,item", [
    ("inputs", None), ("inputs", {"name": "x", "domain": "text", "required": 1}),
    ("inputs", GOOD["inputs"][0]), ("cases", []),
    ("cases", {"criterion": "OTHER", "when": "a", "returns": 0}),
    ("cases", {"criterion": "C01", "when": " ", "returns": 0}),
    ("cases", {"criterion": "C01", "when": "a"}),
    ("cases", {"criterion": "C01", "when": "a", "returns": 0, "effect": "b"}),
    ("cases", {"criterion": "C01", "when": "a", "error": ""}),
    ("cases", {"criterion": "C01", "when": "a", "returns": float("nan")}),
])
def test_invalid_nested_contract(field, item):
    proposal = copy.deepcopy(GOOD)
    proposal[field].append(item)
    assert check(proposal).status == "invalid"


@pytest.mark.parametrize("proposal", [None, "{}", [], {}, False])
def test_reject_non_contract(proposal):
    assert check(proposal).status == "invalid"


def test_missing_obligations_are_identified_before_semantic_review():
    candidate = copy.deepcopy(GOOD)
    candidate["cases"].pop()
    result = check(candidate, None, ["preserve existing behavior"])
    assert result.status == "missing"
    assert "C03" in str(result.issues) and "preserve existing behavior" in str(result.issues)


def test_conflicting_cases_across_criteria_and_boolean_is_not_zero():
    candidate = copy.deepcopy(GOOD)
    candidate["cases"].append({"criterion": "C01", "when": "score < 0", "returns": False})
    assert check(candidate, None).status == "contradiction"


def test_natural_language_uncertainty_and_missing_decisions_need_review():
    proposal = copy.deepcopy(GOOD)
    proposal["questions"] = ["C01: Which interface?"]
    assert check(proposal).status == "review"
    proposal = copy.deepcopy(GOOD)
    proposal["cases"][1]["when"] = "negative score"
    assert check(proposal).status == "review"
    proposal = copy.deepcopy(GOOD)
    proposal["cases"].pop(1)
    assert check(proposal).status == "missing"
    proposal = copy.deepcopy(GOOD)
    proposal["cases"][1]["returns"] = 20
    assert check(proposal).status == "contradiction"
    proposal = copy.deepcopy(GOOD)
    proposal["interface"]["operation"] = "anotherName"
    assert check(proposal).status == "review"


def test_reference_must_be_trusted_and_consistent():
    with pytest.raises(ValueError):
        check(GOOD, CONFLICT)
    with pytest.raises(ValueError):
        validate_contract(GOOD, task_id="T01", unit_id="U01", criteria=[])


@pytest.mark.parametrize("folder", sorted((ROOT / "benchmarks/contracts").glob("T*")))
def test_each_fixture_requires_both_original_criteria(folder):
    task, = plan_speckit_batch(folder / "base/tasks.md", 1, strict=True, infer_criteria=True)
    proposal = copy.deepcopy(GOOD)
    proposal["task_id"] = task.id
    proposal["cases"] = proposal["cases"][:1]
    result = validate_contract(proposal, task_id=task.id, unit_id="U01",
                               criteria=[c.id for c in task.criteria])
    assert result.status == "missing" and "C02" in str(result.issues)


def test_constraints_duplicate_evidence_and_unchanged_contract():
    proposal = copy.deepcopy(GOOD)
    proposal["constraints"] = ["preserve API"]
    assert check(proposal).status == "review"
    proposal["cases"].append(dict(proposal["cases"][0]))
    assert check(proposal, copy.deepcopy(proposal), ["preserve API"]).status == "valid"


def test_effect_and_return_may_coexist_and_need_review():
    proposal = copy.deepcopy(GOOD)
    proposal["cases"].append({"criterion": "C01", "when": "score < 0", "effect": "record event"})
    assert check(proposal).status == "review"


def test_alternative_text_requires_review_instead_of_assuming_contradiction():
    proposal = copy.deepcopy(GOOD)
    proposal["cases"][0]["effect"] = "callable named export"
    assert check(proposal).status == "review"


def test_missing_constraint_in_reference_comparison_is_not_approved():
    reference = copy.deepcopy(GOOD)
    reference["constraints"] = ["preserve API"]
    assert check(GOOD, reference).status == "missing"


def test_duplicate_contradictory_cases_cannot_be_hidden_by_a_compatible_effect():
    proposal = copy.deepcopy(CONFLICT)
    proposal["cases"].insert(1, {"criterion": "C01", "when": "module is loaded", "returns": True})
    assert check(proposal).status == "contradiction"
