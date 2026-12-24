"""Verificação da CT05 com respostas gravadas e sem chamadas ao modelo."""
import json
from pathlib import Path

import pytest

from scripts import benchmark_planner as planner
from adapters.runner import AgentResult


def test_planner_uses_only_public_input_and_distinguishes_review_from_approval(tmp_path):
    project = tmp_path / "project"
    (project / ".opencode/agents").mkdir(parents=True)
    (project / ".opencode/agents/evo-planner.md").write_text("Plan only.")
    (project / "opencode.json").write_text('{"model":"ollama/qwen3.5-dev"}')
    output = tmp_path / "output"
    calls = []

    def run(repo, prompt):
        assert not (repo / "reference").exists() and not (repo / "check.py").exists()
        assert (repo / "capacity.py").exists()
        assert "C01" in prompt and "C02" in prompt
        calls.append(prompt)
        if len(calls) == 1:
            return AgentResult(True, 0, "invalid", 1)
        assert "JSON" in prompt
        data = dict(task_id="T06", unit_id="U01", inputs=[], constraints=[], questions=[],
                    interface=dict(target="capacity.py", operation="allowed", access="Python", availability="existing"),
                    cases=[dict(criterion=c, when=c, returns=True) for c in ("C01", "C02")])
        return AgentResult(True, 0, json.dumps(data), 2)

    row = planner.evaluate("T06", project, output, run)
    assert row["status"] == "review" and row["agent_calls"] == 2
    assert row["duration_sec"] == 3 and row["tokens"] is None
    assert len(set(calls)) == 2
    assert (output / row["run_id"] / "2.json").exists()
    assert json.loads((output / "resultados.jsonl").read_text()) == row
    retry = planner.evaluate("T06", project, output, run, row["run_id"], "Missing arguments")
    assert "Missing arguments" in calls[-1] and len(calls) == 3
    assert retry["attempt"] == 3 and retry["agent_calls"] == 1
    with pytest.raises(ValueError):
        planner.evaluate("T06", project, output, run, row["run_id"], "again")


@pytest.mark.parametrize("exit_code", [0, 124])
def test_three_failures_end_without_approval(tmp_path, exit_code):
    (tmp_path / ".opencode/agents").mkdir(parents=True)
    (tmp_path / ".opencode/agents/evo-planner.md").write_text("Plan only.")
    (tmp_path / "opencode.json").write_text('{"model":"ollama/qwen3.5-dev"}')
    def run(repo, prompt):
        return AgentResult(exit_code == 0, exit_code, "{}", 1)
    row = planner.evaluate("T01", tmp_path, tmp_path / "out", run)
    assert row["agent_calls"] == 3 and row["status"] == "failed"


@pytest.mark.parametrize("field,expected", [
    ({"access": {"moduleStyle": "ESM"}}, "interface.access"),
    ({"target": "unrelated.js"}, "exact target"),
])
def test_invalid_access_or_wrong_target_cannot_reach_semantic_review(tmp_path, field, expected):
    (tmp_path / ".opencode/agents").mkdir(parents=True)
    (tmp_path / ".opencode/agents/evo-planner.md").write_text("Plan only.")
    (tmp_path / "opencode.json").write_text('{"model":"ollama/qwen3.5-dev"}')
    response = dict(task_id="T01", unit_id="U01", inputs=[], constraints=[], questions=[],
                    interface=dict(target="score.js", operation="limit", access="ESM", availability="new") | field,
                    cases=[dict(criterion=c, when=c, returns=True) for c in ("C01", "C02")])
    prompts = []

    def run(repo, prompt):
        prompts.append(prompt)
        return AgentResult(True, 0, json.dumps(response), 1)

    row = planner.evaluate("T01", tmp_path, tmp_path / "out", run)
    assert row["status"] == "failed" and len(prompts) == 3
    assert expected in prompts[1] and expected in prompts[2]


def test_response_rejects_markdown_and_multiple_objects():
    assert planner.parse_response("\033[0m\n> evo-planner · qwen3.5-dev\n{}") == {}
    for text in ["```json\n{}\n```", "{}\n{}"]:
        with pytest.raises(ValueError):
            planner.parse_response(text)


@pytest.mark.parametrize("target", [
    "Tela inicial do jogo, opção de entrada",
    "Guia de instalação, seção de requisitos",
    "Agendamento diário de manutenção",
    "GET /items",
])
def test_behavior_contract_does_not_require_code(target):
    from core.contracts import validate_behaviors
    proposal = {"target": target, "behaviors": {"A": "Observed outcome"}, "questions": []}
    assert validate_behaviors(proposal, criteria=["A"]).status == "review"


@pytest.mark.parametrize("change,status", [
    ({"target": {}}, "invalid"),
    ({"behaviors": ["one"]}, "invalid"),
    ({"behaviors": {"C01": "OK"}}, "missing"),
    ({"behaviors": {"C01": "OK", "C02-empty": "error"}}, "invalid"),
    ({"behaviors": {"C01": " ", "C02": "ok"}}, "invalid"),
    ({"questions": ["C01: Which option?"]}, "unresolved"),
    ({"questions": [None]}, "invalid"),
    ({"files": {}}, "invalid"),
])
def test_behavior_contract_rejects_incomplete_or_invented_obligations(change, status):
    from core.contracts import validate_behaviors
    proposal = {"target": "Screen", "behaviors": {"C01": "Yes", "C02": "No"}, "questions": []}
    result = validate_behaviors(proposal | change, criteria=["C01", "C02"])
    assert result.status == status and result.issues


def test_behavior_contract_requires_source_ids_and_unique_json_keys():
    from core.contracts import validate_behaviors
    with pytest.raises(ValueError):
        validate_behaviors({}, criteria=[])
    with pytest.raises(ValueError):
        planner.parse_response('{"behaviors":{"C01":"yes","C01":"no"}}')
    assert validate_behaviors([], criteria=["A"]).status == "invalid"

def test_behavior_retry_keeps_source_identity_and_isolates_protocols(tmp_path):
    (tmp_path / ".opencode/agents").mkdir(parents=True)
    (tmp_path / ".opencode/agents/evo-planner.md").write_text("Plan only.")
    (tmp_path / "opencode.json").write_text('{"model":"ollama/qwen3.5-dev"}')
    prompts = []
    output = tmp_path / "results"

    def run(repo, prompt):
        prompts.append(prompt)
        behaviors = {"C01": "First outcome"}
        if len(prompts) == 2:
            behaviors["C02"] = "Second outcome"
        proposal = dict(target="Public action", behaviors=behaviors, questions=[])
        return AgentResult(True, 0, json.dumps(proposal), 1)

    row = planner.evaluate("T01", tmp_path, output, run, protocol="v2")
    assert row["status"] == "review" and row["agent_calls"] == 2
    assert "Missing behaviors: C02" in prompts[1]
    contract = json.loads((output / row["run_id"] / "contract.json").read_text())
    assert (contract["task_id"], contract["unit_id"]) == ("T01", "U01")
    with pytest.raises(ValueError):
        planner.evaluate("T01", tmp_path, output, run, retry=row["run_id"], feedback="Check", protocol="v1")
    assert len(prompts) == 2


@pytest.mark.parametrize("scenario,filename,exists", [
    ("T01", "score.js", False), ("T05", "labels.js", True), ("T10", "duration.py", True),
])
def test_v3_preserves_source_when_agent_omits_path(tmp_path, scenario, filename, exists):
    (tmp_path / planner.PROFILE).parent.mkdir(parents=True)
    (tmp_path / planner.PROFILE).write_text("Read only")
    (tmp_path / "opencode.json").write_text(json.dumps({"model": planner.MODEL}))
    proposal = dict(target="Public operation", behaviors={"C01": "A", "C02": "B"}, questions=[])

    def run(repo, prompt):
        assert filename in prompt and "task_id" not in prompt
        return AgentResult(True, 0, json.dumps(proposal), 1)

    row = planner.evaluate(scenario, tmp_path, tmp_path / "out", run, protocol="v3")
    assert row["status"] == "review"
    folder = tmp_path / "out" / row["run_id"]
    contract = json.loads((folder / "contract.json").read_text(encoding="utf8"))
    assert contract["proposal"] == proposal
    source = contract["source"]
    assert source["task_id"] == scenario and source["unit_id"] == "U01"
    assert source["paths"] == {filename: exists}
    assert source["availability"] == "unknown"
    lines = (planner.ROOT / "benchmarks/contracts" / scenario / "base/tasks.md").read_text(encoding="utf8").splitlines()
    assert list(source["criteria"]) == ["C01", "C02"]
    for key, item in source["criteria"].items():
        assert lines[item["line"] - 1].endswith(f"[{key}]: {item['description']}")


def test_v3_keeps_non_file_target_and_rejects_agent_source_override(tmp_path):
    from core.models import Task
    task = Task(id="X", title="Menu", objective="Open menu", constraints=["Offline"])
    source = planner.source_context(task, "U01", tmp_path)
    assert source["paths"] == {} and source["constraints"] == ["Offline"]
    assert source["availability"] == "unknown"
    proposal = dict(target="Menu", behaviors={"A": "Open"}, questions=[])
    for key in ("source", "files", "availability", "task_id"):
        assert planner.validate_behaviors(proposal | {key: "changed"}, criteria=["A"]).status == "invalid"
