"""Diagnóstico sem escrever no índice ou acessar repositórios externos."""

import json
import os
import re
import subprocess

from flask import abort

from core.redaction import redact

from .server import ID, authorize_path


def git(root, *args):
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=root,
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
        capture_output=True,
        check=True,
        encoding="utf8",
        errors="replace",
        timeout=10,
    ).stdout


def safe(value):
    return value if isinstance(value, str) and ID.fullmatch(value) else ""


def recovery(root, row):
    folder = authorize_path(root, ".harness/state")
    journals = [
        p
        for p in folder.glob("*.json")
        if p.resolve() == p and re.fullmatch("[0-9a-f]{32}", p.stem)
    ]
    if not journals:
        abort(404)
    journal = max(journals, key=lambda p: p.stat().st_mtime_ns)
    state = json.loads(journal.read_text(encoding="utf8"))
    if not isinstance(state, dict) or state.get("schema_version") != 1:
        abort(409)
    stage = safe(state.get("transition"))
    base = git(root, "rev-parse", "HEAD").strip()
    branch = git(root, "branch", "--show-current").strip()
    same = base == state.get("base") and branch == state.get("original_branch")
    attempts = state.get("attempts", [])
    criterion = next(
        (
            safe(c.get("criterion_id"))
            for a in reversed(attempts)
            for c in reversed(a.get("criteria_results", []))
            if c.get("status") == "PASSED"
        ),
        "",
    )
    commits = {}
    for line in git(root, "log", "-150", "--format=%h %s").splitlines():
        match = re.match(r"([0-9a-f]+) feat\(harness\): \[(T-?\d+)\]", line)
        if match:
            commits.setdefault(match[2], match[1])
    checked = []
    only_checks = False
    source = (state.get("input_publication") or {}).get("path")
    if source:
        path = authorize_path(root, source)
        if path.is_file() and path.name == "tasks.md":
            name = path.relative_to(root).as_posix()
            before = git(root, "show", "HEAD:" + name).splitlines()
            after = path.read_text(encoding="utf8").splitlines()
            only_checks = (
                len(before) == len(after)
                and git(root, "diff", "--name-only", "HEAD", "--").splitlines()
                == [name]
                and not git(root, "ls-files", "--others", "--exclude-standard")
            )
            for a, b in zip(before, after):
                if a == b:
                    continue
                match = re.match(r"^\s*- \[ \] (T-?\d+)\b", a)
                if match and a.replace("[ ]", "[x]", 1) == b:
                    checked.append(match[1])
                else:
                    only_checks = False
    work = authorize_path(root, ".harness/worktrees/" + journal.stem)
    preserved = []
    valid = False
    if work.is_dir() and (work / ".git").is_file():
        valid = (
            git(work, "branch", "--show-current").strip()
            == "evoharness/" + journal.stem
            and git(work, "rev-parse", "HEAD").strip() == base
        )
        lines = git(work, "status", "--porcelain", "--untracked-files=all").splitlines()
        preserved = [redact(line[3:])[:180] for line in lines[:40]]
    reason = stage
    if stage == "partial":
        reason = (
            "base_changed"
            if not same
            else ("verify_with_cli" if valid else "worktree_changed")
        )
    elif stage in ("restoring_step", "integrating", "updating_source", "cleaning"):
        reason = "verify_with_cli"
    return {
        "execution": journal.stem,
        "phase": safe(state.get("phase")),
        "reason": reason,
        "task": safe((state.get("task") or {}).get("id")),
        "criterion": criterion,
        "failure": safe((attempts or [{}])[-1].get("stage_failed")),
        "integrated": commits,
        "checked": checked,
        "preserved": preserved,
        "worktree": work.relative_to(root).as_posix() if work.exists() else "",
        "authorized": any(
            entry == ["resume", journal.stem]
            for entry in json.loads(row["sources"]).values()
        ),
        "review_checklist": bool(
            same
            and only_checks
            and checked
            and set(checked) <= commits.keys()
            and stage == "interrupted"
        ),
    }
