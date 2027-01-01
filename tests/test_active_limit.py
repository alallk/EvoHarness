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
