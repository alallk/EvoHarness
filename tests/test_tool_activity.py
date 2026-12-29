from contextlib import nullcontext
from types import SimpleNamespace
import sqlite3
import pytest

from adapters.runner import AgentRunner


def test_independent_agent_signals_once_and_keeps_scope(tmp_path, monkeypatch):
    from adapters.profile_files import metadata
    events = []
    warnings = []
    runner = AgentRunner(tmp_path, "demo {prompt_file}", on_output=warnings.append,
                         activity_source=lambda: events)

    def invoke(*args, check_scope, **kwargs):
        for key in ["a", "b"] * 4:
            events.append(("read", key))
            assert not check_scope()
        assert len(warnings) == 1 and "a/b" not in warnings[0]
        runner.check_scope = lambda: ("protected",)
        events.append(("edit", "a"))
        assert check_scope() == ("protected",)
        return SimpleNamespace(stdout="ok", returncode=0)

    monkeypatch.setattr("adapters.runner.run_shell", invoke)
    result = runner.run("task")
    assert result.success
    assert metadata(runner, result.output)["tool_activity"] == {
        "reads": 8, "edits": 1, "repetition": True, "repeating": False,
    }
    events.clear()
    monkeypatch.setattr("adapters.runner.run_shell", lambda *a, **kw: SimpleNamespace(stdout="",returncode=0))
    assert runner.run("next").success and not runner.tool_activity


@pytest.mark.parametrize("keys,expected", [
    (list("abcdefghi"), False), (list("abcabcabc"), True), (list("aaaaa"), False),
    (list("ababac"), False), (list("aaaaaa"), True),
])
def test_progress_is_based_on_repeated_requests(keys, expected):
    from core.tool_activity import summarize
    assert summarize([("read", k) for k in keys])["repeating"] == expected


def test_managed_session_only_observes_completed_requests(tmp_path, monkeypatch):
    from adapters.opencode import session_activity
    import json
    db = tmp_path / "tools.db"
    assert session_activity("s", db) == [] and not db.exists()
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE session_part(session_id,type,data,time_created,ordinal)")
        for i, (session, name, status) in enumerate([("other","read","completed"),
            ("s","read","completed"), ("s","edit","error"), ("s","write","completed"),
            ("s","grep","running"), ("s","other","completed")]):
            data = json.dumps(dict(name=name,state=dict(status=status,input=dict(path="x"))))
            conn.execute("INSERT INTO session_part VALUES (?, 'tool', ?, ?, 1)", (session,data,i))
    assert [e[0] for e in session_activity("s", db)] == ["read","other","edit","other"]
    monkeypatch.setattr("adapters.runner.manages_session", lambda cmd: True)
    monkeypatch.setattr("adapters.runner.managed_opencode", lambda *args: nullcontext(("demo", {}, SimpleNamespace(id="s"))))
    monkeypatch.setattr("adapters.runner.session_activity", lambda key: [("read","x")]*6)
    monkeypatch.setattr("adapters.runner.run_shell", lambda *a, **kw: SimpleNamespace(stdout="",returncode=1))
    runner = AgentRunner(tmp_path, "demo {prompt_file}")
    assert not runner.run("check").success and runner.tool_activity["repeating"]


def test_distinct_reads_only_narrow_scope_after_timeout():
    from core.tool_activity import recovery_hint, summarize
    activity = summarize([("read", str(i)) for i in range(12)])
    assert not recovery_hint(activity, 0)
    assert "timed out" in recovery_hint(activity, 124)
    assert not recovery_hint(dict(activity, edits=1), 124)
    assert not recovery_hint({}, 124)


def test_unavailable_activity_source_does_not_prevent_agent_completion(tmp_path, monkeypatch):
    def unavailable():
        raise OSError("source offline")

    runner = AgentRunner(tmp_path, "demo {prompt_file}", activity_source=unavailable)
    monkeypatch.setattr("adapters.runner.run_shell", lambda *a, **kw: SimpleNamespace(stdout="ok",returncode=0))
    assert runner.run("task").success and not runner.tool_activity


def test_custom_observer_has_priority_in_managed_session(tmp_path, monkeypatch):
    monkeypatch.setattr("adapters.runner.manages_session", lambda cmd: True)
    session = SimpleNamespace(id="custom")
    monkeypatch.setattr("adapters.runner.managed_opencode", lambda *args: nullcontext(("demo", {}, session)))
    monkeypatch.setattr("adapters.runner.session_activity", lambda key: pytest.fail("unexpected provider lookup"))
    monkeypatch.setattr("adapters.runner.run_shell", lambda *a, **kw: SimpleNamespace(stdout="ok", returncode=0))
    runner = AgentRunner(tmp_path, "demo {prompt_file}", activity_source=lambda: [("edit", "sample")])
    assert runner.run("task").success
    assert runner.tool_activity == {"reads": 0, "edits": 1, "repetition": False, "repeating": False}
