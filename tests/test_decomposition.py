from dataclasses import replace

import pytest

from core.decomposition import planned_criteria, planning_prompt
from core.models import AcceptanceCriterion, Task


def test_shared_context_and_order_preserve_all_obligations():
    task = Task("T01", "Entrega", "Enviar em `a,b`: resumo (id, nome), detalhes.")
    plan = {"shared": [1], "units": [[3], [2]]}
    steps = planned_criteria(task, plan)
    assert [(step.id, step.description) for step in steps] == [
        ("C01", "Enviar em `a,b`: detalhes."),
        ("C02", "Enviar em `a,b`: resumo (id, nome),"),
    ]
    assert task.criteria == []
    assert "detalhes" in planning_prompt(task)


@pytest.mark.parametrize("plan", [
    None, {}, {"atomic": 1}, {"atomic": True, "command": "other"},
    {"units": [], "shared": []}, {"units": [[1], []], "shared": []},
    {"units": [[1], [2]], "shared": [1]}, {"units": [[1]], "shared": []},
    {"units": [[True], [2]], "shared": []}, {"units": [[1], [3]], "shared": []},
    {"units": [[1]] * 13, "shared": []}, {"units": [[1], [2]], "shared": [], "run": "other"},
])
def test_incomplete_or_untrusted_plan_is_rejected(plan):
    with pytest.raises(ValueError):
        planned_criteria(Task("T", "Entrega", "A, B"), plan)


def test_explicit_checks_remain_mandatory_and_cannot_be_combined():
    check = AcceptanceCriterion("A", "Primeiro e segundo", "verify", interface="api")
    review = AcceptanceCriterion("B", "Revisar", human_review=True)
    task = Task("T", "Entrega", "Objetivo", criteria=[check, review])
    assert planned_criteria(task, {"atomic": True}) == [check, review]
    with pytest.raises(ValueError):
        planned_criteria(task, {"shared": [], "units": [[1, 3], [2]]})
    with pytest.raises(ValueError):
        planned_criteria(task, {"shared": [1], "units": [[2], [3]]})
    units = planned_criteria(task, {"shared": [], "units": [[1], [2], [3]]})
    assert units[-2:] == [review, check]
    assert [unit.id for unit in units[:2]] == ["A-U01", "A-U02"]
    assert all(unit.interface == "api" and not unit.acceptance_cmd for unit in units[:2])
    for changed in (replace(check, human_review=True), replace(check, required=False)):
        with pytest.raises(ValueError):
            planned_criteria(replace(task, criteria=[changed, review]), {"shared": [], "units": [[1], [2], [3]]})


@pytest.mark.parametrize("recovery", [False, True])
def test_unit_test_prompt_requires_action_to_produce_result(tmp_path, recovery):
    from core.context import ContextBuilder
    from core.models import RunConfig

    task = Task("T01-C01", "Entrega", "Publicar mensagem")
    prompt = ContextBuilder(tmp_path).build(
        task, RunConfig(agent_cmd="agent"), test_first=True, guided_step=True, scope_recovery=recovery,
    )
    assert "Set up only the initial conditions" in prompt
    assert "never assign the expected result" in prompt


@pytest.mark.parametrize("layout", [{"atomic": True}, {"shared": [], "units": [[2], [1]]}])
def test_delivery_metadata_preserves_source_and_execution_order(layout):
    task = Task("T01", "Entrega", "Criar Result em api, atualizar publish")
    deliveries = [
        dict(row=1, target="api", name="Result", kind="type", availability="new"),
        dict(row=2, target=None, name="publish", kind="value", availability="existing"),
    ]
    prompt = planning_prompt(task)
    assert "deliveries" in prompt and "runtime" in prompt and "unknown" in prompt
    for kind in ("type", "both", "unknown"):
        deliveries[0].update(kind=kind, availability="unknown")
        assert planned_criteria(task, dict(layout, deliveries=deliveries)) == planned_criteria(task, layout)


@pytest.mark.parametrize("change", [
    {"row": True}, {"row": 0}, {"row": 2}, {"kind": "interface"}, {"kind": []},
    {"availability": False}, {"name": "Res"}, {"name": "Missing"}, {"name": None},
    {"target": "other"}, {"target": ""}, {"command": "run"},
])
def test_untrusted_delivery_is_rejected(change):
    task = Task("T01", "Entrega", "Criar Result em api")
    item = dict(row=1, target="api", name="Result", kind="type", availability="new")
    with pytest.raises(ValueError, match="deliveries"):
        planned_criteria(task, {"atomic": True, "deliveries": [{**item, **change}]})


@pytest.mark.parametrize("bad", [None, {}, [None], [{}], "duplicate"])
def test_invalid_delivery_collection_is_rejected(bad):
    item = dict(row=1, target=None, name="Result", kind="type", availability="new")
    if bad == "duplicate":
        bad = [item, dict(item, kind="value")]
    with pytest.raises(ValueError, match="deliveries"):
        planned_criteria(Task("T01", "Entrega", "Criar Result"), {"atomic": True, "deliveries": bad})


def test_public_symbols_can_share_a_target_in_the_objective():
    task = Task("T01", "Entrega", "Criar em `src/public.api`.", criteria=[
        AcceptanceCriterion("C01", "Expor Result, publish"),
    ])
    items = [
        dict(row=1, name="Result", target="src/public.api", kind="type", availability="new"),
        dict(row=2, name="publish", target="src/public.api", kind="value", availability="existing"),
    ]
    plan = {"atomic": True, "deliveries": items}
    assert planned_criteria(task, plan) == task.criteria
    assert plan["deliveries"] == items
    for partial in ("public.api", "src/public"):
        with pytest.raises(ValueError, match="target"):
            planned_criteria(task, dict(plan, deliveries=[dict(items[0], target=partial)]))
    assert planned_criteria(task, {"atomic": True, "deliveries": []}) == task.criteria


def test_planner_keeps_quoted_names_and_ignores_empty_rows():
    import json

    criterion = AcceptanceCriterion("A", "\nCriar `Report, Summary`:\n")
    task = Task("T", "Entrega", "Publicar", criteria=[criterion])
    data = json.loads(planning_prompt(task).splitlines()[-1])
    assert data["objective"] == "Publicar"
    assert data["rows"] == [[1, "A", "Criar `Report, Summary`:"]]
    assert planned_criteria(task, {"shared": [], "units": [[1]], "deliveries": []}) == [criterion]


def test_planner_rejects_unit_id_that_would_shadow_an_existing_criterion():
    task = Task("T", "Entrega", "Publicar", criteria=[
        AcceptanceCriterion("A", "Result, Report"), AcceptanceCriterion("a-u01", "Summary"),
    ])
    with pytest.raises(ValueError, match="conflicts"):
        planned_criteria(task, {"shared": [], "units": [[1], [2], [3]], "deliveries": []})
