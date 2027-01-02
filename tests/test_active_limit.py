import pytest
from core.models import RunConfig, Task
from core.loop import OrchestratorLoop
from test_loop_decisions import deliver, isolated, CheckResult


def test_budget_stops_before_another_edit(tmp_path, isolated):
    isolated.config.max_retries = 5
    isolated.config.active_limit_sec = 1
    def edit(prompt):
        response = deliver(tmp_path, "product", "preserve")
        response.duration_sec = 2
        return response
    isolated.runner.run = edit
    isolated.verifier.run_command = lambda command: CheckResult(False, 1, "failure", 0)
    result = isolated.execute_task(Task("T01", "Example", "Example", acceptance_cmd="check"))
    assert result.diagnosis == "ACTIVE_LIMIT"
    assert len(result.attempts) == 1
    assert (tmp_path/"product").read_text() == "preserve"


def test_limit_contract():
    from harness import build_parser
    from core.run_options import resolve, catalog
    contract = catalog(build_parser())
    flags, rows = resolve(contract, "task", {}, {}, {"active":90})
    assert flags == ["--active-limit", "90"]
    assert not resolve(contract, "task", {}, {}, {})[0]
    with pytest.raises(ValueError):
        resolve(contract, "task", {}, {}, {"active":0})


@pytest.mark.parametrize("approved", [False, True])
def test_resume_clean_budget_pause(tmp_path, monkeypatch, approved):
    import json
    import sys
    from adapters.runner import AgentRunner, AgentResult
    from harness import main
    from test_isolated import _git

    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Evo Test")
    (tmp_path / "verify.py").write_text("from pathlib import Path\nassert Path('value').exists()")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    calls = []

    def run(self, prompt):
        planning = "Task decomposition" in prompt
        calls.append("plan" if planning else "edit")
        output = "{}"
        if planning:
            if approved or len(calls) > 1:
                output = json.dumps({"atomic": True})
        else:
            (self.repo_path / "value").write_text("ok")
            output = json.dumps(dict(status_proposto="alteracao_aplicada",
                                     arquivos_alterados=["value"], hipotese_ou_duvida=None))
        return AgentResult(True, 0, output, 120 if len(calls) == 1 else 0)

    monkeypatch.setattr(AgentRunner, "run", run)
    args = ["run", "--repo", str(tmp_path)]
    assert main(args + ["--isolated", "--task", "Somar", "--tdd", "--active-limit", "90",
                        "--verify", f'"{sys.executable}" verify.py', "--max-retries", "2",
                        "--agent-cmd", "fake {prompt_file}"]) == 1
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf-8"))
    assert state["reason"] == "ACTIVE_LIMIT"
    assert state["transition"] == "partial"
    assert main(args + ["--resume", journal.stem]) == 0
    assert main(args + ["--resume", journal.stem]) == 0
    assert calls == ["plan"] * (1 if approved else 2) + ["edit"]
    assert (tmp_path / "value").read_text() == "ok"
