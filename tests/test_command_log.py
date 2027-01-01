import json
from pathlib import Path
import subprocess
import sys

import pytest

from core import command_log as log


@pytest.fixture(autouse=True)
def private(tmp_path, monkeypatch):
    monkeypatch.setattr(log, "HOME", tmp_path / "private")


def test_pair_reopen_and_isolation(tmp_path):
    with log.session(tmp_path) as run:
        log.stage("T01", "implementation", 2)
        first = log.begin("validation", "test --password secret731", tmp_path)
        log.finish(first, 0, "ok", "token=secret731")
        log.begin("git", ["git", "status"], tmp_path)
    one, two = log.read(tmp_path, run)
    assert one["exit"] == 0 and one["seconds"] >= 0 and one["started"].endswith("+00:00")
    assert one["attempt"] == 2 and one["task"] == "T01"
    assert two["status"] == "incomplete" and two["id"] != one["id"]
    assert "secret731" not in log.path(tmp_path, run).read_text()
    assert not log.read(tmp_path / "other", run)
    with pytest.raises(ValueError):
        log.read(tmp_path, "../bad")


def test_bounded_and_redacted(tmp_path):
    value = log.safe('{"password":"secret731"} Bearer secret731 /home/person/file C:\\Users\\private\\doc')
    assert "secret731" not in value and "person" not in value and "private" not in value
    assert log.safe("x" * 15000).endswith("[truncado]")
    assert "secret731" not in log.safe("<think>secret731</think>answer")


def test_native_agent_and_blocked_validation(tmp_path):
    from adapters.runner import AgentRunner
    from adapters.verifier import Verifier
    (tmp_path / "agent.py").write_text("print('done')")
    with log.session(tmp_path) as run:
        log.stage("T02", "implementation", 1)
        agent = AgentRunner(tmp_path, f'"{sys.executable}" agent.py "{{prompt_file}}"')
        for _ in range(2):
            assert agent.run("test token=secret731").success
        Verifier(tmp_path, allowed_commands=set()).run_command("blocked")
    one, two, denied = log.read(tmp_path, run)
    assert one["prompt_id"] == two["prompt_id"] and one["command"] == two["command"]
    assert one["kind"] == "agent" and one["stdout"].strip() == "done"
    assert denied["status"] == "blocked" and denied["exit"] is None
    assert "secret731" not in str(one)


def test_git_and_inline_agent(tmp_path):
    from adapters.runner import AgentRunner
    from core.isolated import git
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    with log.session(tmp_path) as run:
        git(tmp_path, "status", "--short")
        result = AgentRunner(tmp_path, f'"{sys.executable}" -c "print(123)" "{{prompt}}"').run("hello")
    rows = log.read(tmp_path, run)
    assert result.success and [r["kind"] for r in rows] == ["git", "agent"]
    assert "{prompt}" in rows[1]["command"] and rows[1]["prompt"] == "hello"


def test_streams_timeout_and_decision(tmp_path):
    from adapters.process import run_shell
    from core.models import AttemptRecord, CriterionEvidence
    with log.session(tmp_path) as run:
        log.stage("T01", "implementation", 1)
        cmd = [sys.executable, "-c", "import sys;print(123);print(456,file=sys.stderr)"]
        result = run_shell(cmd, tmp_path, 10)
        assert "456" in result.stdout
        log.decision(AttemptRecord(1, False, "acceptance", "error", 1,
                     task_id="T01", phase="implementation",
                     criteria_results=[CriterionEvidence("A", "FAILED")]), {"src/a"})
        with pytest.raises(subprocess.TimeoutExpired):
            run_shell([sys.executable, "-c", "import time;time.sleep(3)"], tmp_path, .1)
        with pytest.raises(KeyboardInterrupt):
            log.invoke("cancel", tmp_path, 5, lambda: (_ for _ in ()).throw(KeyboardInterrupt()))
    first, decision, timeout, stopped = log.read(tmp_path, run)
    assert first["stdout"].strip() == "123" and first["stderr"].strip() == "456"
    assert first["exit"] == 0 and decision["status"] == "rejected"
    assert decision["files"] == ["src/a"] and decision["criteria"] == [["A","FAILED"]]
    assert timeout["exit"] == 124 and stopped["status"] == "cancelled"


def test_cli_filter_compare_and_list(tmp_path, capsys):
    from harness import main
    with log.session(tmp_path) as run:
        for n in (1,2):
            log.stage("T01", "implementation", n)
            log.finish(log.begin("agent", "tool {prompt_file}", tmp_path,
                                 prompt=f"step{n}", prompt_id=str(n)), 0, "same")
        log.stage("T02", "implementation", 1)
        log.finish(log.begin("validation", "hidden", tmp_path), 1)
    args = ["commands", "--repo", str(tmp_path)]
    assert main(args) == 0 and run in capsys.readouterr().out
    args += ["--run", run, "--task", "T01", "--phase", "implementation"]
    assert main(args + ["--compare", "1", "2"]) == 0
    data = capsys.readouterr().out
    assert "step1" in data and "step2" in data and "same" not in data and "hidden" not in data
    assert main(args + ["--attempt", "2"]) == 0
    result, = json.loads(capsys.readouterr().out)
    assert result["attempt"] == 2 and result["task"] == "T01"


@pytest.mark.parametrize("runtime,script,source", [
    ("node", "run.js", "console.log('ok')"),
    (sys.executable, "run.py", "print('ok')"),
])
def test_two_runtimes(tmp_path, runtime, script, source):
    import shutil
    from adapters.runner import AgentRunner
    from adapters.verifier import Verifier
    if not shutil.which(runtime):
        pytest.skip(runtime)
    (tmp_path / script).write_text(source)
    cmd = f'"{runtime}" {script}'
    with log.session(tmp_path) as run:
        assert AgentRunner(tmp_path, cmd + ' "{prompt_file}"').run("hello").success
        assert Verifier(tmp_path, allowed_commands={cmd}).run_command(cmd).passed
    assert [(r["kind"], r["stdout"].strip()) for r in log.read(tmp_path, run)] == [
        ("agent", "ok"), ("validation", "ok")]


def test_redact_structured_agent_output(tmp_path, capsys):
    from harness import main
    with log.session(tmp_path) as run:
        log.stage("T01", "planning", 1)
        with log.agent("test", tmp_path / "prompt"):
            result = subprocess.CompletedProcess([], 0, '{"type":"reasoning","text":"secret731"}', "")
            log.invoke(["tool", "--password", "two secret731"], tmp_path, 10, lambda: result)
    assert main(["commands", "--repo", str(tmp_path), "--run", run]) == 0
    serialized = capsys.readouterr().out
    assert "secret731" not in serialized
    assert json.loads(serialized)[0]["role"] == "planning"


def test_batch_outcomes(tmp_path):
    from types import SimpleNamespace
    with log.session(tmp_path) as run:
        log.outcomes([SimpleNamespace(task_id="T1", status="PASSED"),
                      SimpleNamespace(task_id="T2", status="INTERRUPTED")])
    assert log.read(tmp_path, run)[0]["tasks"] == [["T1", "PASSED"], ["T2", "INTERRUPTED"]]


def test_recovery_links_decision_to_evidence(tmp_path):
    from core.models import AttemptRecord, CriterionEvidence
    attempt = AttemptRecord(4, False, "acceptance", "private", .1, task_id="T1", tree="b"*40,
                            restored_tree="a"*40, recovery_reason="acceptance_regression",
                            criteria_results=[CriterionEvidence("C", "FAILED", failed_cases=["wrong"])])
    with log.session(tmp_path) as run:
        log.decision(attempt)
        log.stage("T1", "acceptance_investigation", 5)
        log.finish(log.begin("agent", "review", tmp_path), 0)
    decision = log.read(tmp_path, run)[0]
    assert decision["rule"] == "acceptance_regression"
    assert decision["next"] == ["acceptance_investigation", 5, "agent"]
    assert decision["evidence"] == [["C", "FAILED", ["wrong"]]]
    assert "private" not in str(decision)


def test_ordered_event_contract_and_legacy(tmp_path):
    from harness import main
    with log.session(tmp_path) as run:
        log.stage("A", "implementation", 1)
        a = log.begin("agent", "tool --password secret731", tmp_path)
        b = log.begin("validation", "check", tmp_path)
        log.finish(b, 1, "token=secret731")
        log.finish(a, 0)
    file = log.path(tmp_path, run)
    events = log.timeline(tmp_path, run)["events"]
    assert [x["sequence"] for x in events] == [1,2,3,4]
    assert len({x["event_id"] for x in events}) == 4
    assert events[2]["parent"] == events[1]["event_id"]
    assert events[3]["parent"] == events[0]["event_id"]
    assert events[2]["task"] == "A" and events[2]["kind"] == "validation"
    assert "secret731" not in str(events) + file.read_text()
    assert main(["commands","--repo",str(tmp_path),"--run",run,"--events"]) == 0
    legacy = [json.loads(line) for line in file.read_text().splitlines()]
    for item in legacy:
        for key in ("event_id","sequence","at","parent"):
            item.pop(key,None)
    file.write_text("".join(json.dumps(x)+"\n" for x in legacy))
    before = file.read_bytes()
    assert log.timeline(tmp_path, run)["events"][0]["legacy"]
    assert file.read_bytes() == before


def test_timeline_pages_keep_streams_separate_and_redact_fragments(tmp_path):
    with log.session(tmp_path) as run:
        def execute():
            log.capture(0,"--password sec")
            log.capture(0,"ret731\n")
            log.capture(1,"problem\n")
            log.capture(0,"<think>secret731\n")
            log.capture(0,"secret731</think>\n")
            return subprocess.CompletedProcess([],1,"answer","problem")
        log.invoke("check",tmp_path,3,execute)
    page = log.timeline(tmp_path, run, 0, 2)
    assert page["more"] and page["cursor"] == 2
    events = page["events"] + log.timeline(tmp_path, run, 2)["events"]
    assert [e["sequence"] for e in events] == list(range(1,len(events)+1))
    assert events[1]["stream"] == "stdout" and events[2]["stream"] == "stderr"
    assert "secret731" not in log.path(tmp_path, run).read_text()
    assert len(log.read(tmp_path,run)) == 1


def test_timeline_reopens_after_disconnect_and_detects_loss(tmp_path):
    with log.session(tmp_path) as run:
        key = log.begin("agent", "tool", tmp_path)
        first = log.timeline(tmp_path, run)
        log.finish(key,0,"done")
    later = log.timeline(tmp_path,run,first["cursor"])
    assert later["events"] == log.timeline(tmp_path,run)["events"][1:]
    assert log.timeline(tmp_path,run,later["cursor"])["events"] == []
    file = log.path(tmp_path,run)
    file.write_text("")
    assert log.timeline(tmp_path,run,2)["gap"] == "expired"
    file.unlink()
    assert log.timeline(tmp_path,run,2)["gap"] == "unavailable"


@pytest.mark.parametrize("transition,action",[
    ("completed","none"),("partial","inspect"),("blocked","inspect"),
    ("waiting_for_answer","answer"),("revalidating","wait"),("interrupted","inspect")])
def test_operational_event(tmp_path,transition,action):
    with log.session(tmp_path) as run:
        log.transition(dict(transition=transition, phase="implementation", task={"id":"T1"},
                            config={"agent_cmd":"secret731"},reason="--password secret731",
                            question="secret731",attempt_number=3))
    event, = log.timeline(tmp_path,run)["events"]
    assert event["action"] == action and event["attempt"]==3 and event["task"]=="T1"
    assert "secret731" not in str(event)
    assert log.read(tmp_path,run)==[]


def test_metrics_use_current_window_without_environment(tmp_path):
    with log.session(tmp_path) as run:
        log.transition(dict(transition="validating",phase="test",task={"id":"A"},
            config=dict(active_limit_sec=90,agent_cmd="private731"),budget_start=1,
            attempts=[dict(agent_duration_sec=400),dict(agent_duration_sec=2,validation_durations_sec={"check":3})]))
    row, = log.timeline(tmp_path,run)["events"]
    assert row["budget"] == 90 and row["spent"] == 5 and "private731" not in str(row)


def test_timeline_exposes_only_safe_comparison_settings(tmp_path):
    with log.session(tmp_path) as run:
        log.transition(dict(transition="completed", task={"id":"A"},base="a"*40,
            config={"agent_cmd":"hidden731","max_retries":8,"timeout_sec":42}))
    row,=log.timeline(tmp_path,run)["events"]
    assert row["base"]=="a"*40 and row["settings"]=={"max_retries":8,"timeout_sec":42}
    assert "hidden731" not in str(row)
