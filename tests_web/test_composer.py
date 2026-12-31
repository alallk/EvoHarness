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
