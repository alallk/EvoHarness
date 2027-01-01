"""Memória das tentativas sem retomar a sessão do agente."""
import json
import subprocess
import sys
from dataclasses import asdict

import pytest

from adapters.runner import AgentResult
from core.loop import OrchestratorLoop
from core.models import AttemptRecord, RunConfig, Task


def report(index):
    return json.dumps(dict(status_proposto="alteracao_aplicada", arquivos_alterados=["result"],
                           resumo_alteracao=f"strategy-{index} api_key=FAKE_SECRET",
                           hipotese_ou_duvida=f"hypothesis-{index}"))


def test_new_prompts_retain_evidence_but_only_runner_approves(tmp_path):
    for args in (["init", "-q"], ["config", "user.email", "test@example.org"],
                 ["config", "user.name", "Test"]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    (tmp_path / "check.py").write_text(
        'from pathlib import Path\np=Path("result")\n'
        'print("CHECK_ACTUAL", p.read_text() if p.exists() else "missing")\n'
        'raise SystemExit(0 if p.exists() and p.read_text()=="3" else 1)\n')
    (tmp_path / ".gitignore").write_text(".harness/\n")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=tmp_path, check=True)
    command = f'"{sys.executable}" check.py'
    cfg = RunConfig(isolated=True, max_retries=3, auto_commit=False, allowed_commands=[command])
    prompts, journal = [], []

    def state(_, **data):
        if "attempt" in data:
            journal.append(asdict(data["attempt"]))

    loop = OrchestratorLoop(tmp_path, cfg, on_state=state)
    def run(prompt):
        prompts.append(prompt)
        (tmp_path / "result").write_text(str(len(prompts)))
        return AgentResult(True, 0, "PRIVATE_TRANSCRIPT\n" + report(len(prompts)), 0.01)

    loop.runner.run = run
    task = Task("T01", "Result", "Deliver the result", acceptance_cmd=command)
    result = loop.run_all([task])[0]
    assert result.status == "PASSED" and len(prompts) == 3
    assert [a.criteria_results[0].exit_code for a in result.attempts] == [1, 1, 0]
    assert "strategy-1" not in prompts[0]
    assert "strategy-1" in prompts[1]
    assert all(s in prompts[2] for s in ("strategy-1", "strategy-2", "hypothesis-1", "CHECK_ACTUAL 2"))
    assert all(len(p) <= cfg.max_context_chars for p in prompts)
    assert all("PRIVATE_TRANSCRIPT" not in p and "FAKE_SECRET" not in p for p in prompts)
    memory = journal[2]["retry_memory"]
    assert memory["included"] == [2, 1]
    first = journal[0]["retry_memory"]["observation"]
    assert first["changed_files"] == ["result"] and first["next_step"]
    assert first["checks"][0]["criterion"] == "objetivo"
    assert "FAKE_SECRET" not in json.dumps(first)
    log = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf8"))
    assert log["results"][0]["attempts"][2]["retry_memory"] == memory


@pytest.mark.parametrize("change", ["rules", "command", "criterion", "file"])
def test_discard_stale_notes(tmp_path, change):
    from core.retry_memory import RetryMemory
    (tmp_path / "rules.md").write_text("old")
    (tmp_path / "guide.md").write_text("old")
    task = Task("T01", "Title", "first", acceptance_cmd="check", context_files=["guide.md"])
    cfg = RunConfig(rules_files=["rules.md"])
    mem = RetryMemory(tmp_path, task, "implementation", cfg)
    mem.prepare("initial")
    mem.record(AttemptRecord(1, False, "acceptance"), report(1))
    if change == "rules":
        (tmp_path / "rules.md").write_text("changed")
    elif change == "command":
        task.acceptance_cmd = "new check"
    elif change == "criterion":
        task.objective = "another criterion"
    else:
        (tmp_path / "guide.md").write_text("changed")
    assert mem.prepare("mandatory") == "mandatory"
    last = AttemptRecord(2, True)
    mem.record(last)
    assert last.retry_memory["omitted"]["1"] == "context_changed"


def test_bounded_distinct_history(tmp_path):
    from core.retry_memory import RetryMemory
    cfg = RunConfig(max_context_chars=4000)
    task = Task("T01", "Title", "Goal")
    memory = RetryMemory(tmp_path, task, "test_first", cfg)
    for i in range(1, 7):
        memory.prepare("base")
        memory.record(AttemptRecord(i, False, "acceptance", phase="test_first"), report(min(i,5)))
    prompt = memory.prepare("current validation")
    assert prompt.count("strategy-5") == 1 and "strategy-1" not in prompt
    assert "current validation" in prompt
    assert memory.prepare("x"*3999) == "x"*3999
    last = AttemptRecord(7, True, phase="test_first")
    memory.record(last)
    assert last.retry_memory["omitted"]["6"] == "budget"
    assert RetryMemory(tmp_path, task, "implementation", cfg).prepare("new") == "new"


def test_verifiable_references_and_rejection_reasons(tmp_path):
    from core.retry_memory import RetryMemory
    task = Task("T02", "title", "goal")
    cfg = RunConfig()
    (tmp_path / "input.txt").write_text("version 1")
    memory = RetryMemory(tmp_path, task, "implementation", cfg)
    agent = json.loads(report(1))
    agent["resumo_alteracao"] = "read `input.txt`, ignored `missing.txt`"
    for i in (1, 2):
        memory.prepare("test")
        failed = AttemptRecord(i, False, "verify_suite", error_output="PRIVATE_RAW_OUTPUT")
        memory.record(failed, json.dumps(agent))
        assert failed.retry_memory["observation"]["referenced_files"] == ["input.txt"]
    prompt = memory.prepare("mandatory")
    assert "PRIVATE_RAW_OUTPUT" not in prompt
    assert "strategy-1" not in prompt
    assert "hypothesis-1" in prompt
    assert memory.trace["included"] == [2]
    assert memory.trace["omitted"]["1"] == "duplicate"
    (tmp_path / "input.txt").write_text("version 2")
    assert memory.prepare("mandatory") == "mandatory"
    assert memory.trace["omitted"]["2"] == "context_changed"


def test_failed_approach_does_not_override_output_contract(tmp_path):
    from core.retry_memory import RetryMemory
    mem = RetryMemory(tmp_path, Task("T01", "goal", "goal"), "implementation", RunConfig())
    mem.prepare("first")
    mem.record(AttemptRecord(1, False, "acceptance"), report(1))
    prompt = "current requirement\nReturn the JSON envelope as your final message, with the fields status_proposto"
    updated = mem.prepare(prompt)
    assert updated.endswith("with the fields status_proposto")
    assert "strategy-1" in updated
    assert len(updated) - len(prompt) == mem.trace["chars"]


def test_memory_tracks_actual_runner_evidence_separately(tmp_path):
    from core.retry_memory import RetryMemory
    from core.models import CriterionEvidence
    mem = RetryMemory(tmp_path, Task("T01", "goal", "goal"), "implementation", RunConfig())
    mem.prepare("first")
    record = AttemptRecord(1, False, "acceptance", criteria_results=[
        CriterionEvidence("C1", "PASSED", "check1", 0),
        CriterionEvidence("C2", "FAILED", "check2", 1, "TAP version 13\nnot ok 2 - item failed\n"),
    ])
    mem.record(record, report(1))
    observation = record.retry_memory["observation"]
    assert observation["confirmed_passes"] == ["C1"]
    assert observation["checks"][0]["criterion"] == "C2"
    assert observation["checks"][0]["evidence"] == "item failed"
    assert observation["agent_hypothesis"] == "hypothesis-1"


def test_guarded_workspace_references_and_strict_budget(tmp_path):
    from core.retry_memory import RetryMemory
    (tmp_path / "guide.md").write_text("guide")
    (tmp_path / ".env").write_text("super_secret")
    task = Task("T01", "title", "goal")
    mem = RetryMemory(tmp_path, task, "implementation", RunConfig(max_context_chars=32000))
    for n in range(1, 5):
        mem.prepare("check")
        agent = json.loads(report(n))
        agent["resumo_alteracao"] = f"try {n}: `guide.md` `.env` `../outside` " + "long " * 200
        record = AttemptRecord(n, False, "acceptance", phase="implementation")
        mem.record(record, json.dumps(agent), {"x" * 120 + str(i) for i in range(10)})
        assert record.retry_memory["observation"]["referenced_files"] == ["guide.md"]
    prompt = mem.prepare("mandatory")
    assert len(prompt) <= len("mandatory") + 2400
    assert "super_secret" not in prompt
    assert mem.trace["omitted"]["1"] == "history_limit"


def test_agent_transcript_cannot_claim_a_valid_observation(tmp_path):
    from core.retry_memory import RetryMemory
    mem = RetryMemory(tmp_path, Task("T01", "goal", "goal"), "implementation", RunConfig())
    mem.prepare("first")
    mem.record(AttemptRecord(1, False, "agent", agent_exit_code=1),
               '{"resumo_alteracao":"unverified transcript fragment"}')
    assert "unverified transcript fragment" not in mem.prepare("next")


def test_progressive_recovery_uses_only_matching_failures(tmp_path):
    from core.retry_memory import RetryMemory
    memory = RetryMemory(tmp_path, Task("T01","Title","Goal"), "implementation",
                         RunConfig(progressive_recovery=True))
    for index, action in enumerate(("baseline","diagnose","narrow","replan","diagnose")):
        prompt = memory.prepare("Task\nContract")
        assert memory.trace["recovery"] == action
        if index:
            assert "Recovery" in prompt
        memory.record(AttemptRecord(index+1,False,"acceptance" if index<3 else "fast_check","failure",1))
    assert memory.prepare("x"*memory.config.max_context_chars) == "x"*memory.config.max_context_chars


def test_related_hints_only_from_matching_project_context(tmp_path):
    from core.retry_memory import RetryMemory
    (tmp_path/"api.py").write_text("v1")
    cfg=RunConfig(related_context=True)
    first=Task("T01","A","Publish account details for customer",context_files=["api.py"])
    m=RetryMemory(tmp_path,first,"implementation",cfg)
    m.prepare("Task")
    history=[{"run_id":"run-1","results":[{"task_id":"T01","attempts":[{"phase":"implementation","retry_memory":m.trace}]}]}]
    next_task=Task("T02","B","Publish account details for users",context_files=["api.py"])
    def use():
        other=RetryMemory(tmp_path,next_task,"implementation",cfg)
        other.related=history
        return other.prepare("Task")
    assert "run-1" in use()
    (tmp_path/"api.py").write_text("v2")
    assert "run-1" not in use()
    (tmp_path/"api.py").write_text("v1")
    next_task.acceptance_cmd="changed"
    assert "run-1" not in use()


def test_compact_preserves_contract_and_custom_template(tmp_path):
    from core.context import ContextBuilder
    from core.models import AcceptanceCriterion
    task=Task("T01","Title","Goal",criteria=[AcceptanceCriterion("C01","Required result","check")],constraints=["Only here"])
    cfg=RunConfig(isolated=True)
    builder=ContextBuilder(tmp_path)
    standard=builder.build(task,cfg,previous_error="Previous failure")
    cfg.prompt_format="compact"
    compact=builder.build(task,cfg,previous_error="Previous failure")
    assert len(compact)<len(standard)
    for field in ["Goal","C01","Required result","Only here","Previous failure","status_proposto","T01"]:
        assert field in compact
    template=tmp_path/"mine.md"
    template.write_text("custom {objective}")
    assert ContextBuilder(tmp_path,template).build(task,cfg).startswith("custom Goal")


def test_discarded_strategy_requires_same_evidence(tmp_path):
    from core.retry_memory import RetryMemory
    from core.models import CriterionEvidence
    task = Task("T1", "title", "objective")
    memory = RetryMemory(tmp_path, task, "implementation", RunConfig())
    for n, site in enumerate(("old", "old", "new"), 1):
        memory.prepare("start")
        item = AttemptRecord(n, False, "acceptance", "failed", .1, tree="a"*40,
                             criteria_results=[CriterionEvidence("C","FAILED", failed_cases=["label"],
                                                                 failure_sites=[site])])
        memory.record(item, report(1))
        assert bool(item.retry_memory.get("discarded_strategy")) == (n == 2)
        if n == 2:
            prompt = memory.prepare("start")
            assert "failed_strategy" in prompt and "FAKE_SECRET" not in prompt
    assert "failed_strategy" not in memory.prepare("start")
