from dataclasses import asdict
import pytest
from core.models import RunConfig, Task
from harness import build_parser, _build_run_config


def test_calibration_decisions():
    from core.calibration import decide
    cfg = RunConfig(agent_cmd="agent --model test", timeout_sec=100, auto_calibration=True)
    tasks = [Task("A", "One", "one", acceptance_cmd="check")]
    history = []
    for i in range(6):
        decide(cfg, tasks, history)
        history.append(dict(run_id=str(i), config=asdict(cfg), results=[dict(
            task_id="A", status="PASSED", attempts=[dict(
                phase="implementation", agent_called=True, agent_exit_code=124 if i < 2 else 0,
                agent_duration_sec=100 if i < 2 else 95, passed=True,
                reported_model="test", task_id="A")])]))
    decide(cfg, tasks, history[:4])
    assert cfg.calibration["implementation"]["effective"] == 100
    decide(cfg, tasks, history)
    decision = cfg.calibration["implementation"]
    assert decision["effective"] == 110 and decision["p90"] == 95 and decision["timeouts"] == 2
    assert cfg.calibration["planning"]["effective"] == 100
    history.append(dict(run_id="7", config=asdict(cfg), results=[dict(history[0]["results"][0], status="FAILED")]))
    decide(cfg, tasks, history)
    assert cfg.calibration["implementation"]["reason"] == "rollback"
    history[-1]["results"][0]["diagnosis"] = "ENVIRONMENT_UNAVAILABLE"
    decide(cfg, tasks, history)
    assert cfg.calibration["implementation"]["reason"] == "environment"
    tasks[0].acceptance_cmd = "other"
    decide(cfg, tasks, history)
    assert cfg.calibration["implementation"]["sample"] == 0


@pytest.mark.parametrize("flags,enabled,locked", [
    ([], True, False), (["--no-auto-calibration"], False, False),
    (["--auto-calibration", "--extend-timeout", "0"], True, True),
    (["--timeout", "75"], True, True),
])
def test_calibration_override(tmp_path, flags, enabled, locked):
    args = build_parser().parse_args(["run", "--task", "test", *flags])
    settings = dict(auto_calibration=True, agent_cmd="agent {prompt_file}", verify_suite="check")
    cfg = _build_run_config(args, tmp_path, settings)
    assert cfg.auto_calibration is enabled and cfg.explicit_timeout is locked
    assert settings["auto_calibration"] is True


def test_phase_timeout_restored(tmp_path, monkeypatch):
    from core.loop import OrchestratorLoop
    from core.calibration import decide
    cfg = RunConfig(timeout_sec=100, auto_calibration=True)
    decide(cfg, [], [])
    cfg.calibration["implementation"]["effective"] = 110
    loop = OrchestratorLoop(tmp_path, cfg)
    observed = []
    monkeypatch.setattr("core.skill_policy.invoke", lambda *args: observed.append(args[2].timeout_sec))
    for phase in ("implementation", "planning"):
        loop._call_agent(loop.runner, "prompt", [], phase)
        assert loop.runner.timeout_sec == 100
    assert observed == [110, 100]


def test_preview_explicit_override():
    from core.run_options import catalog, resolve
    contract = catalog(build_parser())
    flags, rows = resolve(contract, "task", {"auto_calibration": True}, {}, {"calibrate": False})
    assert flags == ["--no-auto-calibration"]
    flags, rows = resolve(contract, "task", {}, {}, {"calibrate": True, "extend": 0})
    assert "--auto-calibration" in flags
    assert next(r for r in rows if r["key"] == "calibrate")["suspended"]


def test_calibration_similar_tasks_require_same_checks_and_context():
    from core.calibration import decide
    cfg = RunConfig(agent_cmd="agent", auto_calibration=True)
    first = Task("A", "Title", "objective", acceptance_cmd="check")
    decide(cfg, [first], [])
    log = dict(run_id="one", config=asdict(cfg), results=[dict(task_id="A", status="PASSED",
               attempts=[dict(phase="implementation", agent_called=True, reported_model="local")])])
    second = Task("B", "Renamed", "objective", acceptance_cmd="check")
    decide(cfg, [second], [log])
    assert cfg.calibration["implementation"]["sample"] == 1
    cfg.slice_context = True
    decide(cfg, [second], [log])
    assert cfg.calibration["implementation"]["sample"] == 0


def test_phase_statistics_exclude_timeout_and_missing_values():
    from core.calibration import statistics_by_phase
    rows = [dict(phase="implementation", agent_called=True, agent_duration_sec=n, agent_exit_code=code,
                 validation_durations_sec={"acceptance": n}, stage_failed=failure)
            for n, code, failure in [(1, 0, ""), (3, 0, ""), (60, 124, "validation_timeout")]]
    stats = statistics_by_phase(rows)["implementation"]
    assert stats["agent"] == dict(sample=2, median=2, p90=3, timeouts=1)
    assert stats["validation:acceptance"]["median"] == 2
    assert stats["validation:acceptance"]["timeouts"] == 1
