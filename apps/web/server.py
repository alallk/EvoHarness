"""Backend único do EvoHarness Web."""

import hashlib
import json
import re
import secrets
import sqlite3
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, g, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from core import questions
from core.release import package_version

COOKIE = "__Host-evo"
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
SCHEMA = """
CREATE TABLE IF NOT EXISTS timelines(run TEXT PRIMARY KEY, events TEXT);
CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS profiles(owner TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS inactive_options(owner TEXT,project TEXT,name TEXT,PRIMARY KEY(owner,project,name));
CREATE TABLE IF NOT EXISTS personal(owner TEXT,project TEXT,value TEXT,active INTEGER,PRIMARY KEY(owner,project));
CREATE TABLE IF NOT EXISTS backups(owner TEXT,project TEXT,prior TEXT);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, owner TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS directories(owner TEXT,project TEXT,identity TEXT,PRIMARY KEY(owner,project));
CREATE TABLE IF NOT EXISTS projects(owner TEXT, id TEXT, path TEXT UNIQUE, sources TEXT, settings TEXT DEFAULT '{}',
 PRIMARY KEY(owner,id));
CREATE TABLE IF NOT EXISTS audit(at REAL, actor TEXT, action TEXT, resource TEXT, status INTEGER, peer TEXT);
CREATE TABLE IF NOT EXISTS previews(id TEXT PRIMARY KEY, owner TEXT, project TEXT, source TEXT, stamp TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, owner TEXT, project TEXT, source TEXT, started REAL,
 status TEXT, task TEXT DEFAULT '', phase TEXT DEFAULT '', attempt INTEGER DEFAULT 0, ended REAL, seen INTEGER DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON runs((1)) WHERE status IN ('running','stopping','unknown');
"""


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def connect(app):
    db = sqlite3.connect(app.config["DATABASE"], timeout=10)
    db.row_factory = sqlite3.Row
    return db


def add_user(app, name, password):
    if not ID.fullmatch(name) or len(password) < 12:
        raise ValueError(
            "Use um nome simples e uma senha com pelo menos 12 caracteres."
        )
    with connect(app) as db:
        db.execute(
            "INSERT INTO users VALUES (?,?)", (name, generate_password_hash(password))
        )


def reset_password(app, name, password):
    if len(password) < 12:
        raise ValueError("A senha precisa de pelo menos 12 caracteres.")
    with connect(app) as db:
        if not db.execute(
            "UPDATE users SET password=? WHERE name=?",
            (generate_password_hash(password), name),
        ).rowcount:
            raise ValueError("Conta inexistente.")
        db.execute("DELETE FROM sessions WHERE owner=?", (name,))
        db.execute("DELETE FROM previews WHERE owner=?", (name,))


def authorize_path(root, relative):
    root = Path(root)
    path = root / relative
    if (
        not root.is_dir()
        or root.resolve() != root
        or path.resolve() != path
        or not path.is_relative_to(root)
    ):
        raise ValueError("Caminho fora do projeto autorizado.")
    return path


def directory_identity(root):
    info = authorize_path(Path(root), ".").stat()
    if not info.st_ino:
        raise ValueError("Não foi possível identificar o diretório.")
    return f"{info.st_dev}:{info.st_ino}"


def available(db, row):
    saved = db.execute("SELECT identity FROM directories WHERE owner=? AND project=?",
                       (row["owner"], row["id"])).fetchone()
    try:
        return bool(saved and saved[0] == directory_identity(row["path"]))
    except (OSError, ValueError):
        return False


def grant(app, user, key, root, sources):
    root = Path(root).absolute()
    authorize_path(root, ".")
    if not ID.fullmatch(key) or not isinstance(sources, dict) or not sources:
        raise ValueError("Projeto ou fontes inválidos.")
    for name, entry in sources.items():
        if not ID.fullmatch(name) or not isinstance(entry, list) or len(entry) != 2:
            raise ValueError("Fonte inválida.")
        kind, value = entry
        if (
            kind not in ("task", "tasks-file", "speckit", "resume")
            or not isinstance(value, str)
            or not value
            or value.startswith("-")
        ):
            raise ValueError("Fonte inválida.")
        if kind in ("tasks-file", "speckit") and (
            Path(value).is_absolute() or not authorize_path(root, value).is_file()
        ):
            raise ValueError("Arquivo indisponível.")
        if kind == "resume" and not ID.fullmatch(value):
            raise ValueError("Execução inválida.")
    with connect(app) as db:
        if not db.execute("SELECT 1 FROM users WHERE name=?", (user,)).fetchone():
            raise ValueError("Conta inexistente.")
        identity = directory_identity(root)
        known = db.execute("SELECT identity FROM directories WHERE owner=? AND project=?", (user, key)).fetchone()
        if known and known[0] != identity:
            raise ValueError("Diretório diferente do cadastro. Verifique o caminho ou use outro identificador.")
        db.execute("INSERT OR IGNORE INTO directories VALUES(?,?,?)", (user, key, identity))
        db.execute(
            """INSERT INTO projects(owner,id,path,sources) VALUES(?,?,?,?)
            ON CONFLICT(owner,id) DO UPDATE SET path=excluded.path,sources=excluded.sources""",
            (user, key, str(root), json.dumps(sources)),
        )
        db.execute("DELETE FROM previews WHERE owner=? AND project=?", (user, key))
        db.execute(
            """UPDATE projects SET settings=json_patch(coalesce((SELECT value FROM profiles WHERE owner=?),'{}'),
            json_object('mode',json_extract(settings,'$.mode')))
            WHERE owner=? AND id=? AND NOT EXISTS (SELECT 1 FROM personal WHERE owner=? AND project=? AND active=1)""",
            (user, user, key, user, key),
        )


def revoke(app, user, key):
    with connect(app) as db:
        db.execute("DELETE FROM projects WHERE owner=? AND id=?", (user, key))
        db.execute("DELETE FROM previews WHERE owner=? AND project=?", (user, key))


def detect_cli():
    """Consulta a CLI sem escrever na base nem expor a saída de programas desconhecidos."""
    try:
        result = subprocess.run(["evoharness", "capabilities", "--json"],
                                capture_output=True, timeout=15, check=True)
    except FileNotFoundError as exc:
        raise ValueError("CLI não encontrada. Confira Get-Command evoharness no Windows ou "
                         "command -v evoharness no Linux e ajuste o PATH do servidor.") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("A CLI não respondeu corretamente. Teste evoharness capabilities --json "
                         "com a conta do serviço e confira as permissões.") from exc
    try:
        data = json.loads(result.stdout)
    except ValueError:
        data = None
    if (not isinstance(data, dict) or data.get("product") != "evoharness"
            or type(data.get("contract_version")) is not int or data["contract_version"] != 1
            or not re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", str(data.get("version")))
            or not isinstance(data.get("capabilities"), list)
            or "init-repo:1" not in data["capabilities"]):
        raise ValueError("CLI incompatível. Confira evoharness --version e instale a versão do backend.")
    return data


def create_app(database, origin, *, bind=None):
    import socket
    from ipaddress import IPv4Address

    if bind is not None:
        bind = str(IPv4Address(bind))
        if urlsplit(origin).scheme != "http":
            raise ValueError("Acesso direto exige origem HTTP local.")
    url = urlsplit(origin)
    local = url.scheme == "http" and url.hostname == "localhost"
    if (
        not (local or url.scheme == "https")
        or not url.hostname
        or origin != url.scheme + "://" + url.netloc
    ):
        raise ValueError("Informe a origem HTTPS sem caminho.")
    capabilities = detect_cli()
    app = Flask(__name__)
    app.config.update(
        DATABASE=str(database),
        MAX_CONTENT_LENGTH=16384,
        TRUSTED_HOSTS=None if bind else [url.hostname],
    )
    app.config["QUESTIONS"] = str(Path(str(database) + ".questions").resolve())
    app.guard = threading.RLock()
    app.process = None
    with connect(app) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
            raise ValueError("Versão de banco Web incompatível. Preserve a base e atualize o servidor.")
        if not version and db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
            copy = Path(str(database) + f".before-v1-{time.time_ns()}")
            copy.touch(mode=0o600, exist_ok=False)
            with sqlite3.connect(copy) as backup:
                db.backup(backup)
                if backup.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Cópia do banco inválida.")
        db.executescript("BEGIN IMMEDIATE;"+SCHEMA)
        if not version:
            for row in db.execute("SELECT owner,id,path FROM projects").fetchall():
                try:
                    identity = directory_identity(row["path"])
                except (OSError, ValueError):
                    identity = None
                db.execute("INSERT OR IGNORE INTO directories VALUES(?,?,?)",
                           (row["owner"], row["id"], identity))
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Falha ao validar a migração da base Web.")
            db.execute("PRAGMA user_version=1")
    questions.initialize(app.config["QUESTIONS"])
    app.capabilities = capabilities
    # O worker isolado importa o mesmo pacote que o backend.
    from harness import build_parser
    from core.run_options import catalog
    app.run_options = catalog(build_parser())
    if "--batch-size" not in app.run_options["options"]:
        with connect(app) as db:
            db.execute("INSERT OR IGNORE INTO inactive_options SELECT owner,id,'batch' FROM projects")
    fallback = generate_password_hash(secrets.token_hex())

    @app.before_request
    def validate():
        expected = origin
        g.secure = True
        if bind:
            host, _, port = request.host.partition(":")
            if (port or "80") != str(url.port or 80):
                abort(403)
            if host == "localhost":
                if bind not in ("0.0.0.0", "127.0.0.1"):
                    abort(403)
            else:
                try:
                    address = IPv4Address(host)
                    if address.is_unspecified or bind not in ("0.0.0.0", host):
                        abort(403)
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                        probe.bind((host, 0))
                except (ValueError, OSError):
                    abort(403)
                g.secure = False
            expected = "http://" + request.host
        elif request.remote_addr != "127.0.0.1":
            abort(403)
        g.cookie = COOKIE if g.secure else "evo-http"
        scheme = request.scheme
        if not local and scheme == "http":
            if request.headers.get("X-Forwarded-Proto") != "https":
                abort(403)
            scheme = "https"
        if f"{scheme}://{request.host}" != expected:
            abort(403)
        if not request.path.startswith("/v1/"):
            return
        g.db = connect(app)
        g.actor = ""
        g.resource = ""
        g.data = {}
        if request.method == "POST":
            if request.headers.get("Origin") != expected:
                abort(403)
            g.data = request.get_json(silent=True)
            if not isinstance(g.data, dict):
                abort(400)
        g.token = digest(request.cookies.get(g.cookie, ""))
        if request.path == "/v1/login":
            return
        row = g.db.execute(
            "SELECT owner FROM sessions WHERE token=? AND expires>?",
            (g.token, time.time()),
        ).fetchone()
        if not row:
            abort(401)
        g.actor = row[0]

    @app.after_request
    def finish(response):
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
            }
        )
        if "db" in g:
            if response.status_code >= 400:
                g.db.rollback()
            if request.method == "POST" or response.status_code >= 400:
                g.db.execute(
                    "INSERT INTO audit VALUES (?,?,?,?,?,?)",
                    (
                        time.time(),
                        g.actor,
                        getattr(g, "action", request.endpoint or "unknown"),
                        g.resource,
                        response.status_code,
                        request.remote_addr,
                    ),
                )
            g.db.commit()
        return response

    @app.teardown_request
    def close(_):
        if "db" in g:
            g.db.close()

    @app.errorhandler(HTTPException)
    def error(exc):
        if exc.description in ("plan_invalid", "plan_empty") and hasattr(
            g, "plan_issue"
        ):
            return jsonify(error=exc.description, issue=g.plan_issue), exc.code
        return jsonify(
            error=exc.description
            if exc.description
            in {
                "resume_unavailable",
                "plan_invalid",
                "plan_empty",
                "plan_changed",
                "invalid_tasks_yaml",
                "source_missing",
                "machine_busy",
                "dirty_worktree",
                "git_unavailable",
            }
            else exc.name
        ), exc.code

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    @app.post("/v1/login")
    def login():
        user, pwd = g.data.get("user"), g.data.get("password")
        if not isinstance(user, str) or not isinstance(pwd, str):
            abort(400)
        now = time.time()
        failed = g.db.execute(
            "SELECT count(*) FROM audit WHERE action='login' AND status=401 AND peer=? AND at>?",
            (request.remote_addr, now - 300),
        ).fetchone()[0]
        if failed >= 10:
            abort(429)
        row = g.db.execute(
            "SELECT password FROM users WHERE name=?", (user,)
        ).fetchone()
        if not check_password_hash(row[0] if row else fallback, pwd) or not row:
            abort(401)
        g.actor = user
        token = secrets.token_urlsafe(32)
        g.db.execute("DELETE FROM sessions WHERE token=? OR expires<=?", (g.token, now))
        g.db.execute(
            "INSERT INTO sessions VALUES (?,?,?)", (digest(token), user, now + 28800)
        )
        response = jsonify(user=user)
        response.set_cookie(
            g.cookie,
            token,
            secure=g.secure,
            httponly=True,
            samesite="Strict",
            max_age=28800,
        )
        return response

    @app.post("/v1/logout")
    def logout():
        g.db.execute("DELETE FROM sessions WHERE token=?", (g.token,))
        response = jsonify(ok=True)
        response.delete_cookie(
            g.cookie, secure=g.secure, httponly=True, samesite="Strict"
        )
        return response

    @app.get("/v1/state")
    def state():
        from .retention import policy
        projects = []
        roots = {}
        paths = {}
        for row in g.db.execute(
            "SELECT * FROM projects WHERE owner=? ORDER BY id", (g.actor,)
        ):
            accessible = available(g.db, row)
            if accessible:
                paths[row["id"]] = row["path"]
            roots[row["id"]] = questions.project_key(row["path"])
            projects.append(
                {
                    "id": row["id"],
                    "available": accessible,
                    "scope": "local"
                    if g.db.execute(
                        "SELECT 1 FROM personal WHERE owner=? AND project=? AND active=1",
                        (g.actor, row["id"]),
                    ).fetchone()
                    else "global",
                    "sources": {k: v[0] for k, v in json.loads(row["sources"]).items()},
                    "settings": json.loads(row["settings"]),
                }
            )
        runs = g.db.execute(
            """SELECT r.* FROM runs r JOIN projects p ON r.owner=p.owner AND r.project=p.id
                          WHERE r.owner=? ORDER BY started DESC LIMIT 100""",
            (g.actor,),
        ).fetchall()
        with sqlite3.connect(app.config["QUESTIONS"]) as inbox:
            history = [
                dict(
                    r,
                    questions=questions.pending(inbox, r["id"], roots[r["project"]])
                    if r["status"] in ("running", "unknown") and r["ended"] is None
                    else [],
                )
                for r in runs
            ]
        from .runs import guidance, history_details

        for run in history:
            run.update(history_details(g.db, run, paths.pop(run["project"], None)))
            if (
                run["status"] == "failed"
                and run["activity"].get("transition") == "partial"
            ):
                run["status"] = "partial"
            run["guidance"] = guidance(run)
        return jsonify(
            backend=package_version(),
            api=1,
            user=g.actor,
            projects=projects,
            retention=policy(app),
            runs=history,
            cli=app.capabilities,
        )

    @app.post("/v1/<action>")
    def operation(action):
        if action not in (
            "commands",
            "answer",
            "recovery",
            "preview",
            "start",
            "stop",
            "init",
            "remove",
            "settings",
            "languages",
            "skills",
            "learn",
            "seen",
            "profile",
        ):
            abort(404)
        g.action = action
        key = g.data.get("project")
        if not isinstance(key, str) or not ID.fullmatch(key):
            abort(400)
        g.resource = key
        with app.guard:
            row = g.db.execute(
                "SELECT * FROM projects WHERE owner=? AND id=?", (g.actor, key)
            ).fetchone()
            if not row:
                abort(404)
            if action != "remove" and not available(g.db, row):
                abort(409)
            try:
                return dispatch(app, action, row)
            except sqlite3.IntegrityError:
                g.db.rollback()
                abort(409)

    return app


def dispatch(app, action, row):
    from .projects import project_action

    try:
        return project_action(app, action, row)
    except (OSError, ValueError, subprocess.SubprocessError):
        abort(409)
