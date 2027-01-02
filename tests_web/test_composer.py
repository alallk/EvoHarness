import pytest

from test_service import login, post


def test_composer_preview(app):
    client = login(app)
    def preview(**options):
        return post(client, "preview", project="ana", source="demo", options=options)
    assert preview(timeout=0).status_code == 400
    assert preview(extend=-1).status_code == 400
    plan = preview(timeout=300, extend=0, validation=50).json
    cmd = plan["command"]
    assert cmd[cmd.index("--timeout")+1] == "300"
    assert cmd[cmd.index("--extend-timeout")+1] == "0"
    assert cmd[cmd.index("--validation-timeout")+1] == "50"
    assert not any(r["sent"] for r in preview().json["options"])


def test_reactivate_saved_batch(app):
    from apps.web.server import connect
    client = login(app)
    values = dict(project="ana", scope="local", options={"batch": 3})
    post(client, "profile", **values, confirm=True)
    with connect(app) as db:
        db.execute("INSERT INTO inactive_options VALUES ('ana','ana','batch')")
    post(client, "profile", **values)
    with connect(app) as db:
        assert db.execute("SELECT name FROM inactive_options").fetchone()
    post(client, "profile", **values, confirm=True)
    with connect(app) as db:
        assert not db.execute("SELECT name FROM inactive_options").fetchone()


def test_advice_is_optional(app, tmp_path, monkeypatch):
    from apps.web.server import connect
    from core import command_log as log
    monkeypatch.setattr(log, "HOME", tmp_path / "private")
    client = login(app)
    root = tmp_path / "ana"
    def preview(**options):
        return post(client, "preview", project="ana", source="demo", options=options).json
    assert preview()["advice"]["reason"] == "insufficient"
    for i in range(2):
        with log.session(root) as run, connect(app) as db:
            db.execute("INSERT INTO runs(id,owner,project,source,started,ended,status) VALUES(?,?,?,?,?,?,?)",
                       (run, "ana", "ana", "demo", i, i+1, "failed"))
            log.stage("T01", "implementation", 1)
            log.finish(log.begin("agent", "private", root, timeout=180), 124)
    plan = preview()
    assert plan["advice"]["value"] == 45 and "--extend-timeout" not in plan["command"]
    assert "private" not in str(plan)
    assert "--extend-timeout" in preview(extend=45)["command"]
    assert "advice" not in preview(extend=0)
    assert "--extend-timeout" not in preview()["command"]


def test_other_database_busy(app, monkeypatch):
    from core.harness_files import machine_run_lock
    from apps.web import runs
    monkeypatch.setattr(runs, "spawn", lambda *args: pytest.fail("spawn"))
    client = login(app)
    plan = post(client, "preview", project="ana", source="demo").json
    with machine_run_lock():
        result = post(client, "start", project="ana", preview=plan["preview"], confirm=True)
    assert result.status_code == 409
    assert result.json["error"] == "machine_busy"


def test_preview_task_budget(app):
    client = login(app)
    response = post(client, "preview", project="ana", source="demo", options={"active":900})
    assert response.status_code == 200
    command = response.json["command"]
    assert command[command.index("--active-limit")+1] == "900"
    assert post(client, "preview", project="ana", source="demo", options={"active":0}).status_code == 400


def test_paused_activity(tmp_path):
    import json
    from apps.web.runs import evidence
    folder = tmp_path / ".harness/state"
    folder.mkdir(parents=True)
    data = dict(task={"id":"A"}, phase="implementation", reason="ACTIVE_LIMIT",
                config={"active_limit_sec":10}, transition="partial",
                attempts=[dict(agent_duration_sec=8, validation_durations_sec={"suite":3})])
    (folder/"a.json").write_text(json.dumps(data))
    info = json.loads(evidence(tmp_path,0)[1])["activity"]
    assert info["remaining"] == 0 and info["paused"] and info["spent"] == 11
    data.update(budget_start=1, reason="", transition="validating")
    data["attempts"].append(dict(agent_duration_sec=2))
    (folder/"a.json").write_text(json.dumps(data))
    info = json.loads(evidence(tmp_path,0)[1])["activity"]
    assert info["remaining"] == 8 and not info["paused"] and info["spent"] == 2


def test_preview_delay(app, tmp_path):
    from apps.web.server import grant
    root = tmp_path / "ana"
    (root / "tasks.yaml").write_text("tasks:\n- {id: T01, title: One, objective: One}\n- {id: T02, title: Two, objective: Two}\n")
    grant(app, "ana", "ana", root, {"demo": ["tasks-file", "tasks.yaml"], "single": ["task", "Test"]})
    client = login(app)
    assert post(client, "preview", project="ana", source="single", options={"delay": 0}).status_code == 400
    preview = post(client, "preview", project="ana", source="demo", options={"delay": 0})
    assert preview.status_code == 200
    command = preview.json["command"]
    assert command[command.index("--task-delay")+1] == "0"
    assert post(client, "preview", project="ana", source="demo", options={"delay": -1}).status_code == 400


def test_invalid_yaml_preview(app, tmp_path):
    from apps.web.server import grant
    root = tmp_path / "ana"
    (root / "tasks.yaml").write_text("- [ ] T01 private-value")
    grant(app, "ana", "ana", root, {"demo": ["tasks-file", "tasks.yaml"]})
    response = post(login(app), "preview", project="ana", source="demo")
    assert response.status_code == 409
    assert response.json["error"] == "invalid_tasks_yaml"
    assert "private-value" not in response.get_data(as_text=True)


def test_preview_calibration(app):
    response = post(login(app), "preview", project="ana", source="demo",
                    options={"calibrate": True, "extend": 0})
    assert response.status_code == 200
    assert "--auto-calibration" in response.json["command"]
    assert next(r for r in response.json["options"] if r["key"] == "calibrate")["suspended"]


def test_preview_wait_effect(app, tmp_path):
    from apps.web.server import grant
    root = tmp_path / "ana"
    (root / "tasks.md").write_text("- [ ] T001 One\n- [ ] T002 Two\n")
    grant(app, "ana", "ana", root, {"demo": ["speckit", "tasks.md"]})
    client = login(app)
    for batch, delay, expected in [(1, 30, 0), (2, 0, 0), (2, 15, 15)]:
        result = post(client, "preview", project="ana", source="demo",
                      options={"batch": batch, "delay": delay})
        assert result.status_code == 200
        row = next(row for row in result.json["options"] if row["key"] == "delay")
        assert row["planned_delay_sec"] == expected
