"""Ciclo de vida independente do navegador, com uma reserva por servidor."""

import json
from datetime import datetime, timezone
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from flask import abort, g

from core.isolated import DirtyWorktreeError, original_state

from .projects import confirmed, source_plan
from .server import ID, authorize_path, connect

# Um canal privado solicita o mesmo SIGINT tratado pela CLI, inclusive no Windows.
WORKER = """
import os, sys, threading, _thread, harness, time
request=sys.argv.pop(1)
def control():
    while not os.path.isfile(request):
        time.sleep(.2)
    _thread.interrupt_main()
threading.Thread(target=control,daemon=True).start()
sys.exit(harness.main(sys.argv[1:]))
"""


def spawn(root, args):
    folder = tempfile.TemporaryDirectory(prefix="evo-control-")
    signal = Path(folder.name) / "stop"
    child = subprocess.Popen(
        [sys.executable, "-I", "-c", WORKER, str(signal), *args],
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    child.control = folder
    return child


def interrupt(process):
    (Path(process.control.name) / "stop").touch()


def evidence(root, started):
    folder = authorize_path(root, ".harness/state")
    files = [
        p
        for p in folder.glob("*.json")
        if p.resolve() == p and p.stat().st_mtime >= started
    ]
    events = []
    latest = None
    for path in sorted(files, key=lambda p: p.stat().st_mtime_ns):
        data = json.loads(path.read_text(encoding="utf8"))
        task = data.get("task", {}).get("id", "")
        phase = data.get("phase", "")
        if not ID.fullmatch(task) or not ID.fullmatch(phase):
            continue
        records = data.get("attempts", [])
        latest = (task, phase, number(data.get("attempt_number")) or len(records))
        for item in records[-100:]:
            at = None
            try:
                stamp = datetime.fromisoformat(
                    item.get("timestamp_utc", "").replace("Z", "+00:00")
                )
                if stamp.tzinfo:
                    at = stamp.astimezone(timezone.utc).isoformat()
            except (AttributeError, ValueError, OverflowError):
                pass
            failed = item.get("stage_failed")
            duration = item.get("duration_sec")
            events.append(
                dict(
                    task=item.get("task_id")
                    if isinstance(item.get("task_id"), str)
                    and ID.fullmatch(item["task_id"])
                    else task,
                    phase=item.get("phase")
                    if item.get("phase")
                    in (
                        "planning",
                        "implementation",
                        "test_first",
                        "revalidation",
                        "acceptance_investigation",
                    )
                    else "other",
                    attempt=number(item.get("phase_attempt"))
                    or number(item.get("attempt")),
                    limit=number(item.get("phase_limit")),
                    at=at,
                    seconds=round(duration, 2)
                    if type(duration) in (float, int) and 0 <= duration < 1e9
                    else None,
                    result="passed"
                    if item.get("passed") is True
                    else failed
                    if failed
                    in (
                        "agent_timeout",
                        "validation_timeout",
                        "acceptance",
                        "verify_suite",
                        "fast_check",
                        "agent",
                        "agent_format",
                        "agent_scope",
                    )
                    else "failed",
                )
            )
    return (latest, json.dumps(events[-100:])) if latest else None


def number(value):
    return value if type(value) == int and 0 < value < 1000000 else 0


def watch(app, process, root, token, started):
    previous = None
    while True:
        try:
            code = process.wait(timeout=0.75)
        except subprocess.TimeoutExpired:
            code = None
        try:
            info = evidence(root, started)
        except (OSError, ValueError, AttributeError, TypeError):
            info = None
        with connect(app) as db:
            if info and info != previous:
                previous = info
                current, events = info
                db.execute(
                    "INSERT OR REPLACE INTO timelines VALUES (?,?)", (token, events)
                )
                db.execute(
                    "UPDATE runs SET task=?,phase=?,attempt=? WHERE id=?",
                    (*current, token),
                )
            if code is not None:
                status = {0: "passed", 130: "interrupted"}.get(code, "failed")
                db.execute(
                    "UPDATE runs SET status=?,ended=? WHERE id=?",
                    (status, time.time(), token),
                )
                break
    if hasattr(process, "control"):
        process.control.cleanup()


def run_action(app, action, row):
    confirmed()
    key = row["id"]
    token = g.data.get("preview" if action == "start" else "run")
    if not isinstance(token, str) or not ID.fullmatch(token) or len(g.data) != 3:
        abort(400)
    db = g.db
    db.execute("BEGIN IMMEDIATE")
    ids = (token, g.actor, key)
    run = db.execute(
        "SELECT * FROM runs WHERE id=? AND owner=? AND project=?", ids
    ).fetchone()
    if action == "stop":
        if not run:
            abort(404)
        if (
            not app.process
            or app.process[0] != token
            or app.process[1].poll() is not None
        ):
            abort(409)
        if run["status"] == "running":
            interrupt(app.process[1])
            db.execute("UPDATE runs SET status='stopping' WHERE id=?", (token,))
        return {"run": token}
    if run:
        return {"run": token}
    preview = db.execute(
        "SELECT * FROM previews WHERE id=? AND owner=? AND project=? AND expires>?",
        (*ids, time.time()),
    ).fetchone()
    if not preview or db.execute("SELECT 1 FROM runs WHERE ended IS NULL").fetchone():
        abort(409)
    if not preview["source"].startswith("["):
        abort(409)
    source, choices = json.loads(preview["source"])
    args, stamp, plan = source_plan(app, row, source, choices, token)
    if stamp != preview["stamp"]:
        abort(409)
    root = Path(row["path"])
    if plan["kind"] != "resume" and (root / ".git").exists():
        try:
            original_state(root)
        except DirtyWorktreeError:
            abort(409, description="dirty_worktree")
        except (ValueError, RuntimeError, OSError):
            abort(409, description="git_unavailable")
    now = time.time()
    db.execute(
        "INSERT INTO runs(id,owner,project,source,started,status) VALUES(?,?,?,?,?,'running')",
        (*ids, plan["source"], now),
    )
    db.execute("DELETE FROM previews")
    db.commit()
    try:
        process = spawn(root, args)
    except OSError:
        db.execute(
            "UPDATE runs SET status='failed',ended=? WHERE id=?", (time.time(), token)
        )
        db.commit()
        raise
    app.process = (token, process)
    threading.Thread(
        target=watch, args=(app, process, root, token, now), daemon=True
    ).start()
    return {"run": token}


def guidance(run):
    if run["questions"]:
        return "waiting"
    if run["status"] != "failed":
        return run["status"]
    if not run["task"]:
        return "missing"
    if run["events"]:
        last = run["events"][-1]["result"]
        if last in ("agent_timeout", "validation_timeout", "acceptance"):
            return last
    return "failed"
