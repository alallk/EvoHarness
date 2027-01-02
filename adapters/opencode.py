"""Manage an authenticated, private OpenCode v2 server for a single CLI call."""

import base64
import http.client
import json
import os
import re
import secrets
import subprocess
from contextlib import contextmanager, nullcontext
from pathlib import Path
from queue import Empty, Queue
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import quote, urlsplit

from adapters.process import _terminate_tree
from adapters.windows_job import process_job


_STANDALONE = re.compile(
    r'^(?P<exe>"[^"]*[/\\]opencode(?:\.exe|\.cmd|\.bat)?"|opencode(?:\.exe|\.cmd|\.bat)?)'
    r'\s+run\s+--standalone(?=\s|$)', re.I,
)
_EXPLICIT_SESSION = re.compile(r'(?:^|\s)(?:--(?:server|session|continue|fork|worktree)|-[scw])(?=[=\s]|$)')
_SERVER_ERRORS = (OSError, ValueError, KeyError, TypeError, Empty, http.client.HTTPException)


def manages_session(template: str) -> bool:
    return bool(_STANDALONE.match(template.lstrip()) and not _EXPLICIT_SESSION.search(template))


class OpenCodeSession:
    def __init__(self, url: str, password: str):
        endpoint = urlsplit(url)
        if endpoint.scheme != "http" or endpoint.hostname != "127.0.0.1" or not endpoint.port:
            raise ValueError("Invalid OpenCode loopback endpoint")
        self.server = f"http://127.0.0.1:{endpoint.port}"
        self.port = endpoint.port
        self.authorization = "Basic " + base64.b64encode(f"opencode:{password}".encode()).decode()
        self.id = ""

    def request(self, path: str, timeout: float, data: dict | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request(
                "GET" if data is None else "POST", path,
                body=None if data is None else json.dumps(data),
                headers={"Authorization": self.authorization, "Content-Type": "application/json"},
            )
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError("OpenCode session request failed")
            return json.loads(response.read(65536))
        finally:
            connection.close()

    def cancel(self) -> str:
        deadline = monotonic() + 3
        try:
            self.request(f"/api/session/{quote(self.id, safe='')}/interrupt", 1, {})
            while (remaining := deadline - monotonic()) > 0:
                active = self.request("/api/session/active", min(1, remaining))["data"]
                if not isinstance(active, dict):
                    break
                if self.id not in active:
                    return "confirmed"
                sleep(0.05)
        except _SERVER_ERRORS:
            pass
        return "unconfirmed"


@contextmanager
def phase_catalog(template: str, env: dict):
    """Filtra somente o catálogo do servidor privado desta chamada."""
    role = re.search(r"(?:^|\s)--agent[= ]+evo-(planner|qa|developer)(?:-local)?(?=\s|$)", template)
    if not role or "OPENCODE_CONFIG_CONTENT" in env:
        yield
        return
    allowed = ["read", "glob", "grep"]
    if role[1] != "planner":
        allowed.extend(["edit", "write", "patch"])
    with TemporaryDirectory(prefix="evo-catalog-") as directory:
        root = Path(directory)
        manifest = {"name": "evo-phase-tools", "type": "module", "exports": {".": "./index.js"}}
        (root / "package.json").write_text(json.dumps(manifest), encoding="utf8")
        script = "const allowed = new Set(" + json.dumps(allowed) + """);
export default {
    id: "evo-phase-tools",
    async setup(ctx) {
        await ctx.tool.transform(editor => {
            for (const {id} of editor.list()) {
                if (!allowed.has(id)) editor.remove(id);
            }
        });
    }
};
"""
        (root / "index.js").write_text(script, encoding="utf8")
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"plugins": [root.as_uri()]})
        try:
            yield
        finally:
            del env["OPENCODE_CONFIG_CONTENT"]


@contextmanager
def managed_opencode(template: str, command: str, cwd: Path, startup_timeout: float):
    env = dict(os.environ)
    with phase_catalog(template, env):
        with _private_server(template, command, cwd, startup_timeout, env) as invocation:
            yield invocation


@contextmanager
def _private_server(template, command, cwd, startup_timeout, env):
    match = _STANDALONE.match(template.lstrip())
    password = secrets.token_urlsafe(32)
    env = {**env, "OPENCODE_PASSWORD": password, "OPENCODE_SERVER_PASSWORD": password,
           "OPENCODE_SERVER_USERNAME": "opencode"}
    executable = match["exe"]
    server_args = [executable.strip('"'), "serve", "--hostname", "127.0.0.1", "--port", "0", "--stdio"]
    deadline = monotonic() + startup_timeout
    try:
        server = subprocess.Popen(
            subprocess.list2cmdline(server_args) if os.name == "nt" else server_args,
            cwd=cwd, env=env, shell=os.name == "nt", stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=os.name != "nt",
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
    except OSError:
        yield command, None, None
        return

    session = None
    messages = Queue()

    def read_handshake():
        messages.put(server.stdout.readline(4096))

    reader = Thread(target=read_handshake, daemon=True)
    job = process_job(server) if os.name == "nt" else nullcontext()
    with job:
        try:
            reader.start()
            handshake = json.loads(messages.get(timeout=max(0, deadline - monotonic())))
            session = OpenCodeSession(handshake["url"], password)
            created = session.request(
                "/api/session", max(0.01, deadline - monotonic()), {"directory": str(cwd.resolve())},
            )
            session.id = created["data"]["id"]
            if not re.fullmatch(r"[\w-]+", session.id):
                raise ValueError("Invalid OpenCode session ID")
            connection = f'{executable} run --server "{session.server}" --session "{session.id}"'
            invocation = _STANDALONE.sub(lambda _: connection, command.lstrip(), count=1)
        except _SERVER_ERRORS:
            session = None
        finally:
            if session is None:
                _close_server(server, reader)
        if session is not None:
            try:
                yield invocation, env, session
            finally:
                _close_server(server, reader)
            return
    yield command, None, None


def _close_server(server, reader: Thread) -> None:
    try:
        server.stdin.close()
        server.wait(timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        _terminate_tree(server)
    finally:
        reader.join(timeout=0.5)
        if not reader.is_alive():
            server.stdout.close()


def capabilities(executable=None):
    """Consulta somente a versão da CLI instalada, sem iniciar uma sessão."""
    import shutil

    binary = executable or shutil.which("opencode")
    supported = False if not binary else None
    version = None
    if binary:
        try:
            proc = subprocess.run([binary, "--version"], capture_output=True, timeout=5,
                                  stdin=subprocess.DEVNULL, text=True, errors="replace")
            match = re.fullmatch(r"(?:opencode )?v?(\d+)\.\d+\.\d+", proc.stdout.strip())
            if not proc.returncode and match:
                version = match[0]
                supported = match[1] == "2"
        except (OSError, subprocess.TimeoutExpired):
            pass
    catalog = {
        "supported_profile_names": ["evo-planner", "evo-qa", "evo-developer"],
        "requires": "private standalone server with tool.transform",
        "custom_config_content": "OPENCODE_CONFIG_CONTENT" in os.environ,
        "verified_version": "2.5.1",
    }
    return dict(installed=bool(binary), version=version, profiles=supported, permissions=supported,
                tool_catalog=catalog,
                fresh_session=supported, model_selection=supported, available_models=None)


def session_rejections(session_id, database=None):
    """Somente metadados de ferramentas recusadas na sessão gerenciada atual."""
    import sqlite3
    from contextlib import closing

    if not session_id:
        return []
    db = database or Path(os.getenv("XDG_DATA_HOME") or Path.home()/".local/share")/"opencode/opencode.db"
    try:
        with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True, timeout=0.2)) as conn:
            return conn.execute("""
                SELECT json_extract(data,'$.name'), json_extract(data,'$.state.input.path')
                FROM session_part WHERE session_id=? AND type='tool'
                AND json_extract(data,'$.state.error.type')='permission.rejected'
                ORDER BY time_created, ordinal
            """, (session_id,)).fetchall()
    except (OSError, sqlite3.Error):
        return []


def session_activity(session_id, database=None):
    """Retorna pedidos da sessão atual sem consultar respostas ou mensagens."""
    import sqlite3
    from contextlib import closing

    db = database or Path(os.getenv("XDG_DATA_HOME") or Path.home()/".local/share")/"opencode/opencode.db"
    try:
        with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True, timeout=0.05)) as conn:
            return conn.execute("""
                SELECT CASE
                    WHEN json_extract(data,'$.state.status')='completed' THEN
                        CASE WHEN json_extract(data,'$.name') IN ('read','grep','glob') THEN 'read'
                             WHEN json_extract(data,'$.name') IN ('edit','write','patch') THEN 'edit'
                             ELSE 'other' END
                    ELSE 'other' END,
                    CASE WHEN json_extract(data,'$.name') IN ('read','grep','glob')
                        THEN json_extract(data,'$.name') || ':' || json_extract(data,'$.state.input') END
                FROM session_part WHERE session_id=? AND type='tool'
                AND json_extract(data,'$.state.status') IN ('completed','error')
                ORDER BY time_created, ordinal
            """, (session_id,)).fetchall()
    except (OSError, sqlite3.Error):
        return []


def skill_access(template, profile):
    """A disponibilidade da ferramenta não confirma o carregamento de uma skill."""
    if (profile == "host" and manages_session(template) and "OPENCODE_CONFIG_CONTENT" not in os.environ
            and re.search(r"(?:^|\s)--agent[= ]+evo-(planner|qa|developer)(?:-local)?(?=\s|$)",template)):
        return "tool_filtered"
    return "unknown"
