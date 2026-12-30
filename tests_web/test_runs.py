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
        if state(b).json["runs"][0]["status"] == "interrupted":
            break
        time.sleep(0.02)
    assert state(b).json["runs"][0]["status"] == "interrupted"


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
