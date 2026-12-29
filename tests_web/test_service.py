import time

from apps.web.server import revoke

ORIGIN = "https://localhost:7443"


def post(c, path, **data):
    return c.post("/v1/" + path, json=data, headers={"Origin": ORIGIN}, base_url=ORIGIN)


def login(app, name="ana"):
    c = app.test_client()
    r = post(c, "login", user=name, password="example password 123")
    assert r.status_code == 200 and "HttpOnly" in r.headers["Set-Cookie"]
    return c


def state(c):
    return c.get("/v1/state", base_url=ORIGIN)


def test_accounts_sessions_and_revocation(app, monkeypatch):
    c = app.test_client()
    assert state(c).status_code == 401
    assert c.post("/v1/login", json={}, base_url=ORIGIN).status_code == 403
    a, b = login(app), login(app, "leo")
    assert [p["id"] for p in state(b).json["projects"]] == ["leo"]
    for path in ("preview", "start", "stop", "init", "settings", "remove"):
        assert post(b, path, project="ana").status_code == 404
    assert post(a, "arbitrary", project="ana").status_code == 404
    assert a.get("/v2/state", base_url=ORIGIN).status_code == 404
    assert a.get("/", base_url=ORIGIN).status_code == 200
    assert state(a).json["cli"]["version"]
    revoke(app, "ana", "ana")
    assert state(a).json["projects"] == []
    post(a, "logout")
    assert state(a).status_code == 401
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 90000)
    assert state(b).status_code == 401
