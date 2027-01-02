import pytest
from core.models import Task, TaskResult
from harness import _build_run_config, build_parser
from test_loop_decisions import isolated


def config(repo, settings, *flags):
    args = build_parser().parse_args(["run", "--tasks-file", "tasks.json", "--agent-cmd", "fake {prompt_file}", "--verify", "check", *flags])
    return _build_run_config(args, repo, settings)


@pytest.mark.parametrize("settings,flags,delay", [
    ({}, [], 30), ({"task_delay_sec": 7}, [], 7),
    ({"task_delay_sec": 10}, ["--task-delay", "0"], 0),
    ({"task_delay_sec": 1}, ["--task-delay", "5"], 5),
])
def test_batch_delay(tmp_path, isolated, monkeypatch, settings, flags, delay):
    isolated.config.task_delay_sec = config(tmp_path, settings, *flags).task_delay_sec
    events = []
    monkeypatch.setattr("core.loop.time.sleep", events.append)

    def execute(task):
        events.append(task.id)
        return TaskResult(task.id, task.title, "PASSED")

    isolated.execute_task = execute
    tasks = [Task(i, i, i) for i in ("T01", "T02")]
    isolated.run_all(tasks)
    assert events == ["T01", *([delay] if delay else []), "T02"]
    events.clear()
    isolated.run_all(tasks[:1])
    assert events == ["T01"]


def test_delay_interrupt(tmp_path, isolated, monkeypatch):
    def stop(seconds):
        raise KeyboardInterrupt

    isolated.config.task_delay_sec = 3
    monkeypatch.setattr("core.loop.time.sleep", stop)
    calls = []

    def execute(task):
        calls.append(task.id)
        return TaskResult(task.id, task.title, "PASSED")

    isolated.execute_task = execute
    results = isolated.run_all([Task(i, i, i) for i in ("A", "B", "C")])
    assert calls == ["A"]
    assert results[-1].status == "INTERRUPTED"


@pytest.mark.parametrize("value", [-1, True, "1", 1.5])
def test_invalid_delay(tmp_path, value):
    with pytest.raises(ValueError, match="task_delay_sec"):
        config(tmp_path, {"task_delay_sec": value})
