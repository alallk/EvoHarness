import threading
import time

from test_service import login, post, state


class Process:
    def __init__(self):
        self.finished = threading.Event()

    def wait(self, timeout=None):
        if self.finished.wait(timeout):
            return 130
        import subprocess

        raise subprocess.TimeoutExpired("demo", timeout)

    def poll(self):
        return 130 if self.finished.is_set() else None


def test_reconnect_and_stop(app, monkeypatch):
    from apps.web import runs

    p = Process()
    calls = []

    def spawn(*args):
        calls.append(args)
        return p

    monkeypatch.setattr(runs, "spawn", spawn)
    monkeypatch.setattr(runs, "interrupt", lambda proc: proc.finished.set())
    a, b, c = login(app), login(app), login(app, "leo")
    first = post(a, "preview", project="ana", source="demo").json["preview"]
    second = post(b, "preview", project="ana", source="demo").json["preview"]

    def start(client, token):
        return post(client, "start", project="ana", preview=token, confirm=True)

    assert post(a, "start", project="ana", preview=first).status_code == 400
    assert start(a, first).json["run"] == first
    assert start(b, first).json["run"] == first and len(calls) == 1
    assert start(b, second).status_code == 409
    post(a, "logout")
    assert state(a).status_code == 401
    assert state(c).json["runs"] == []
    assert state(b).json["runs"][0]["status"] == "running"
    assert post(c, "stop", project="leo", run=first, confirm=True).status_code == 404
    assert post(b, "stop", project="ana", run=first, confirm=True).status_code == 200
    for i in range(100):
        if state(b).json["runs"][0]["status"] == "unverified":
            break
        time.sleep(0.02)
    assert state(b).json["runs"][0]["status"] == "unverified"


def test_stale_preview(app, tmp_path):
    a = login(app)
    preview = post(a, "preview", project="ana", source="demo").json["preview"]
    (tmp_path / "ana" / ".harness").mkdir()
    (tmp_path / "ana" / ".harness" / "config.yaml").write_text("locale: en")
    assert (
        post(a, "start", project="ana", preview=preview, confirm=True).status_code
        == 409
    )


def test_live_web_reader_allows_cli_to_replace_journal(tmp_path, monkeypatch):
    from pathlib import Path

    from core.harness_files import write_snapshot

    journal = tmp_path / "run.json"
    write_snapshot(journal, b'{"attempt":1}')
    original = Path.replace
    with journal.open("rb") as reader:

        def publish(path, target):
            try:
                return original(path, target)
            finally:
                reader.close()

        monkeypatch.setattr(Path, "replace", publish)
        write_snapshot(journal, b'{"attempt":2}')
    assert journal.read_bytes() == b'{"attempt":2}'


def test_preview_flags_match_process(app, monkeypatch):
    from apps.web import runs

    client = login(app)
    calls = []
    process = Process()
    monkeypatch.setattr(runs, "spawn", lambda root, args: calls.append(args) or process)
    app.config["QUESTION_HOOK"] = '["private-name"]'

    def preview(options):
        return post(client, "preview", project="ana", source="demo", options=options)

    for invalid in [{"cmd": "shell"}, {"batch": 2}, {"compact": 1}, []]:
        assert preview(invalid).status_code == 400
    plan = preview({"compact": True, "progressive": True, "related": True}).json
    assert not calls and "private-name" not in str(plan)
    assert (
        post(
            client, "start", project="ana", preview=plan["preview"], confirm=True
        ).status_code
        == 200
    )
    process.finished.set()
    assert [v for v in calls[0] if v.startswith("--")] == [
        v for v in plan["command"] if v.startswith("--")
    ]
    assert (
        "--progressive-recovery" in calls[0]
        and "compact" in calls[0]
        and "--related-context" in calls[0]
    )


def test_journal_events(app, tmp_path, monkeypatch):
    import json

    from apps.web import runs

    process = Process()
    monkeypatch.setattr(runs, "spawn", lambda *a: process)
    a = login(app)
    token = post(a, "preview", project="ana", source="demo").json["preview"]
    assert (
        post(a, "start", project="ana", preview=token, confirm=True).status_code == 200
    )
    folder = tmp_path / "ana" / ".harness" / "state"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "run.json").write_text(
        json.dumps(
            {
                "task": {"id": "T001"},
                "phase": "implementation",
                "attempts": [
                    {
                        "phase": "implementation",
                        "phase_attempt": 2,
                        "phase_limit": 4,
                        "duration_sec": 3.2,
                        "error_output": "SECRET",
                        "stage_failed": "acceptance",
                        "timestamp_utc": "2026-12-30T12:00:00Z",
                    }
                ],
            }
        )
    )
    process.finished.set()
    for _ in range(100):
        if state(a).json["runs"][0]["ended"]:
            break
        time.sleep(0.02)
    run = state(a).json["runs"][0]
    assert len(run["events"]) == 1
    assert run["events"][0]["limit"] == 4 and run["events"][0]["attempt"] == 2
    assert run["events"] == state(login(app)).json["runs"][0]["events"]
    assert "SECRET" not in str(run)
    assert state(login(app, "leo")).json["runs"] == []


def test_run_guidance():
    from apps.web.runs import guidance

    run = {"status": "failed", "task": "", "events": [], "questions": []}
    assert guidance(run) == "missing"
    run["task"] = "T009"
    for result in ("agent_timeout", "validation_timeout", "acceptance"):
        run["events"] = [{"result": result}]
        assert guidance(run) == result
    run["status"] = "interrupted"
    assert guidance(run) == "interrupted"
    run.update(status="running", questions=[{}])
    assert guidance(run) == "waiting"
    run.update(questions=[])
    assert guidance(run) == "running"


def test_legacy_preview_requires_new_review(app):
    from apps.web.server import connect

    client = login(app)
    token = post(client, "preview", project="ana", source="demo").json["preview"]
    with connect(app) as db:
        db.execute("UPDATE previews SET source='demo' WHERE id=?", (token,))
    assert (
        post(client, "start", project="ana", preview=token, confirm=True).status_code
        == 409
    )


def test_old_run_recovers_verified_history(app, tmp_path):
    import json

    from apps.web.server import connect

    folder = tmp_path / "ana" / ".harness" / "state"
    folder.mkdir(parents=True)
    now = time.time()
    item = {
        "phase": "implementation",
        "stage_failed": "verify_suite",
        "suite_origin": "BASELINE_FAILURE",
        "agent_exit_code": 124,
        "criteria_results": [{"status": "PASSED", "output": "SECRET"}],
        "agent_called": True,
    }
    log = {
        "phase": "implementation",
        "task": {"id": "T015"},
        "transition": "interrupted",
        "config": {"timeout_sec": 660},
        "attempts": [item, item],
    }
    journal = folder / "x.json"
    journal.write_text(json.dumps(log))
    other = folder / "y.json"
    other.write_text(json.dumps(log))
    with connect(app) as db:
        db.execute(
            "INSERT INTO runs(id,owner,project,source,status,started,ended,task,attempt) VALUES ('old','ana','ana','demo','interrupted',?,?, 'T015',2)",
            (now - 8, now + 1),
        )
    a = login(app)
    assert state(a).json["runs"][0]["events"] == []
    other.unlink()
    run = state(a).json["runs"][0]
    assert run["activity"]["recovered"] and run["activity"]["timeout"] == 660
    assert len(run["events"]) == 2
    event = run["events"][-1]
    assert (
        event["origin"] == "BASELINE_FAILURE"
        and event["accepted"] == 1
        and event["timeout"]
    )
    assert "SECRET" not in str(run)
    assert state(login(app, "leo")).json["runs"] == []


def test_partial_weak_acceptance_is_recovered_without_raw_output(app, tmp_path):
    import json

    from apps.web.server import connect

    folder = tmp_path / "ana" / ".harness" / "state"
    folder.mkdir(parents=True)
    now = time.time()
    event = {
        "phase": "revalidation",
        "stage_failed": "weak_acceptance",
        "error_output": "[objetivo] O aceite passou sem Item.name em src/model.ts.\nSECRET",
        "tree": "a" * 40,
        "validation_durations_sec": {
            "mutation:objetivo:Item.name": 0.2,
            "verify_suite": 1,
        },
    }
    data = {
        "task": {"id": "T001"},
        "transition": "partial",
        "phase": "test_first",
        "checkpoint": "a" * 40,
        "attempts": [event],
        "result": {"diagnosis": "WEAK_ACCEPTANCE"},
    }
    (folder / "one.json").write_text(json.dumps(data))
    with connect(app) as db:
        db.execute(
            "INSERT INTO runs(id,owner,project,source,status,started,ended,task,attempt) VALUES ('old','ana','ana','demo','failed',?,?, 'T001',1)",
            (now - 8, now + 1),
        )
        saved = {
            "activity": {"transition": "partial", "completed": 1},
            "events": [{"result": "failed"}],
        }
        db.execute("INSERT INTO timelines VALUES ('old',?)", (json.dumps(saved),))
    run = state(login(app)).json["runs"][0]
    assert run["status"] == "partial" and run["guidance"] == "weak_acceptance"
    assert run["events"][-1]["controls"] == [{"target": "Item.name", "kind": "missing"}]
    assert run["activity"]["preserved"] and run["events"][-1]["suite_passed"]
    assert "SECRET" not in str(run) and "model.ts" not in str(run)
    assert state(login(app, "leo")).json["runs"] == []


def test_command_access(app, tmp_path, monkeypatch):
    from apps.web import runs
    from apps.web.server import revoke
    from core import command_log as log

    monkeypatch.setattr(log, "HOME", tmp_path / "commands")
    process = Process()
    process.finished.set()
    monkeypatch.setattr(runs, "spawn", lambda *args: process)
    a = login(app)
    run = post(a, "preview", project="ana", source="demo").json["preview"]
    root = tmp_path / "ana"
    assert post(a, "start", project="ana", preview=run, confirm=True).status_code == 200
    with log.session(root, run):
        for n in (1, 2):
            log.stage("T1", "test", n)
            log.finish(log.begin("agent", "tool", root), 0, f"result{n} --password private")
        for transition in ("partial","revalidating","waiting_for_answer","blocked","completed"):
            log.transition(dict(transition=transition,task={"id":"T1"},reason="ACTIVE_LIMIT"))
    b = login(app)
    args = dict(project="ana", run=run)
    summary = post(b, "commands", **args)
    assert summary.status_code == 200 and b"result2" not in summary.data
    listing = post(b, "commands", **args, after=0)
    assert listing.json["cursor"] == 9 and b"private" not in listing.data
    assert listing.json["events"][1]["stdout"].startswith("result1")
    assert [e["action"] for e in listing.json["events"][4:]] == ["review_resume","wait","answer","inspect","none"]
    assert not post(b, "commands", **args, after=9).json["events"]
    assert post(b, "commands", **args, after=0).json == log.timeline(root,run)
    assert post(b, "commands", **args, after=True).status_code == 400
    assert post(login(app,"leo"), "commands", project="leo", run=run, after=0).status_code == 404
    key = summary.json["entries"][-1]["id"]
    detail = post(b, "commands", **args, detail=key)
    assert "result2" in detail.json["stdout"] and b"private" not in detail.data
    delta = post(b, "commands", **args, compare=key)
    assert b"result1" in delta.data and b"result2" in delta.data
    assert post(login(app,"leo"), "commands", project="leo", run=run).status_code == 404
    read = log.read

    def revoke_during_read(*args):
        rows = read(*args)
        revoke(app, "ana", "ana")
        return rows

    monkeypatch.setattr(log, "read", revoke_during_read)
    assert post(b, "commands", **args, detail=key).status_code == 404
    assert post(b, "commands", **args, detail=key).status_code == 404


def test_reconcile_verified_stop(app, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from apps.web.runs import reconcile
    from apps.web.server import connect
    from core import command_log as log

    monkeypatch.setattr(log, "HOME", tmp_path / "journal")
    root = tmp_path / "ana"
    with log.session(root) as run, connect(app) as db:
        db.execute("INSERT INTO runs(id,owner,project,source,status,started) VALUES(?,?,?,?,?,?)",
                   (run, "ana", "ana", "demo", "running", time.time()))
        handle = log.begin("cli", "run", root)
        reconcile(db)
        assert db.execute("SELECT status FROM runs").fetchone()[0] == "unknown"
        log.outcomes([SimpleNamespace(task_id="T1", status="PASSED"),
                      SimpleNamespace(task_id="T2", status="INTERRUPTED")])
        log.finish(handle, 130)
        reconcile(db)
        assert db.execute("SELECT status FROM runs").fetchone()[0] == "interrupted"
