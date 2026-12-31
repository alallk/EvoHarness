import json

from test_service import login, post, state

from apps.web.server import connect


def test_profile_backup_and_isolation(app):
    c = login(app)

    def profile(**data):
        return post(c, "profile", project="ana", **data)

    values = {"batch": 3, "notifications": False}
    assert profile(options=values, scope="global").json["after"] == values
    assert state(c).json["projects"][0]["settings"] == {}
    assert profile(options=values, scope="global", confirm=True).status_code == 200
    assert state(c).json["projects"][0]["settings"] == values
    assert state(login(app, "leo")).json["projects"][0]["settings"] == {}
    assert profile(options={"batch": 1}, scope="local", confirm=True).status_code == 200
    assert (
        profile(options={"password": "oops"}, scope="local", confirm=True).status_code
        == 400
    )
    assert profile(scope="global", confirm=True).status_code == 200
    assert profile(scope="local", confirm=True).json["after"] == {
        "batch": 1,
        "notifications": False,
    }
    assert profile(scope="restore", confirm=True).status_code == 200
    assert state(c).json["projects"][0]["settings"] == values


def test_seen_and_learning(app, tmp_path):
    a, b = login(app), login(app, "leo")
    with connect(app) as db:
        db.execute(
            "INSERT INTO runs(id,owner,project,source,started,status,ended) VALUES('r','ana','ana','demo',1,'passed',2)"
        )
    assert post(b, "seen", project="ana", run="r").status_code == 404
    assert post(a, "seen", project="ana", run="r").status_code == 200
    assert state(a).json["runs"][0]["seen"]
    history = tmp_path / "ana" / ".harness" / "runs"
    history.mkdir(parents=True)
    for run in ["one", "two"]:
        (history / (run + ".json")).write_text(
            json.dumps(
                {
                    "run_id": run,
                    "results": [
                        {
                            "task_id": "T01",
                            "attempts": [
                                {"attempt": 1, "learning_signals": ["test-first-scope"]}
                            ],
                        }
                    ],
                }
            )
        )
    rule = post(a, "learn", project="ana").json["rules"][0]
    assert not rule["active"] and rule["phase"] == "test_first"
    assert (
        post(a, "learn", project="ana", rule=rule["id"], decision="approve").status_code
        == 400
    )
    assert post(
        a, "learn", project="ana", rule=rule["id"], decision="approve", confirm=True
    ).json["rules"][0]["active"]
    assert not post(
        a, "learn", project="ana", rule=rule["id"], decision="revoke", confirm=True
    ).json["rules"][0]["active"]


def test_profile_file_migration(app):
    c = login(app)
    data = {"project": "ana", "scope": "local"}
    assert (
        post(c, "profile", **data, portable={"version": 2, "options": {}}).status_code
        == 400
    )
    assert (
        post(
            c,
            "profile",
            **data,
            portable={"version": 1, "options": {"password": "secret"}},
        ).status_code
        == 400
    )
    migrated = post(c, "profile", **data, portable={"version": 0, "batch": 4})
    assert migrated.json["after"] == {"batch": 4}
    assert state(c).json["projects"][0]["settings"] == {}
    assert (
        post(
            c,
            "profile",
            **data,
            portable={"version": 1, "options": {"batch": 4}},
            confirm=True,
        ).status_code
        == 200
    )
    assert state(c).json["projects"][0]["settings"] == {"batch": 4}


def test_project_mode_survives_profile_changes(app, tmp_path):
    from apps.web.server import grant
    client = login(app)
    second = tmp_path / "other"
    second.mkdir()
    grant(app, "ana", "second", second, {"demo": ["task", "Other"]})

    def profiles():
        return {p["id"]: p["settings"] for p in state(client).json["projects"]}

    post(client, "profile", project="ana", scope="global", options={"mode":"skill","batch":2}, confirm=True)
    assert profiles()["second"] == {"batch":2}
    post(client, "profile", project="ana", scope="local", options={"batch":4}, confirm=True)
    post(client, "profile", project="second", scope="global", options={"mode":"cli","batch":5}, confirm=True)
    post(client, "profile", project="ana", scope="global", confirm=True)
    assert profiles()["ana"] == {"batch":5, "mode":"skill"}
    assert post(client, "preview", project="ana", source="demo").status_code == 409
    assert post(client, "preview", project="second", source="demo").status_code == 200
    post(client, "profile", project="ana", scope="local", confirm=True)
    assert profiles()["ana"] == {"batch":4,"mode":"skill"}
