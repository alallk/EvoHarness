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


def test_vpn_login_and_network_boundary(tmp_path):
    from apps.web.server import add_user

    origin = "http://100.124.31.57:7443"
    app = create_app(tmp_path / "vpn", origin, vpn_ip="100.124.31.57")
    add_user(app, "ana", "example password 123")
    c = app.test_client()
    peer = {"REMOTE_ADDR": "100.70.2.1"}
    res = c.post(
        "/v1/login",
        base_url=origin,
        environ_base=peer,
        headers={"Origin": origin},
        json={"user": "ana", "password": "example password 123"},
    )
    assert res.status_code == 200 and "HttpOnly" in res.headers["Set-Cookie"]
    assert "Secure" not in res.headers["Set-Cookie"]
    assert c.get("/v1/state", base_url=origin, environ_base=peer).status_code == 200
    assert (
        c.get(
            "/",
            base_url=origin,
            environ_base={"REMOTE_ADDR": "192.168.1.2"},
            headers={"X-Forwarded-For": "100.70.2.1"},
        ).status_code
        == 403
    )
    assert (
        c.post(
            "/v1/logout",
            base_url=origin,
            environ_base=peer,
            headers={"Origin": "http://other"},
            json={},
        ).status_code
        == 403
    )
    for ip in ["0.0.0.0", "8.8.8.8", "127.0.0.1", "100.70.1.2"]:
        with pytest.raises(ValueError):
            create_app(tmp_path / "bad", origin, vpn_ip=ip)
