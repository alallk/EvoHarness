"""Diário local de invocações. Nunca armazena ambiente nem comandos para reexecução."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from hashlib import sha256
import json
from threading import Lock
import os
from pathlib import Path
import re
import secrets
import time

from core.redaction import redact

HOME = Path.home() / ".evoharness" / "commands"
LIMIT = 8 * 1024 * 1024
current = ContextVar("command_journal", default=None)


def safe(value, limit=6000):
    text = re.sub(r"(?is)<(think|thinking|analysis|reasoning)\b[^>]*>.*?(?:</\1>|$)", "[omitido]", str(value))
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    # Omit structured reasoning events, including nested provider envelopes.
    if re.search(r'(?i)"(?:reasoning(?:_content)?|analysis|thinking)"\s*:|"(?:type|kind)"\s*:\s*"(?:analysis|thinking|reasoning[^"]*)"', text):
        return "[omitido]"
    text = re.sub(r"(?i)\b(?:https?|ssh)://[^\s'\"<>]+", "[url]", text)
    text = re.sub(r"(?i)(?:--?|\b)(?:[\w.-]*?(?:password|passwd|token|secret|api[-_]?key|credential|senha|authorization)|--question-hook)\b['\"]?[\s:=]+(?:['\"][^\r\n]*?['\"]|[^\s,;]+)", "[redigido]", redact(text))
    text = re.sub(r"(?i)\b(?:sk-|gh[pousr]_|github_pat_|AKIA)[\w.-]{8,}", "[redigido]", text)
    text = re.sub(r"""(['"])(?:[a-zA-Z]:[\\/]|/|\\\\)[^'"\n]*\1""", "[caminho]", text)
    text = re.sub(r"""(?<![\w.])(?:[a-zA-Z]:[\\/]|/|\\\\)[^\s'"<>]+""", "[caminho]", text)
    return text if len(text) <= limit else text[:limit] + "…[truncado]"


def digest(value):
    return sha256(value.encode()).hexdigest()


def path(root, run):
    if not re.fullmatch("[0-9a-f]{32}", run):
        raise ValueError("Identificador de execução inválido.")
    return HOME / digest(str(Path(root).resolve())) / (run + ".jsonl")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


_phase_clock = ContextVar("phase_clock", default=None)


def stage(task, phase, attempt):
    _phase_clock.set((task, phase, now(), time.monotonic()))
    if state := current.get():
        state["stage"] = dict(task=safe(task, 160), phase=phase, attempt=attempt)


@contextmanager
def session(root, run=None):
    if current.get():
        yield current.get()["run"]
        return
    run = run or secrets.token_hex(16)
    file = path(root, run)
    state = dict(run=run, lock=Lock(), sequence=0, file=file, root=Path(root).resolve(), stage=dict(task="", phase="cli", attempt=0))
    try:
        file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"):
            pass
        for old in sorted(file.parent.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)[20:]:
            if re.fullmatch("[a-f0-9]{32}", old.stem) and old != file:
                old.unlink(missing_ok=True)
    except OSError:
        state = None
    token = current.set(state)
    try:
        yield run
    finally:
        current.reset(token)


def write(state, event):
    if not state:
        return
    with state["lock"]:
        _append(state, event)


def _append(state, event):
    if state.get("full"):
        return
    try:
        file = state["file"]
        if file.stat().st_size >= LIMIT:
            event = {"event": "limit"}
            state["full"] = True
        state["sequence"] += 1
        event = dict(event, sequence=state["sequence"], at=now(),
                     event_id=f"{state['run']}:{state['sequence']}")
        with file.open("a", encoding="utf8") as stream:
            stream.write(json.dumps(dict(version=1, run=state["run"], **event), ensure_ascii=False) + "\n")
    except (OSError, UnicodeError):
        state["full"] = True


def begin(kind, command, cwd, **fields):
    state = current.get()
    if not state:
        return None
    key = secrets.token_hex(12)
    try:
        directory = Path(cwd).resolve().relative_to(state["root"]).as_posix()
    except (OSError, ValueError):
        directory = "[externo]"
    text = command if isinstance(command, str) else " ".join(repr(str(arg)) if " " in str(arg) else str(arg) for arg in command)
    write(state, dict(event="start", id=key, started=now(), kind=kind, command=safe(text, 1600),
                      cwd=safe(directory, 240), **state["stage"], **fields))
    return state, key, time.monotonic()


def finish(handle, code, stdout=None, stderr=None, status=None):
    if handle:
        state, key, start = handle
        status = status or {0:"ok",124:"timeout",130:"cancelled"}.get(code,"error")
        write(state, dict(event="end", id=key, ended=now(), seconds=round(time.monotonic()-start,3),
                          exit=code, status=status, stdout=None if stdout is None else safe(stdout),
                          stderr=None if stderr is None else safe(stderr)))


def timeline(root, run, after=0, size=None):
    """Projeta eventos na ordem de gravação. Não incorpora resultados futuros."""
    file = path(root, run)
    result = dict(version=1, run=run, events=[], cursor=after, more=False, gap=None)
    if not file.is_file() or file.is_symlink():
        return dict(result, gap="unavailable")
    parents = {}
    last = 0
    with file.open(encoding="utf8") as stream:
        for index, line in enumerate(stream, 1):
            if not line.endswith("\n"):
                break
            try:
                item = json.loads(line)
            except ValueError:
                result["gap"] = "invalid"
                break
            if (not isinstance(item, dict) or item.get("version") != 1 or item.get("run") != run
                    or item.get("sequence", index) != index):
                result["gap"] = "invalid"
                break
            if size and len(result["events"]) >= size:
                result["more"] = True
                break
            last = index
            key = item.get("id")
            source = parents.get(key, {})
            if item.get("event") == "start":
                parents[key] = dict(parent=f"{run}:{index}", **{
                    k:item.get(k) for k in ("task", "phase", "attempt", "kind")
                })
            if item.get("event") == "limit":
                result["gap"] = "limit"
            if index <= after:
                continue
            result["events"].append({**source, **item, "legacy": "sequence" not in item,
                                    "sequence": index, "event_id": f"{run}:{index}",
                                    "at": item.get("at") or item.get("started") or item.get("ended")})
            result["cursor"] = index
    if last < after:
        result["gap"] = "expired"
    return result


def read(root, run):
    file = path(root, run)
    if not file.is_file() or file.is_symlink():
        return []
    rows = {}
    with file.open(encoding="utf8") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:
                break
            if event.get("run") != run or event.get("version") != 1:
                continue
            for field in ("sequence", "at", "event_id"):
                event.pop(field, None)
            key = event.get("id")
            if event["event"] == "start":
                rows[key] = dict(event, status="incomplete")
            elif event["event"] == "end" and key in rows:
                rows[key].update(event)
            elif event["event"] == "limit" and rows:
                rows[next(reversed(rows))]["limited"] = True
    for row in rows.values():
        row.pop("event")
    decisions = {}
    for row in rows.values():
        if row.get("kind") != "decision":
            continue
        target = row.get("restore_target")
        previous = decisions.get((row["task"], target)) if target else None
        if previous:
            old = dict(previous.get("criteria", []))
            new = dict(row.get("criteria", []))
            row["comparison"] = dict(
                preserved_attempt=previous["attempt"], preserved_status=previous["status"],
                previous_stage=previous["command"],
                criteria={key:[old.get(key), new.get(key)] for key in sorted(old.keys() | new.keys())
                          if old.get(key) != new.get(key)},
                previous_files=previous.get("files", []),
            )
        if row.get("candidate"):
            decisions[(row["task"], row["candidate"])] = row
    following = {}
    for row in reversed(rows.values()):
        task = row["task"]
        if row["kind"] == "decision":
            row["next"] = following.get(task)
        if task and row["kind"] != "git":
            following[task] = [row["phase"], row["attempt"], row["kind"]]
    return list(rows.values())


agent_context = ContextVar("command_agent", default=None)
validation_context = ContextVar("command_criterion", default="")


@contextmanager
def agent(prompt, tmp_path):
    token = agent_context.set((prompt, str(tmp_path)))
    try:
        yield
    finally:
        agent_context.reset(token)


@contextmanager
def criterion(name):
    token = validation_context.set(name)
    try:
        yield
    finally:
        validation_context.reset(token)


_streams = ContextVar("live_output", default=None)


def capture(channel, text):
    """Só publica linhas completas após filtrar o prefixo acumulado do canal."""
    pair = _streams.get()
    if not pair or not text:
        return
    handle, buffers = pair
    state, key, _ = handle
    buf = buffers[channel]
    if state.get("full") or len(buf["raw"]) >= 6000:
        return
    buf["raw"] += text[:6000-len(buf["raw"])]
    complete, sep, _ = buf["raw"].rpartition("\n")
    if not sep or "<think" in complete.lower() or "<analysis" in complete.lower() or "<reasoning" in complete.lower():
        return
    filtered = safe(complete + sep)
    if filtered.startswith(buf["sent"]) and len(filtered) > len(buf["sent"]):
        write(state, dict(event="output", id=key, stream=("stdout","stderr")[channel],
                          text=filtered[len(buf["sent"]):]))
        buf["sent"] = filtered


def invoke(command, cwd, timeout, execute):
    if not current.get():
        return execute()
    details = {"timeout": round(timeout, 2)}
    kind = "validation"
    if context := agent_context.get():
        kind = "agent"
        prompt, filename = context
        inline = prompt.replace('"', '\\"').replace("\r\n", " ").replace("\n", " ")
        def normalize(arg):
            value = str(arg).replace(filename, "{prompt_file}")
            return value.replace(inline, "{prompt}") if inline else value
        command = normalize(command) if isinstance(command, str) else [normalize(arg) for arg in command]
        from core.skill_policy import original_prompt
        visible = original_prompt.get()
        details.update(role=current.get()["stage"]["phase"], prompt=safe(prompt if visible is None else visible), prompt_id=digest(safe(prompt, len(prompt)+1000)))
    else:
        details["criterion"] = safe(validation_context.get(), 160)
    handle = begin(kind, command, cwd, **details)
    token = _streams.set((handle, [dict(raw="", sent="") for _ in range(2)]))
    try:
        try:
            result = execute()
        finally:
            _streams.reset(token)
    except BaseException as exc:
        import subprocess
        timed = isinstance(exc, subprocess.TimeoutExpired)
        finish(handle, 124 if timed else None, *getattr(exc, "journal_streams", (getattr(exc,"output",None), None)),
               status="timeout" if timed else "cancelled" if isinstance(exc, KeyboardInterrupt) else "error")
        raise
    finish(handle, result.returncode, *getattr(result, "journal_streams", (result.stdout, result.stderr)))
    return result


def git(command, **kwargs):
    import subprocess
    handle = begin("git", command, kwargs["cwd"])
    try:
        result = subprocess.run(command, **kwargs)
    except BaseException:
        finish(handle, None, status="error")
        raise
    # Git diff, show and ls-files may contain whole documents or large inventories.
    output = result.stdout if command[1] in {"status", "write-tree", "rev-parse", "commit"} else None
    finish(handle, result.returncode, output, result.stderr)
    return result


def cli(root, args, execute):
    with session(root):
        handle = begin("cli", ["evoharness", *args], root)
        try:
            code = execute()
        except BaseException as exc:
            finish(handle, None, status="cancelled" if isinstance(exc, KeyboardInterrupt) else "error")
            raise
        finish(handle, code)
        return code


def decision(attempt, files=()):
    clock = _phase_clock.get()
    _phase_clock.set(None)
    if clock and clock[:2] == (attempt.task_id, attempt.phase):
        attempt.started_utc = clock[2]
        attempt.ended_utc = now()
        attempt.elapsed_sec = round(time.monotonic() - clock[3], 3)
    state = current.get()
    if not state:
        return
    state["stage"] = dict(task=safe(attempt.task_id, 160), phase=attempt.phase, attempt=attempt.attempt)
    criteria = [[safe(c.criterion_id, 100), c.status] for c in attempt.criteria_results]
    evidence = [[safe(c.criterion_id, 100), c.status,
                 [safe(name, 140) for name in (getattr(c, "failed_cases", None) or [])[:3]]]
                for c in attempt.criteria_results[:20]]
    rule = (getattr(attempt, "recovery_reason", "") or attempt.suite_origin or
            ("restore_progress" if attempt.restored_tree else "") or
            ("phase_passed" if attempt.passed else attempt.stage_failed or "unverified"))
    names = sorted(files or ())
    handle = begin("decision", attempt.stage_failed or ("passed" if attempt.passed else "unverified"),
                   state["root"], criteria=criteria[:100], files=[safe(name, 240) for name in names[:100]],
                   rule=safe(rule, 120), evidence=evidence,
                   model=safe(getattr(attempt,"reported_model","") or getattr(attempt,"configured_model","") or "",120),
                   context_chars=getattr(attempt,"context_chars",None),
                   context_mode=getattr(attempt,"context_mode",None),
                   tokens=getattr(attempt,"tokens",None), cost=getattr(attempt,"cost",None),
                   candidate=safe(getattr(attempt, "tree", "") or "", 64),
                   restore_target=safe(attempt.restored_tree or "", 64),
                   truncated=len(names)>100 or len(criteria)>20 or any(
                       len(getattr(c, "failed_cases", None) or []) > 3 for c in attempt.criteria_results), origin=safe(attempt.suite_origin or ""),
                   recovery=getattr(attempt, "recovery_reason", ""), restored=bool(attempt.restored_tree))
    finish(handle, None, status="passed" if attempt.passed else "rejected")


def compare(rows, before, after):
    def index(number):
        counts = {}
        result = {}
        for row in rows:
            if row["attempt"] != number:
                continue
            group = row["task"], row["phase"], row["kind"]
            counts[group] = counts.get(group, 0) + 1
            result[group + (counts[group],)] = row
        return result

    left, right = index(before), index(after)
    if not left or not right or before == after:
        raise ValueError("Escolha duas tentativas distintas disponíveis.")
    changes = []
    ignore = {"id", "started", "ended", "seconds", "attempt", "task", "phase", "kind", "run", "version"}
    for key in dict.fromkeys([*left, *right]):
        a, b = left.get(key, {}), right.get(key, {})
        fields = {k: [a.get(k), b.get(k)] for k in sorted((a.keys() | b.keys()) - ignore)
                  if a.get(k) != b.get(k)}
        if fields:
            task, phase, kind, position = key
            changes.append(dict(task=task, phase=phase, kind=kind, position=position, changes=fields))
    return changes


def command(args):
    filters = {"task": args.task, "phase": args.phase, "attempt": args.attempt}
    if getattr(args, "events", False):
        if (not args.run or args.compare or args.simulate or args.active_limit is not None
                or any(value is not None for value in filters.values())):
            raise ValueError("Use --events com --run ID sem filtros.")
        print(json.dumps(timeline(args.repo, args.run), ensure_ascii=False))
        return 0
    if args.simulate is not None or args.active_limit is not None:
        from core.recovery_policy import simulate
        if not args.simulate or args.run or args.compare or args.phase or args.attempt is not None:
            raise ValueError("Use --simulate ID com --task e --active-limit opcionais.")
        print(json.dumps(simulate(args.repo, args.simulate, args.task, args.active_limit), indent=2))
        return 0
    if args.run is None:
        if args.compare or any(v is not None for v in filters.values()):
            raise ValueError("Informe --run para filtrar ou comparar.")
        directory = path(args.repo, "0"*32).parent
        files = [p for p in directory.glob("*.jsonl") if p.is_file() and not p.is_symlink()
                 and re.fullmatch("[a-f0-9]{32}", p.stem)]
        data = [p.stem for p in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)]
    else:
        data = [r for r in read(args.repo, args.run)
                if all(v is None or r[k] == v for k, v in filters.items())]
        if args.compare:
            data = compare(data, *args.compare)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def outcomes(results):
    state = current.get()
    if not state:
        return
    stage("", "batch", 0)
    tasks = [[safe(getattr(item, "task_id", ""), 160), item.status] for item in results]
    handle = begin("batch", "run", state["root"], tasks=tasks[:100], truncated=len(tasks) > 100,
                   interrupted=any(status == "INTERRUPTED" for _, status in tasks))
    finish(handle, None, status="recorded")


def transition(snapshot):
    """Mesmo estado público para CLI e Web, sem copiar o diário privado."""
    state = current.get()
    if not state:
        return
    name = snapshot["transition"]
    action = {"completed":"none", "partial":"inspect", "interrupted":"inspect",
              "blocked":"inspect", "waiting_for_answer":"answer"}.get(name,"wait")
    reason = snapshot.get("reason") or ""
    if name == "partial" and (snapshot.get("validation_pending") or reason == "ACTIVE_LIMIT"):
        action = "review_resume"
    from core.recovery_policy import active_seconds
    records = snapshot.get("attempts") or []
    start = snapshot.get("budget_start", 0)
    if type(start) is not int or not 0 <= start <= len(records):
        start = 0
    config = snapshot.get("config", {})
    settings = {key:config[key] for key in ("max_retries","timeout_sec","active_limit_sec","decompose","isolated","slice_context")
                if type(config.get(key)) in (int, bool)}
    base = snapshot.get("base")
    write(state, dict(event="state", settings=settings,
                      base=base if isinstance(base,str) and re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}",base) else None,
                      budget=snapshot.get("config", {}).get("active_limit_sec"),
                      spent=round(sum(active_seconds(a) for a in records[start:]), 3),
                      context_chars=snapshot.get("context_chars"), id=secrets.token_hex(12), kind="state",
                      command=safe(name,80), action=action,
                      reason=safe(reason,400) if action in {"inspect","review_resume"} else "",
                      task=safe(snapshot["task"]["id"],120), phase=safe(snapshot.get("phase") or "",80),
                      attempt=snapshot.get("attempt_number") or 0,
                      status={"completed":"passed","blocked":"blocked","interrupted":"cancelled",
                              "partial":"partial"}.get(name,"recorded")))
