"""Dúvidas de implementação. Canal local opcional, independente da Web e do agente."""

import json
import re
import secrets
import sqlite3
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar
from hashlib import sha256
from pathlib import Path

from .locale import tr
from .redaction import redact

current = ContextVar("questions", default=None)
SCHEMA = """CREATE TABLE IF NOT EXISTS questions_v1(
 id TEXT PRIMARY KEY, run TEXT NOT NULL, project TEXT NOT NULL, task TEXT NOT NULL,
 event TEXT NOT NULL, answer TEXT, delivery TEXT NOT NULL)"""


def digest(value):
    return sha256(value.encode("utf8")).hexdigest()


def project_key(path):
    return digest(str(Path(path).resolve()))


def initialize(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute(SCHEMA)


def valid_answer(text):
    return (
        isinstance(text, str)
        and 0 < len(text.strip()) <= 2000
        and "\x00" not in text
        and redact(text) == text
    )


def submit(db, run, project, question, task, answer):
    if not valid_answer(answer):
        return False
    return (
        db.execute(
            "UPDATE questions_v1 SET answer=? WHERE run=? AND project=? AND id=? AND task=? AND answer IS NULL",
            (answer.strip(), run, project, question, task),
        ).rowcount
        == 1
    )


def pending(db, run, project):
    return [
        json.loads(row[0])
        for row in db.execute(
            "SELECT event FROM questions_v1 WHERE run=? AND project=? AND answer IS NULL",
            (run, project),
        )
    ]


def _excerpt(text, limit):
    clean = " ".join(redact(text).split())
    return clean if len(clean) <= limit else clean[:max(0, limit - 1)] + "…"


def review_decision(task, results, finding, limit, *, before):
    """Keep the prior investigation separate from the new runner evidence."""
    descriptions = {c.id: c.description for c in task.acceptance_criteria()}
    prior_status = {c.criterion_id: c.status for c in before}
    previous = {c.criterion_id: set(c.failed_cases) for c in before if c.failed_cases}
    criteria = []
    for result in results:
        cases = result.failed_cases
        prior = previous.get(result.criterion_id)
        criteria.append({
            "id": _excerpt(result.criterion_id, limit),
            "description": _excerpt(descriptions.get(result.criterion_id, ""), limit),
            "status": result.status,
            "previous_status": prior_status.get(result.criterion_id),
            "cases": [_excerpt(name, min(200, limit)) for name in cases[:10]],
            "repeated": [name in prior if prior else None for name in cases[:10]],
            "omitted": max(0, len(cases) - 10),
        })
    return {
        "objective": _excerpt(task.objective, limit),
        "criteria": criteria,
        "cause": "unconfirmed",
        "alternatives": [
            {"criteria": [c["id"] for c in criteria if c["status"] != "PASSED"],
             "consequence": tr("Revisar o aceite exige provar que uma forma equivalente foi recusada e manter todos os cenários.",
                               "Review requires evidence that an equivalent form was rejected and preservation of all cases.")},
            {"criteria": [c["id"] for c in criteria if c["status"] == "FAILED"],
             "consequence": tr("Corrigir o produto mantém as asserções e exige repetir o aceite e a suíte.",
                               "Repair keeps assertions and requires acceptance and regression checks.")},
        ],
        "previous_hypothesis": _excerpt((finding or {}).get("reason", ""), limit),
        "suggestions": [
            tr("Aceite formas equivalentes que cumpram o contrato. Confira cada requisito que falhou e preserve os que já passaram. Não exija uma forma específica sem previsão na tarefa.",
               "Accept equivalent forms that meet the contract. Check each failed requirement and preserve passing ones. Do not require a specific form unless the task requires it."),
            tr("Corrija a implementação para cumprir os requisitos que falharam. Preserve as verificações existentes e valide cada requisito novamente.",
               "Correct the implementation to meet the failed requirements. Preserve existing checks and validate each requirement again."),
        ],
    }


class Channel:
    def __init__(self, path, run, root, hook=None):
        self.path = Path(path).resolve()
        self.run = run
        self.project = project_key(root)
        self.hook = hook
        initialize(self.path)

    def events(self, task, phase, attempt, objective):
        matched = []
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT event FROM questions_v1 WHERE run=? AND project=? AND task=? ORDER BY rowid",
                (self.run, self.project, task),
            )
            for row in rows:
                event = json.loads(row[0])
                key = event.pop("id")
                if (
                    event["phase"] == phase
                    and event["attempt"] == attempt
                    and key
                    == digest(json.dumps([event, digest(objective)], sort_keys=True))
                ):
                    matched.append({**event, "id": key})
        return matched

    def publish(self, task, phase, attempt, question, context, objective, *, decision=None):
        event = {
            "version": 1,
            "type": "question.pending",
            "run": self.run,
            "project": self.project,
            "task": task,
            "phase": phase,
            "attempt": attempt,
            "question": redact(question),
            "context": redact(context),
        }
        if decision is not None:
            event["decision"] = decision
        event["id"] = digest(json.dumps([event, digest(objective)], sort_keys=True))
        payload = json.dumps(event, ensure_ascii=False)
        with closing(sqlite3.connect(self.path)) as db, db:
            inserted = db.execute(
                "INSERT OR IGNORE INTO questions_v1 VALUES(?,?,?,?,?,NULL,?)",
                (
                    event["id"],
                    self.run,
                    self.project,
                    task,
                    payload,
                    "pending" if self.hook else "local",
                ),
            ).rowcount
        if inserted and self.hook:
            try:
                subprocess.run(
                    self.hook,
                    input=payload.encode("utf8"),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                    check=True,
                )
                status = "sent"
            except (OSError, subprocess.SubprocessError):
                status = "failed"
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute(
                    "UPDATE questions_v1 SET delivery=? WHERE id=?",
                    (status, event["id"]),
                )
        return event

    def pending(self):
        with closing(sqlite3.connect(self.path)) as db:
            return pending(db, self.run, self.project)

    def answer(self, question, task, text):
        with closing(sqlite3.connect(self.path)) as db, db:
            return submit(db, self.run, self.project, question, task, text)

    def read(self, question):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT answer FROM questions_v1 WHERE id=? AND run=? AND project=?",
                (question, self.run, self.project),
            ).fetchone()
            if not row:
                raise ValueError("Dúvida indisponível.")
            return row[0]

    def wait(self, question):
        while (answer := self.read(question)) is None:
            time.sleep(0.25)
        return answer


def parse_hook(hook):
    if hook is not None:
        hook = json.loads(hook)
        if (
            not isinstance(hook, list)
            or not hook
            or not all(isinstance(v, str) and v and "\x00" not in v for v in hook)
        ):
            raise ValueError("O hook requer uma lista JSON de argumentos.")
    return hook


@contextmanager
def configured(path, run, root, hook):
    if path is None:
        if run is not None or hook is not None:
            raise ValueError("Informe --questions para habilitar dúvidas.")
        yield
        return
    if run is not None and not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", run):
        raise ValueError("Identificador de execução inválido.")
    hook = parse_hook(hook)
    token = current.set(Channel(path, run or secrets.token_hex(16), root, hook))
    try:
        yield
    finally:
        current.reset(token)


def command(args):
    if not args.db.is_file():
        raise ValueError("Banco de dúvidas indisponível.")
    with closing(sqlite3.connect(args.db)) as db, db:
        if not args.answer:
            print(
                json.dumps(
                    [
                        json.loads(row[0])
                        for row in db.execute(
                            "SELECT event FROM questions_v1 WHERE answer IS NULL"
                        )
                    ],
                    ensure_ascii=False,
                )
            )
            return 0
        row = db.execute(
            "SELECT run,project,task FROM questions_v1 WHERE id=?", (args.answer,)
        ).fetchone()
        if not row or not submit(
            db, row[0], row[1], args.answer, row[2], sys.stdin.read(2001)
        ):
            raise ValueError("Resposta inválida ou dúvida já respondida.")
        return 0
