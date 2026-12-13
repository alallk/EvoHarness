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
