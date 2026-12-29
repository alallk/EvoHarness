"""MEL-22 — planos simulados em uma tarefa independente do projeto observado."""
import json
import subprocess
from unittest.mock import Mock

import pytest

from adapters.runner import AgentResult, AgentRunner
from core.loop import OrchestratorLoop
from core.models import RunConfig, Task
from harness import main


ITEM = dict(row=1, name="Result", target=None, kind="interface", availability="new")
BAD_KIND = json.dumps({"atomic": True, "deliveries": [ITEM]})
BAD_LAYOUT = json.dumps({"atomic": True, "units": [[1]]})
VALID = '{"atomic":true,"deliveries":[]}'


def simulate(tmp_path, responses, limit=150, task=None):
    prompts = []
    outputs = iter(responses)

    def run(prompt):
        prompts.append(prompt)
        output = next(outputs)
        return output if isinstance(output, AgentResult) else AgentResult(True, 0, output, 1)

    runner = Mock(command_template="fake", repo_path=tmp_path, run=run)
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True, decompose=True, max_retries=limit), runner=runner)
    loop.verifier.snapshot_tree = lambda: "unchanged"
    attempts = []
    passed = loop._plan_task(task or Task("T01", "Result", "Create Result"), attempts)
    return passed, attempts, prompts


def run_cli(tmp_path, monkeypatch, responses, limit):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    source = "- [ ] T01 Create Result\n"
    (tmp_path / "tasks.md").write_text(source)
    (tmp_path / ".gitignore").write_text(".harness/\n")
    git("add", ".")
    git("commit", "-qm", "baseline")
    base = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    prompts = []
    outputs = iter(responses)

    def run(self, prompt, *args, **kwargs):
        prompts.append(prompt)
        output = next(outputs)
        if self.on_output:
            self.on_output(output)
        return AgentResult(True, 0, output, 1)

    monkeypatch.setattr(AgentRunner, "run", run)
    code = main(["run", "--repo", str(tmp_path), "--isolated", "--speckit", "tasks.md",
                 "--tdd", "--non-interactive", "--max-retries", str(limit),
                 "--agent-cmd", 'fake "{prompt_file}"'])
    assert code == 1
    assert git("rev-parse", "HEAD") == base and not git("status", "--porcelain")
    assert (tmp_path / "tasks.md").read_text() == source
    directory = tmp_path / ".harness"
    journal, = (directory / "state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf8"))
    report = json.loads((directory / "run_log.json").read_text(encoding="utf8"))["results"][0]
    assert state["transition"] == "blocked" and report["status"] == "BLOCKED"
    assert state["reason"] == report["diagnosis"]
    assert len(prompts) == len(state["attempts"]) == len(report["attempts"])
    assert all("Task decomposition" in prompt for prompt in prompts)
    for attempt in state["attempts"]:
        assert attempt["phase"] == "planning" and attempt["tree"] == tree
        assert attempt["decomposition"] is None and not attempt["passed"]
    return state, report, prompts


def test_alternating_invalid_plans_preserve_checkout_and_pending_task(tmp_path, monkeypatch):
    state, report, prompts = run_cli(tmp_path, monkeypatch, [BAD_KIND, BAD_LAYOUT] * 2, 4)
    assert report["diagnosis"] == "PLANNING_FORMAT"
    assert len(prompts) == 4
    assert ["kind" in a["error_output"] for a in state["attempts"]] == [True, False] * 2
    assert all(a["stage_failed"] == "planning_format" for a in report["attempts"])


def test_rejection_evidence_is_bounded_and_safe_in_both_logs(tmp_path, monkeypatch, capsys):
    secret = "never-persist-this-value"
    injected = json.dumps({"atomic": True, "deliveries": [dict(ITEM, kind=secret)], "api_key": secret})
    broken = '{"password":"' + secret + '", "data":' + ("[" * 2000)
    oversized = json.dumps({"atomic": True, "extra": secret, "deliveries": [ITEM] * 200})
    state, report, prompts = run_cli(tmp_path, monkeypatch, [injected, broken, oversized], 3)
    for entry in (state, report):
        evidence = [item["planning_rejection"] for item in entry["attempts"]]
        assert [e["field"] for e in evidence] == ["deliveries[0].kind", "json", "deliveries[0].kind"]
        assert all(0 < len(e["sample"]) <= 384 and e["reason"] for e in evidence)
        assert "kind" in evidence[0]["sample"]
        assert evidence[-1]["truncated"]
    assert state["attempts"][0]["planning_rejection"] == report["attempts"][0]["planning_rejection"]
    assert secret not in json.dumps([state, report, prompts])
    assert secret not in capsys.readouterr().out


def test_old_attempts_and_non_format_errors_do_not_require_samples(tmp_path):
    from core.models import AttemptRecord

    assert AttemptRecord(**{"attempt": 1, "passed": False}).planning_rejection is None
    _, attempts, _ = simulate(tmp_path, [AgentResult(False, 125, BAD_KIND, 1), VALID], limit=2)
    assert [a.stage_failed for a in attempts] == ["planning_agent", ""]
    assert all(a.planning_rejection is None for a in attempts)


def test_rejected_field_points_to_the_invalid_delivery_not_the_first(tmp_path):
    item = dict(ITEM, kind="type")
    plan = json.dumps({"atomic": True, "deliveries": [item, dict(item, availability="invalid")]})
    _, attempts, _ = simulate(tmp_path, [plan, BAD_LAYOUT], limit=2)
    assert [a.planning_rejection["field"] for a in attempts] == ["deliveries[1].availability", "plan"]


def test_both_prompt_examples_are_valid_complete_plans():
    from core.decomposition import planned_criteria, planning_prompt

    task = Task("T01", "Result", "Create Result, publish it", constraints=["Keep API"])
    prompt = planning_prompt(task)
    examples = [json.loads(line) for line in prompt.splitlines() if line.startswith("{")][:-1]
    assert [set(example) for example in examples] == [{"atomic", "deliveries"}, {"shared", "units", "deliveries"}]
    for example in examples:
        planned_criteria(task, example)
    assert 'kind' in prompt and all(kind in prompt for kind in ("type", "value", "both", "unknown"))
    assert json.loads(prompt.splitlines()[-1])["constraints"] == ["Keep API"]


def test_repair_retains_both_rejections_and_original_rows(tmp_path):
    ok, attempts, prompts = simulate(tmp_path, [BAD_KIND, BAD_LAYOUT, VALID])
    assert ok and len(prompts) == 3
    assert "deliveries[0].kind" in prompts[-1] and "atomic" in attempts[1].error_output
    assert all(a.error_output in prompts[-1] for a in attempts[:2])
    assert len({p.splitlines()[-1] for p in prompts}) == 1
    assert "interface" not in prompts[-1].split("Previous plan rejected")[-1]


def test_multiline_plans_must_validate_the_outer_object(tmp_path):
    good = '{\n "atomic": true,\n "deliveries": [\n' + json.dumps(dict(ITEM, kind="type")) + '\n ]\n}'
    bad = '{\n "unexpected":\n{"atomic":true}\n}'
    ok, attempts, _ = simulate(tmp_path, [bad, "Model banner\n```json\n" + good + "\n```"])
    assert ok and len(attempts) == 2
    assert attempts[0].planning_rejection["field"] == "plan"
    assert attempts[1].decomposition == json.loads(good)


@pytest.mark.parametrize("pattern", [
    [BAD_KIND], [BAD_KIND, BAD_LAYOUT], [BAD_KIND, BAD_LAYOUT, "bad JSON"],
    ["bad JSON", BAD_KIND, BAD_LAYOUT, "{}"],
])
def test_cycle_stops_after_three_periods_even_with_150_calls_available(tmp_path, pattern):
    passed, attempts, prompts = simulate(tmp_path, pattern * 150)
    assert not passed and len(prompts) == 3 * len(pattern)
    assert attempts[-1].stage_failed == "planning_cycle"
    assert attempts[-1].planning_rejection["cycle"] == {"period": len(pattern), "repetitions": 3}
    assert all(a.phase == "planning" and not a.passed for a in attempts)


def test_cycle_diagnosis_and_recovery_guidance_reach_cli_and_journal(tmp_path, monkeypatch, capsys):
    state, report, prompts = run_cli(tmp_path, monkeypatch, [BAD_KIND, BAD_LAYOUT] * 75, 150)
    assert report["diagnosis"] == "PLANNING_CYCLE" and len(prompts) == 6
    assert state["attempts"][-1]["planning_rejection"]["cycle"]["period"] == 2
    assert "planning_rejection" in capsys.readouterr().out


@pytest.mark.parametrize("replies", [
    [BAD_KIND, BAD_KIND],
    [BAD_KIND, BAD_LAYOUT] * 2,
    [BAD_KIND, BAD_KIND, AgentResult(False, 124, "timeout", 1), BAD_KIND],
    [json.dumps({"atomic": True, "deliveries": [dict(ITEM, kind=k)]}) for k in ("a", "b", "c", "d")],
])
def test_recoverable_rejections_and_changed_evidence_allow_progress(tmp_path, replies):
    passed, attempts, _ = simulate(tmp_path, [*replies, VALID])
    assert passed and len(attempts) == len(replies) + 1
    assert attempts[-1].passed and attempts[-1].planning_rejection is None


def test_canonical_plan_equivalence_and_task_boundary(tmp_path):
    reordered = json.dumps({"deliveries": [ITEM], "atomic": True}, indent=2)
    _, attempts, _ = simulate(tmp_path, [BAD_KIND, reordered] * 5, 10)
    assert len(attempts) == 3
    passed, attempts, _ = simulate(tmp_path, [BAD_KIND] * 2, 2)
    assert not passed and len(attempts) == 2 and attempts[-1].stage_failed == "planning_format"


@pytest.mark.parametrize("response", [
    '[1,\n{"atomic":true}\n]',
    '{"atomic":false,"atomic":true}',
    '{"atomic":true},',
])
def test_invalid_outer_syntax_cannot_authorize_a_phase(tmp_path, response):
    ok, attempts, _ = simulate(tmp_path, [response], limit=1)
    assert not ok and attempts[0].planning_rejection["field"] == "json"


def test_corrected_plan_hands_off_to_test_before_implementation(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)

    git("init")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    (tmp_path / "tasks.md").write_text("- [ ] T01 Create Result in value.txt\n")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "value.txt").write_text("old")
    git("add", ".")
    git("commit", "-qm", "base")
    plans = iter([BAD_KIND, BAD_LAYOUT, VALID])

    def run(self, prompt, *args, **kwargs):
        if "Task decomposition" in prompt:
            return AgentResult(True, 0, next(plans), 1)
        if "Test-first phase" in prompt:
            name = "tests/acceptance/T01.py"
            path = self.repo_path / name
            path.parent.mkdir(parents=True)
            path.write_text("from pathlib import Path\nassert Path('value.txt').read_text() == 'Result'\n")
        else:
            name = "value.txt"
            (self.repo_path / name).write_text("Result")
        return AgentResult(True, 0, json.dumps(dict(status_proposto="alteracao_aplicada",
                                                    arquivos_alterados=[name], hipotese_ou_duvida=None)), 1)

    monkeypatch.setattr(AgentRunner, "run", run)
    assert main(["run", "--repo", str(tmp_path), "--isolated", "--speckit", "tasks.md", "--tdd",
                 "--non-interactive", "--max-retries", "3", "--agent-cmd", 'fake "{prompt_file}"']) == 0
    journal, = (tmp_path / ".harness/state").glob("*.json")
    attempts = json.loads(journal.read_text(encoding="utf8"))["attempts"]
    assert [a["phase"] for a in attempts] == ["planning"] * 3 + ["test_first", "implementation"]
    assert [a["passed"] for a in attempts] == [False, False, True, True, True]
    assert attempts[3]["red_check_outcome"] == "BEHAVIOR_FAILURE"
    assert attempts[2]["retry_memory"]["included"] == [2, 1]
    assert all(a["retry_memory"]["included"] == [] for a in attempts[3:])
    assert (tmp_path / "value.txt").read_text() == "Result"
    assert "[x] T01" in (tmp_path / "tasks.md").read_text()


@pytest.mark.parametrize("plan,field", [
    ({"shared": "not a list", "units": [[1]]}, "shared"),
    ({"atomic": False}, "atomic"),
    ({"atomic": True, "deliveries": [dict(ITEM, row=7)]}, "deliveries[0].row"),
])
def test_rejection_identifies_invalid_field(tmp_path, plan, field):
    _, attempts, _ = simulate(tmp_path, [json.dumps(plan)], limit=1)
    assert attempts[0].planning_rejection["field"] == field


def test_row_repair_uses_the_source_without_echoing_untrusted_symbol(tmp_path):
    task = Task("T01", "Result", "Create the file: Result")
    from core.decomposition import planned_criteria
    from core.planning_recovery import PlanError

    with pytest.raises(PlanError, match="row 2"):
        planned_criteria(task, {"atomic": True, "deliveries": [dict(ITEM, kind="type")]})
    with pytest.raises(PlanError) as error:
        planned_criteria(task, {"atomic": True, "deliveries": [dict(ITEM, name="not-a-real-name")]})
    assert "not-a-real-name" not in str(error.value)


def test_symbol_candidates_only_reach_repair_prompt(tmp_path):
    task = Task("T01", "Export", "Create in `lib/file.ext`: `Entry`, `EntryState` and `Entry`")
    bad = json.dumps({"atomic": True, "deliveries": [dict(ITEM, name="Invented", kind="type")]})
    good = json.dumps({"atomic": True, "deliveries": [dict(ITEM, row=2, name="Entry", kind="type")]})
    passed, attempts, prompts = simulate(tmp_path, [bad, good], task=task)
    assert passed and len(attempts) == 2
    assert "symbol_candidates" not in prompts[0]
    context = json.loads(prompts[1].splitlines()[-1])
    assert context["symbol_candidates"] == [[2, "Entry"], [3, "EntryState"], [4, "Entry"]]
    assert "Invented" not in prompts[1]
    assert "EntryState" not in json.dumps(attempts[0].planning_rejection)


def test_symbol_hints_preserve_errors_and_context_budget():
    from core.decomposition import planning_prompt

    task = Task("T01", "Export", " ".join(f"`Item{i}`" for i in range(30)))
    error = "deliveries[0].kind: invalid\ndeliveries[1].name: invalid"
    full = planning_prompt(task, error)
    assert len(json.loads(full.splitlines()[-1])["symbol_candidates"]) == 24
    small = planning_prompt(task, error, budget=len(full) - 1)
    assert error in small and "symbol_candidates" not in small
    assert "symbol_candidates" not in planning_prompt(task, error.splitlines()[0])
    assert "symbol_candidates" not in planning_prompt(Task("T02", "Export", "Create `src/x`"), error)
