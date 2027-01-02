"""Integração com a CLI por operações fechadas e fontes cadastradas pelo operador."""

import json
import os
import re
import secrets
import subprocess
import time
from pathlib import Path

from flask import abort, g

from adapters.source import from_yaml
from adapters.speckit_batch import PlanIssue, empty_plan_reason, plan_speckit_batch
from core import questions as inbox_api
from core.redaction import redact

from .server import ID, authorize_path, digest


def invoke(root, *args, answers=None):
    r = subprocess.run(
        ["evoharness", *args, "--repo", str(root)],
        cwd=root,
        input=json.dumps(answers) if answers is not None else "",
        capture_output=True,
        check=False,
        encoding="utf8",
        errors="replace",
        timeout=40,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
    )
    if r.returncode:
        abort(409)
    return r.stdout


def options(data):
    if not isinstance(data, dict) or set(data) - {"mode", "batch", "notifications"}:
        abort(400)
    if (
        data.get("mode", "cli") not in ("cli", "skill")
        or type(data.get("batch", 1)) is not int
        or not 1 <= data.get("batch", 1) <= 20
    ):
        abort(400)
    if type(data.get("notifications", True)) is not bool:
        abort(400)
    return data


def source_plan(app, row, source, options=None, token=""):
    options = {} if options is None else options
    catalog = json.loads(row["sources"])
    if not isinstance(source, str) or source not in catalog:
        abort(400)
    kind, value = catalog[source]
    from core.run_options import resolve
    from harness import _load_repo_config
    import yaml

    root = Path(row["path"])
    settings = json.loads(row["settings"])
    default_batch = settings.get("batch", 1)
    authorize_path(root, ".harness/config.yaml")
    inactive = [item[0] for item in g.db.execute(
        "SELECT name FROM inactive_options WHERE owner=? AND project=?", (g.actor, row["id"]))]
    try:
        project = _load_repo_config(root)
    except (ValueError, yaml.YAMLError):
        abort(409)
    try:
        flags, rows = resolve(app.run_options, kind, project, settings, options, inactive)
    except ValueError:
        abort(400)
    if kind == "speckit" and "--batch-size" not in flags:
        abort(409)
    settings.update(options)
    if settings.get("mode") == "skill":
        abort(409)
    args = [
        "run",
        "--repo",
        str(root),
        "--non-interactive",
        "--isolated",
        "--" + kind,
        value,
    ]
    evidence = [
        row["path"],
        row["settings"],
        row["sources"],
        json.dumps(app.capabilities),
    ]
    for name in [".harness/config.yaml", ".harness/version.json"]:
        file = authorize_path(root, name)
        evidence.append(file.read_bytes().hex() if file.is_file() else "")
    tasks = []
    items = []
    if kind in ("tasks-file", "speckit"):
        file = authorize_path(root, value)
        if not file.is_file():
            abort(409, description="source_missing")
        evidence.append(file.read_bytes().hex())
        if kind == "speckit":
            batch = str(settings.get("batch", 1))
            args.extend(flags[:2])
            flags = flags[2:]
            try:
                planned = plan_speckit_batch(file, int(batch), strict=True)
            except ValueError as exc:
                g.plan_issue = (
                    exc.issue
                    if isinstance(exc, PlanIssue)
                    else {
                        "kind": "encoding"
                        if isinstance(exc, UnicodeError)
                        else "invalid"
                    }
                )
                abort(409, description="plan_invalid")
            if not planned:
                g.plan_issue = {"kind": empty_plan_reason(file)}
                abort(409, description="plan_empty")
            output = invoke(
                root,
                "run",
                "--non-interactive",
                "--isolated",
                "--speckit",
                value,
                "--batch-size",
                batch,
                "--plan-only",
            )
            tasks = re.findall(r"(?m)^  \[([\w-]+)\]", output)
            if tasks != [t.id for t in planned]:
                abort(409, description="plan_changed")
            items = [
                {
                    "id": t.id,
                    "title": redact(t.objective.splitlines()[0]),
                    "dependencies": t.dependencies,
                }
                for t in planned
            ]
        else:
            try:
                tasks = [t.id for t in from_yaml(file, strict=True)]
            except (ValueError, yaml.YAMLError):
                abort(409, description="invalid_tasks_yaml")
        if not tasks or not all(ID.fullmatch(k) for k in tasks):
            abort(409)
    elif kind == "resume":
        if not re.fullmatch("[0-9a-f]{32}", value):
            abort(400)
        journal = authorize_path(root, ".harness/state/" + value + ".json")
        if not journal.is_file():
            abort(409, description="resume_unavailable")
        snapshot = journal.read_bytes()
        state = json.loads(snapshot)
        if state.get("schema_version") != 1 or state.get("transition") not in (
            "partial",
            "restoring_step",
            "integrating",
            "updating_source",
            "cleaning",
        ):
            abort(409, description="resume_unavailable")
        evidence.append(snapshot.hex())
        tasks = [value]
    else:
        tasks = ["T01"]
    for option in rows:
        if option["key"] == "delay" and not option["inactive"]:
            option["planned_delay_sec"] = max(0, len(tasks) - 1) * option["value"]
    args.extend(flags)
    if "questions:1" in app.capabilities.get("capabilities", []):
        args.extend(["--questions", app.config["QUESTIONS"], "--question-run", token])
        if app.config.get("QUESTION_HOOK"):
            args.extend(["--question-hook", app.config["QUESTION_HOOK"]])
    stamp = digest(json.dumps([args, evidence, tasks]))
    masked = {
        "--repo": row["id"],
        "--" + kind: source,
        "--questions": "<db>",
        "--question-run": "<id>",
        "--question-hook": "<hook>",
    }
    command = ["evoharness"] + [
        masked.get(args[i - 1], v) if i else v for i, v in enumerate(args)
    ]
    return (
        args,
        stamp,
        {
            "command": command,
            "options": rows,
            "advanced": any(not r["inactive"] for r in rows),
            "default_batch": default_batch,
            "batch": settings.get("batch", 1) if kind == "speckit" else None,
            "kind": kind,
            "tasks": tasks,
            "items": items,
            "source": source,
            "mode": "cli",
            "isolated": True,
        },
    )


def confirmed():
    if g.data.get("confirm") is not True:
        abort(400)


def project_action(app, action, row):
    key = row["id"]
    root = Path(row["path"])
    args = (g.actor, key)
    if action == "commands":
        from .runs import commands
        return commands(root, key)
    if action == "answer":
        confirmed()
        if (
            set(g.data) != {"project", "run", "question", "task", "answer", "confirm"}
            or not all(
                isinstance(g.data[k], str)
                for k in ("run", "question", "task", "answer")
            )
            or not inbox_api.valid_answer(g.data["answer"])
        ):
            abort(400)
        g.db.execute("ATTACH DATABASE ? AS inbox", (app.config["QUESTIONS"],))
        g.db.execute("BEGIN IMMEDIATE")
        if not g.db.execute(
            "SELECT 1 FROM runs WHERE owner=? AND project=? AND id=? AND ended IS NULL AND status IN ('running','unknown')",
            (*args, g.data["run"]),
        ).fetchone() or not inbox_api.submit(
            g.db,
            g.data["run"],
            inbox_api.project_key(root),
            g.data["question"],
            g.data["task"],
            g.data["answer"],
        ):
            abort(409)
        return {"answered": True}
    if action == "remove":
        confirmed()
        if g.db.execute(
            "SELECT 1 FROM runs WHERE owner=? AND project=? AND ended IS NULL", args
        ).fetchone():
            abort(409)
        g.db.execute("ATTACH DATABASE ? AS inbox", (app.config["QUESTIONS"],))
        g.db.execute(
            "DELETE FROM inbox.questions_v1 WHERE run IN (SELECT id FROM runs WHERE owner=? AND project=?)",
            args,
        )
        g.db.execute(
            "DELETE FROM timelines WHERE run IN (SELECT id FROM runs WHERE owner=? AND project=?)",
            args,
        )
        for table in ("runs", "previews", "backups", "personal", "inactive_options", "directories"):
            g.db.execute(f"DELETE FROM {table} WHERE owner=? AND project=?", args)
        g.db.execute("DELETE FROM projects WHERE owner=? AND id=?", args)
        return {"ok": True}
    for name in (".", ".harness", ".harness/config.yaml"):
        authorize_path(root, name)
    if action == "recovery":
        from .recovery import recovery

        return recovery(root, row)
    if action == "preview":
        if set(g.data) - {"options"} != {"project", "source"}:
            abort(400)
        source = g.data["source"]
        token = secrets.token_hex(16)
        choices = g.data.get("options", {})
        if not isinstance(choices, dict):
            abort(400)
        _, stamp, plan = source_plan(app, row, source, choices, token)
        suggest(row, plan, choices)
        g.db.execute("DELETE FROM previews WHERE expires<?", (time.time(),))
        g.db.execute(
            "INSERT INTO previews VALUES(?,?,?,?,?,?)",
            (token, *args, json.dumps([source, choices]), stamp, time.time() + 300),
        )
        return dict(plan, preview=token)
    if action in ("start", "stop"):
        from .runs import run_action

        return run_action(app, action, row)
    if action == "seen":
        token = g.data.get("run")
        if (
            not isinstance(token, str)
            or not g.db.execute(
                "UPDATE runs SET seen=1 WHERE owner=? AND project=? AND id=? AND ended IS NOT NULL",
                (*args, token),
            ).rowcount
        ):
            abort(404)
        return {"ok": True}
    if action not in ("settings", "init", "languages", "skills", "learn", "profile"):
        abort(404)
    if g.db.execute("SELECT 1 FROM runs WHERE ended IS NULL").fetchone():
        abort(409)
    if action == "profile":
        return profile(row)
    if action == "learn":
        return learning(root)
    if action == "settings":
        confirmed()
        g.data["scope"] = "local"
        return profile(row)
    if action == "init":
        confirmed()
        if "init-repo:1" not in app.capabilities["capabilities"]:
            abort(409)
        invoke(root, "init")
        return {"ok": True}
    cmd = ["configure", "--skills" if action == "skills" else "--languages", "--json"]
    data = json.loads(invoke(root, *cmd))
    questions = data["questions"]
    if "answers" not in g.data:
        return {"questions": questions, "revision": data["revision"]}
    answers = g.data["answers"]
    if (
        not isinstance(answers, dict)
        or set(answers) != {q["id"] for q in questions}
        or any(
            not isinstance(answers[q["id"]], str)
            or answers[q["id"]] not in q["options"]
            for q in questions
        )
    ):
        abort(400)
    if g.data.get("revision") != data["revision"]:
        abort(409)
    cmd.extend(["--answers", "-"])
    if g.data.get("confirm") is True:
        cmd.extend(["--apply", "--revision", data["revision"]])
    invoke(root, *cmd, answers=answers)
    return {"revision": data["revision"], "answers": answers}


def profile(row):
    key = row["id"]
    args = (g.actor, key)
    scope = g.data.get("scope")
    current = json.loads(row["settings"])
    global_row = g.db.execute(
        "SELECT value FROM profiles WHERE owner=?", (g.actor,)
    ).fetchone()
    default = json.loads(global_row[0]) if global_row else {}
    local = g.db.execute(
        "SELECT value,active FROM personal WHERE owner=? AND project=?", args
    ).fetchone()
    private = json.loads(local[0]) if local else None
    mode = current.get("mode")
    default.pop("mode", None)
    if private is not None:
        private.pop("mode", None)
    prior = {"default": default, "private": private, "active": bool(local and local[1])}
    if scope == "restore":
        snapshot = g.db.execute(
            "SELECT prior FROM backups WHERE owner=? AND project=? ORDER BY rowid DESC LIMIT 1",
            args,
        ).fetchone()
        if not snapshot:
            abort(409)
        restored = json.loads(snapshot[0])
        default = restored["default"]
        private = restored["private"]
        active = restored["active"]
    elif scope in ("global", "local"):
        active = scope == "local"
        if "portable" in g.data:
            portable = g.data["portable"]
            if (
                not isinstance(portable, dict)
                or type(portable.get("version")) is not int
            ):
                abort(400)
            if portable["version"] == 0:
                updates = options({k: v for k, v in portable.items() if k != "version"})
            elif portable["version"] == 1 and set(portable) == {"version", "options"}:
                updates = options(portable["options"])
            else:
                abort(400)
        else:
            updates = options(g.data.get("options", {}))
        requested = updates.pop("mode", None)
        if "portable" not in g.data and requested is not None:
            mode = requested
        if active:
            private = {**(private if private is not None else default), **updates}
        else:
            default = {**default, **updates}
    else:
        abort(400)
    default.pop("mode", None)
    if private is not None:
        private.pop("mode", None)
    after = dict(private if active else default)
    if mode is not None:
        after["mode"] = mode
    if g.data.get("confirm") is True:
        if scope in ("global", "local") and "batch" in updates:
            g.db.execute("DELETE FROM inactive_options WHERE owner=? AND project=? AND name='batch'", args)
        g.db.execute("INSERT INTO backups VALUES (?,?,?)", (*args, json.dumps(prior)))
        from .retention import policy
        from flask import current_app
        keep = policy(current_app)["backups"]
        if keep:
            g.db.execute(
                """DELETE FROM backups WHERE owner=? AND project=? AND rowid NOT IN
                (SELECT rowid FROM backups WHERE owner=? AND project=? ORDER BY rowid DESC LIMIT ?)""",
                (*args, *args, keep),
            )
        g.db.execute(
            "INSERT OR REPLACE INTO profiles VALUES(?,?)",
            (g.actor, json.dumps(default)),
        )
        g.db.execute("DELETE FROM personal WHERE owner=? AND project=?", args)
        if private is not None:
            g.db.execute(
                "INSERT INTO personal VALUES(?,?,?,?)",
                (*args, json.dumps(private), active),
            )
        g.db.execute(
            """UPDATE projects SET settings=json_patch(?,json_object('mode',json_extract(settings,'$.mode')))
           WHERE owner=? AND id NOT IN
           (SELECT project FROM personal WHERE owner=? AND active=1)""",
            (json.dumps(default), g.actor, g.actor),
        )
        g.db.execute(
            "UPDATE projects SET settings=? WHERE owner=? AND id=?",
            (json.dumps(after), *args),
        )
        g.db.execute("DELETE FROM previews WHERE owner=?", (g.actor,))
    return {"before": current, "after": after, "scope": "local" if active else "global"}


def learning(root):
    from core.learning import RULES, ProjectLearning

    authorize_path(root, ".harness/runs")
    if "decision" in g.data:
        confirmed()
        rule = g.data.get("rule")
        decision = g.data["decision"]
        if (
            not isinstance(rule, str)
            or rule not in RULES
            or decision not in ("approve", "revoke")
        ):
            abort(400)
        invoke(root, "learn", "--" + decision, rule)
    model = ProjectLearning(root)
    evidence = model.findings(model.history())
    return {
        "rules": [
            {
                "id": k,
                "instruction": r.instruction,
                "english": r.english_instruction,
                "phase": r.phase,
                "count": len(evidence.get(k, [])),
                "active": model.is_approved(k),
            }
            for k, r in RULES.items()
            if k in evidence or model.is_approved(k)
        ]
    }


def suggest(row, plan, choices):
    from core.command_log import read
    from core.run_options import recommend

    controls = {r["key"]: r for r in plan["options"] if not r["inactive"]}
    if "extend" in choices or not {"timeout", "extend"} <= controls.keys():
        return
    extra = controls["extend"]["value"]
    limit = controls["timeout"]["value"] + extra
    recent = g.db.execute(
        "SELECT id FROM runs WHERE owner=? AND project=? AND source=? AND ended IS NOT NULL "
        "ORDER BY started DESC LIMIT 2", (g.actor, row["id"], plan["source"])
    ).fetchall()
    task = plan["tasks"][0]
    try:
        histories = [read(Path(row["path"]), r["id"]) for r in recent]
        advice = recommend(histories, task, limit)
    except (OSError, ValueError, KeyError, TypeError):
        advice = {"reason": "insufficient"}
    if advice["reason"] == "timeout":
        advice.update(value=extra + advice["extra"], task=task, limit=limit,
                      runs=[r["id"][:8] for r in recent], inherited=controls.get("validation", {}).get("origin") == "default")
    plan["advice"] = advice
