import socket
import subprocess
import sys
import time
import urllib.request

import pytest
from test_service import ORIGIN, login, post, state

from apps.web.server import connect, create_app, revoke


def test_audit_allowed_actions(app):
    c = login(app)
    post(c, "preview", project="ana", source="demo")
    post(c, "stop", project="leo", run="private string")
    with connect(app) as db:
        entries = [
            tuple(r)
            for r in db.execute("SELECT actor,action,resource,status FROM audit")
        ]
    assert ("ana", "preview", "ana", 200) in entries
    assert ("ana", "stop", "leo", 404) in entries
    assert "private string" not in str(entries)
    revoke(app, "ana", "ana")
    assert not state(c).json["projects"]


def test_secure_transport_and_backup(tmp_path, app):
    with pytest.raises(ValueError):
        create_app(tmp_path / "unsafe", "http://example.org")
    local = create_app(tmp_path / "dev", "http://localhost:7443")
    assert (
        local.test_client()
        .get(
            "/",
            base_url="http://localhost:7443",
            environ_base={"REMOTE_ADDR": "192.0.2.4"},
        )
        .status_code
        == 403
    )
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"https://localhost:{port}"
    remote = create_app(tmp_path / "proxy", url)
    headers = {"X-Forwarded-Proto": "https", "Host": f"localhost:{port}"}
    internal = f"http://127.0.0.1:{port}"
    client = remote.test_client()
    assert client.get("/", base_url=internal, headers=headers).status_code == 200
    assert (
        client.get(
            "/",
            base_url=internal,
            headers=headers,
            environ_base={"REMOTE_ADDR": "192.0.2.1"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/", base_url=internal, headers={"Host": headers["Host"]}
        ).status_code
        == 403
    )
    assert state(login(app)).status_code == 200
    backup = tmp_path / "web.sqlite"
    backup.write_bytes((tmp_path / "test.db").read_bytes())
    prefix = [
        sys.executable,
        "-m",
        "apps.web",
        "--home",
        str(tmp_path),
        "--origin",
        url,
    ]
    server = subprocess.Popen([*prefix, "serve", "--port", str(port)])
    try:
        req = urllib.request.Request(internal, headers=headers)
        for _ in range(80):
            assert server.poll() is None
            try:
                with urllib.request.urlopen(req, timeout=2) as response:
                    assert b"EvoHarness" in response.read()
                    break
            except ConnectionError:
                time.sleep(0.1)
            except urllib.error.URLError as exc:
                if not isinstance(exc.reason, ConnectionRefusedError):
                    raise
                time.sleep(0.1)
        else:
            pytest.fail("Servidor indisponível")
        db = tmp_path / "restore.sqlite"
        subprocess.run([*prefix, "backup", str(db)], check=True)
        restored = create_app(db, ORIGIN)
        with connect(restored) as restored_db:
            assert (
                restored_db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
            )
        assert state(login(restored)).json["user"] == "ana"
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_proxy_login_enforces_origin_and_secure_cookie(app):
    internal = "http://localhost:7443"
    c = app.test_client()
    credentials = {"user": "ana", "password": "example password 123"}
    headers = {"Origin": ORIGIN, "X-Forwarded-Proto": "https"}
    r = c.post("/v1/login", json=credentials, base_url=internal, headers=headers)
    assert r.status_code == 200 and "Secure" in r.headers["Set-Cookie"]
    for key, value in (
        ("Origin", "https://wrong.example"),
        ("X-Forwarded-Proto", "http"),
        ("X-Forwarded-Proto", "https,http"),
    ):
        assert (
            c.post(
                "/v1/login",
                json=credentials,
                base_url=internal,
                headers={**headers, key: value},
            ).status_code
            == 403
        )


def test_all_interfaces_same_origin_and_login(tmp_path):
    from apps.web.server import add_user

    app = create_app(tmp_path / "all", "http://localhost:7443", bind="0.0.0.0")
    add_user(app, "demo", "example password 123")
    client = app.test_client()
    url = "http://127.0.0.1:7443"
    login_data = {"user": "demo", "password": "example password 123"}
    for peer in ("192.168.1.21", "100.100.1.2"):
        env = {"REMOTE_ADDR": peer}
        assert (
            client.post(
                "/v1/login",
                base_url=url,
                environ_base=env,
                headers={"Origin": url},
                json=login_data,
            ).status_code
            == 200
        )
        assert (
            client.get("/v1/state", base_url=url, environ_base=env).status_code == 200
        )
        assert (
            client.post(
                "/v1/logout",
                base_url=url,
                environ_base=env,
                headers={"Origin": "http://localhost:7443"},
                json={},
            ).status_code
            == 403
        )
    assert client.get("/", base_url="http://evil.example:7443").status_code in (
        400,
        403,
    )
    assert client.get("/", base_url="http://127.0.0.1:7444").status_code == 403
    assert (
        client.get(
            "/", base_url=url, environ_base={"REMOTE_ADDR": "203.0.113.5"}
        ).status_code
        == 200
    )
    restricted = create_app(
        tmp_path / "restricted", "http://localhost:7443", bind="127.0.0.1"
    )
    assert (
        restricted.test_client().get("/", base_url="http://127.0.0.2:7443").status_code
        == 403
    )


@pytest.mark.parametrize(
    ("args", "address"),
    [
        ([], ("0.0.0.0", 7443)),
        (["--port", "8123"], ("0.0.0.0", 8123)),
        (["--bind", "127.0.0.1", "--port", "8124"], ("127.0.0.1", 8124)),
        (["serve", "--port", "8125"], ("0.0.0.0", 8125)),
    ],
)
def test_direct_start_options(app, tmp_path, monkeypatch, args, address):
    from unittest.mock import Mock

    from apps.web import __main__ as cli

    server = Mock()
    monkeypatch.setattr(cli, "Server", server)
    monkeypatch.setattr(cli, "create_app", lambda *a, **kw: app)
    monkeypatch.setattr(sys, "argv", ["apps.web", "--home", str(tmp_path), *args])
    cli.main()
    assert server.call_args.args[0] == address


def test_cli_diagnostic(monkeypatch):
    import subprocess
    from apps.web.server import detect_cli
    from types import SimpleNamespace

    def missing(*args, **kwargs):
        raise FileNotFoundError()

    def failure(*args, **kwargs):
        raise subprocess.TimeoutExpired("cli", 15)

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(ValueError, match="não encontrada"):
        detect_cli()
    monkeypatch.setattr(subprocess, "run", failure)
    with pytest.raises(ValueError, match="respondeu"):
        detect_cli()
    for data in ("invalid", "[]", '{"contract_version":1,"product":"other","version":"1.0.0"}'):
        monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: SimpleNamespace(stdout=data))
        with pytest.raises(ValueError, match="incompatível"):
            detect_cli()
