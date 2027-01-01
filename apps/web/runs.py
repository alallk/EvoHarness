"""Ciclo de vida independente do navegador, com uma reserva por servidor."""

import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from flask import abort, g

from core.isolated import DirtyWorktreeError, original_state

from .projects import confirmed, source_plan
from .server import ID, authorize_path, connect

# Um canal privado solicita o mesmo SIGINT tratado pela CLI, inclusive no Windows.
WORKER = """
import os, sys, threading, _thread, time
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
import harness
from core.command_log import session
run=sys.argv.pop(1)
request=sys.argv.pop(1)
def control():
    while not os.path.isfile(request):
        time.sleep(.2)
    _thread.interrupt_main()
threading.Thread(target=control,daemon=True).start()
with session(Path.cwd(), run):
    sys.exit(harness.main(sys.argv[1:]))
"""


def spawn(root, args):
    folder = tempfile.TemporaryDirectory(prefix="evo-control-")
    signal = Path(folder.name) / "stop"
    child = subprocess.Popen(
        [sys.executable, "-I", "-c", WORKER, str(Path(__file__).resolve().parents[2]),
         g.data["preview"], str(signal), *args],
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    child.control = folder
    return child


def interrupt(process):
    (Path(process.control.name) / "stop").touch()


def weak_controls(item):
    """Filtra símbolos e compatibiliza diários sem controles estruturados."""
    controls = item.get("weak_controls", [])
    if not controls:
        controls = [
            {"target": name, "kind": "missing"}
            for name in re.findall(
                r"(?m)^\[[\w-]+\] O aceite passou sem ([\w.]+) em [^\r\n]+\.$",
                item.get("error_output", "")[:8192],
            )
            if any(
                k.startswith("mutation:") and k.endswith(":" + name)
                for k in item.get("validation_durations_sec", {})
            )
        ]
    return [
        {"target": c["target"], "kind": c["kind"]}
        for c in controls[:20]
        if c.get("kind") in ("missing", "equivalent")
        and re.fullmatch(r"\w+(?:\.\w+)*", c.get("target", "")[:128])
        and len(c["target"]) <= 128
    ]


def evidence(root, started, ended=None):
    folder = authorize_path(root, ".harness/state")
    files = [
        p
        for p in folder.glob("*.json")
        if p.resolve() == p and started <= p.stat().st_mtime <= (ended or float("inf"))
    ]
    if ended and len(files) != 1:
        return None
    events = []
    latest = None
    for path in sorted(files, key=lambda p: p.stat().st_mtime_ns):
        data = json.loads(path.read_text(encoding="utf8"))
        task = data.get("task", {}).get("id", "")
        phase = data.get("phase", "")
        if not ID.fullmatch(task) or (phase and not ID.fullmatch(phase)):
            continue
        records = data.get("attempts", [])
        transition = data.get("transition")
        activity = {
            "transition": transition
            if transition
            in (
                "running_agent",
                "recording_evidence",
                "waiting_for_answer",
                "validating",
                "validating_checkout",
                "executing",
                "committing",
                "integrating",
                "revalidating",
                "partial",
                "completed",
                "interrupted",
                "blocked",
                "creating_worktree",
            )
            else "",
            "updated": path.stat().st_mtime,
            "completed": len(records),
            "timeout": number(data.get("config", {}).get("timeout_sec")),
            "recovered": bool(ended),
            "preserved": bool(
                transition == "partial"
                and records
                and data.get("checkpoint")
                and data["checkpoint"] == records[-1].get("tree")
            ),
        }
        if budget := number(data.get("config", {}).get("active_limit_sec")):
            from core.recovery_policy import active_seconds
            start = data.get("budget_start", 0)
            if type(start) is not int or not 0 <= start <= len(records):
                start = 0
            spent = round(sum(active_seconds(record) for record in records[start:]), 2)
            activity.update(budget=budget, spent=spent, remaining=max(0, round(budget-spent, 2)),
                            paused=data.get("reason") == "ACTIVE_LIMIT")
        latest = (task, phase, number(data.get("attempt_number")) or len(records))
        for item in records[-100:]:
            at = None
            try:
                stamp = datetime.fromisoformat(item.get("timestamp_utc", ""))
                if stamp.tzinfo:
                    at = stamp.astimezone(UTC).isoformat()
            except (AttributeError, ValueError, OverflowError):
                pass
            failed = item.get("stage_failed")
            origin = item.get("suite_origin")
            criteria = item.get("criteria_results", [])
            duration = item.get("duration_sec")
            events.append(
                {
                    "task": item.get("task_id")
                    if isinstance(item.get("task_id"), str)
                    and ID.fullmatch(item["task_id"])
                    else task,
                    "phase": item.get("phase")
                    if item.get("phase")
                    in (
                        "planning",
                        "implementation",
                        "test_first",
                        "revalidation",
                        "acceptance_investigation",
                    )
                    else "other",
                    "attempt": number(item.get("phase_attempt"))
                    or number(item.get("attempt")),
                    "limit": number(item.get("phase_limit")),
                    "at": at,
                    "seconds": round(duration, 2)
                    if type(duration) in (float, int) and 0 <= duration < 1e9
                    else None,
                    "origin": origin
                    if origin
                    in (
                        "ENVIRONMENT_FAILURE",
                        "BASELINE_FAILURE",
                        "CANDIDATE_ONLY",
                        "INCONCLUSIVE",
                        "SUITE_NO_PROGRESS",
                    )
                    else "",
                    "controls": weak_controls(item)
                    if failed == "weak_acceptance"
                    else [],
                    "suite_passed": failed == "weak_acceptance"
                    and "verify_suite" in item.get("validation_durations_sec", {}),
                    "accepted": sum(c.get("status") == "PASSED" for c in criteria),
                    "criteria": len(criteria),
                    "timeout": item.get("agent_exit_code") == 124,
                    "result": "passed"
                    if item.get("passed") is True
                    else failed
                    if failed
                    in (
                        "weak_acceptance",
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
                }
            )
    return (
        (latest, json.dumps({"events": events[-100:], "activity": activity}))
        if latest
        else None
    )


def history_details(db, run, root):
    saved = db.execute(
        "SELECT events FROM timelines WHERE run=?", (run["id"],)
    ).fetchone()
    empty = {"events": [], "activity": {}}
    if saved:
        value = json.loads(saved[0])
        empty = {**empty, "events": value} if isinstance(value, list) else value
        if (
            empty["activity"].get("transition") != "partial"
            or "preserved" in empty["activity"]
        ):
            return empty
    if not root or not run["ended"] or not run["task"] or not run["attempt"]:
        return empty
    try:
        snapshot = evidence(root, run["started"], run["ended"])
        if snapshot and snapshot[0][0] == run["task"]:
            details = json.loads(snapshot[1])
            if details["activity"]["completed"] == empty["activity"].get(
                "completed", run["attempt"]
            ):
                return details
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return empty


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
                status = terminal(root, token, code) if code == 130 else ("passed" if code == 0 else "failed")
                db.execute(
                    "UPDATE runs SET status=?,ended=? WHERE id=?",
                    (status, time.time(), token),
                )
                break
    from .retention import prune
    try:
        with connect(app) as db:
            prune(app, db)
    finally:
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
    from core.harness_files import machine_run_lock, MachineBusy
    try:
        # A CLI repete a reserva e a mantém até o fim, inclusive em inícios simultâneos.
        with machine_run_lock():
            pass
    except MachineBusy:
        abort(409, description="machine_busy")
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
    if (
        run["status"] == "partial"
        and run["events"]
        and run["events"][-1]["result"] == "weak_acceptance"
    ):
        return "weak_acceptance"
    if run["status"] != "failed":
        return run["status"]
    if not run["task"]:
        return "missing"
    if run["events"]:
        last = run["events"][-1]["result"]
        if last in ("agent_timeout", "validation_timeout", "acceptance"):
            return last
    return "failed"


def commands(root, project):
    from core import command_log

    token = g.data.get("run")
    options = set(g.data) - {"project", "run"}
    if options not in (set(), {"detail"}, {"compare"}, {"after"}) or not isinstance(token, str):
        abort(400)
    if not g.db.execute(
        "SELECT 1 FROM runs WHERE owner=? AND project=? AND id=?", (g.actor, project, token)
    ).fetchone():
        abort(404)
    authorize_path(root, ".")
    if "after" in options:
        after = g.data["after"]
        if type(after) is not int or not 0 <= after <= 10_000_000:
            abort(400)
        page = command_log.timeline(root, token, after, 100)
    else:
        rows = command_log.read(root, token)
    # A conta pode perder a sessão ou o projeto enquanto o arquivo é lido.
    if not g.db.execute(
        "SELECT 1 FROM projects p JOIN sessions s ON p.owner=s.owner "
        "WHERE p.owner=? AND p.id=? AND p.path=? AND s.token=? AND s.expires>?",
        (g.actor, project, str(root), g.token, time.time()),
    ).fetchone():
        abort(404)
    if "after" in options:
        return page
    if not options:
        keys = ("id", "task", "phase", "attempt", "kind", "status", "seconds", "exit", "limited")
        groups = {}
        for row in rows:
            groups.setdefault((row["task"], row["phase"]), set()).add(row["attempt"])
        entries = []
        for row in rows:
            numbers = groups[row["task"], row["phase"]]
            previous = max((n for n in numbers if n < row["attempt"]), default=None)
            entries.append(dict({k: row.get(k) for k in keys}, previous=previous))
        return {"version": 1, "entries": entries}
    option = options.pop()
    entry = next((r for r in rows if r["id"] == g.data[option]), None)
    if not entry:
        abort(404)
    if option == "detail":
        return entry
    group = [r for r in rows if r["task"] == entry["task"] and r["phase"] == entry["phase"]]
    after = entry["attempt"]
    before = max((r["attempt"] for r in group if r["attempt"] < after), default=None)
    if before is None:
        abort(404)
    return {"changes": command_log.compare(group, before, after)}


def terminal(root, token, code=None):
    """Só associa resultados finais ao diário da própria rodada."""
    from core.command_log import read

    fallback = "unknown" if code is None else "unverified"
    try:
        rows = read(root, token)
        cli = next((row for row in rows if row["kind"] == "cli"), {})
        result = cli.get("exit")
        if type(result) is not int or (code is not None and result != code):
            return fallback
        if result == 130:
            confirmed = any(r["kind"] == "batch" and r.get("interrupted") is True
                            and r["status"] == "recorded" for r in rows)
            return "interrupted" if confirmed else "unverified"
        return "passed" if result == 0 else "failed"
    except (OSError, ValueError, KeyError, TypeError):
        return fallback


def reconcile(db):
    db.execute("UPDATE runs SET status='unknown' WHERE ended IS NULL")
    for row in db.execute(
        "SELECT r.id,p.path FROM runs r JOIN projects p ON p.owner=r.owner AND p.id=r.project "
        "WHERE r.ended IS NULL AND r.status='unknown'"
    ).fetchall():
        status = terminal(Path(row["path"]), row["id"])
        if status != "unknown":
            db.execute("UPDATE runs SET status=?,ended=? WHERE id=? AND ended IS NULL",
                       (status, time.time(), row["id"]))
