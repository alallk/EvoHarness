import pytest
from test_service import login, post, state

from apps.web.server import grant


def test_project_catalog(tmp_path, app):
    a = login(app)
    root = tmp_path / "ana"
    with pytest.raises(ValueError):
        grant(app, "ana", "ana", root, {"bad": ["tasks-file", "../leo"]})
    with pytest.raises(ValueError):
        grant(app, "ana", "ana", root, {"bad": ["agent-cmd", "echo hello"]})
    moved = tmp_path / "new"
    root.rename(moved)
    assert not state(a).json["projects"][0]["available"]
    assert post(a, "preview", project="ana", source="demo").status_code == 409
    (moved / "tasks.yaml").write_text(
        "tasks:\n  - id: T01\n    title: Example\n    objective: Do it\n"
    )
    (moved / "tasks.md").write_text("- [ ] T001 First\n- [ ] T002 Second\n")
    grant(
        app,
        "ana",
        "ana",
        moved,
        {
            "one": ["task", "secret text"],
            "two": ["tasks-file", "tasks.yaml"],
            "three": ["speckit", "tasks.md"],
        },
    )
    for key in ["one", "two", "three"]:
        r = post(a, "preview", project="ana", source=key)
        assert r.status_code == 200 and "secret text" not in r.text
    assert r.json["tasks"] == ["T001"]
    assert post(a, "remove", project="ana").status_code == 400
    assert post(a, "remove", project="ana", confirm=True).status_code == 200
    assert state(a).json["projects"] == [] and moved.is_dir()


def test_modes_and_settings(app):
    a = login(app)
    assert (
        post(
            a, "settings", project="ana", options={"agent_cmd": "bad"}, confirm=True
        ).status_code
        == 400
    )
    assert (
        post(
            a, "settings", project="ana", options={"mode": "skill"}, confirm=True
        ).status_code
        == 200
    )
    assert post(a, "preview", project="ana", source="demo").status_code == 409
    assert (
        post(
            a,
            "settings",
            project="ana",
            options={"mode": "cli", "batch": 2},
            confirm=True,
        ).status_code
        == 200
    )
    assert post(a, "preview", project="ana", source="demo", cmd="x").status_code == 400
    assert post(a, "preview", project="ana", source="demo").json["kind"] == "task"


def test_language_contract_and_links(tmp_path, app):
    import os
    import subprocess

    a = login(app)
    r = post(a, "languages", project="ana")
    assert r.status_code == 200
    answers = {q["id"]: q["default"] for q in r.json["questions"]}
    answers["working"] = "pt-BR"
    body = {"project": "ana", "revision": r.json["revision"], "answers": answers}
    assert post(a, "languages", **body).status_code == 200
    assert not (tmp_path / "ana" / ".harness" / "config.yaml").exists()
    assert post(a, "languages", confirm=True, **body).status_code == 200
    assert post(a, "languages", confirm=True, **body).status_code == 409
    external = tmp_path / "leo"
    (external / "test.md").write_text("- [ ] T001 Task")
    link = tmp_path / "ana" / "outside"
    if os.name == "nt":
        subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(link), str(external)], check=True
        )
    else:
        link.symlink_to(external, target_is_directory=True)
    with pytest.raises(ValueError):
        grant(
            app, "ana", "ana", tmp_path / "ana", {"one": ["speckit", "outside/test.md"]}
        )


def test_order_and_batch(app, tmp_path):
    root = tmp_path / "ana"
    spec = root / "tasks.md"
    spec.write_text(
        "- [ ] T002 Later\n- [ ] T001 First\n\nT001 -> T002\n", encoding="utf8"
    )
    grant(app, "ana", "ana", root, {"plan": ["speckit", "tasks.md"]})
    a = login(app)
    assert post(a, "preview", project="ana", source="plan").json["tasks"] == ["T001"]
    post(a, "profile", project="ana", scope="local", options={"batch": 2}, confirm=True)
    plan = post(a, "preview", project="ana", source="plan").json
    assert plan["tasks"] == ["T001", "T002"]
    assert plan["items"][1] == {
        "id": "T002",
        "title": "Later",
        "dependencies": ["T001"],
    }
    assert "[x]" not in spec.read_text()


def test_unavailable_resume(app, tmp_path):
    import json

    root = tmp_path / "ana"
    folder = root / ".harness/state"
    folder.mkdir(parents=True)
    key = "a" * 32
    (folder / (key + ".json")).write_text(
        json.dumps(
            {"schema_version": 1, "transition": "interrupted", "phase": "test_first"}
        )
    )
    grant(app, "ana", "ana", root, {"pending": ["resume", key]})
    result = post(login(app), "preview", project="ana", source="pending")
    assert result.status_code == 409
    assert result.json["error"] == "resume_unavailable"


def test_preview_explains_empty_and_invalid_plan(app, tmp_path):
    root = tmp_path / "ana"
    spec = root / "tasks.md"
    spec.write_text("- [x] T001 Done\n", encoding="utf8")
    grant(app, "ana", "ana", root, {"plan": ["speckit", "tasks.md"]})
    c = login(app)
    for text, reason, issue in (
        ("- [x] T001 Done\n", "plan_empty", "complete"),
        ("# No checklist", "plan_empty", "no_tasks"),
        ("- [ ] T001 Pending\nT999 -> T001\n", "plan_invalid", "unknown_dependency"),
        ("- [ ] T001 secret\n- [ ] T001 secret\n", "plan_invalid", "duplicate_task"),
        (
            "- [ ] T001 A\n- [ ] T002 B\nT001 -> T002\nT002 -> T001",
            "plan_invalid",
            "cycle",
        ),
        ("- [!] T001 secret", "plan_invalid", "checkbox_format"),
    ):
        spec.write_text(text, encoding="utf8")
        response = post(c, "preview", project="ana", source="plan")
        assert response.status_code == 409
        assert response.json["error"] == reason
        assert response.json["issue"]["kind"] == issue
        assert "secret" not in str(response.json)
        assert spec.read_text(encoding="utf8") == text


def test_preview_keeps_project_and_full_title(app, tmp_path):
    root = tmp_path / "ana"
    title = "Ajustar o resultado " + "com detalhes " * 16 + "sem perder o final"
    (root / "tasks.md").write_text(f"- [ ] T014 {title}\n", encoding="utf8")
    grant(app, "ana", "ana", root, {"plan": ["speckit", "tasks.md"]})
    c = login(app)
    plan = post(c, "preview", project="ana", source="plan").json
    assert plan["items"][0]["title"] == title
    assert plan["tasks"] == ["T014"]
    other = tmp_path / "other"
    other.mkdir()
    grant(app, "ana", "other", other, {"demo": ["task", "Other"]})
    assert (
        post(
            c, "start", project="other", preview=plan["preview"], confirm=True
        ).status_code
        == 409
    )


def test_reject_other_directory_and_rollback_removal(app, tmp_path):
    from apps.web.server import connect
    client = login(app)
    root = tmp_path / "ana"
    moved = tmp_path / "old"
    root.rename(moved)
    root.mkdir()
    assert not state(client).json["projects"][0]["available"]
    with pytest.raises(ValueError):
        grant(app, "ana", "ana", root, {"demo":["task","Other"]})
    assert post(client, "preview", project="ana", source="demo").status_code == 409
    grant(app, "ana", "ana", moved, {"demo":["task","Original"]})
    post(client, "profile", project="ana", scope="local", options={"batch":3}, confirm=True)
    with connect(app) as db:
        db.execute("CREATE TRIGGER stop_delete BEFORE DELETE ON projects BEGIN SELECT RAISE(ABORT,'test'); END")
    assert post(client, "remove", project="ana", confirm=True).status_code == 409
    with connect(app) as db:
        assert db.execute("SELECT count(*) FROM personal WHERE owner='ana'").fetchone()[0] == 1
        db.execute("DROP TRIGGER stop_delete")
    assert post(client, "remove", project="ana", confirm=True).status_code == 200
    assert root.is_dir() and moved.is_dir()


def test_schema_migration_and_future_database(tmp_path):
    from apps.web.server import create_app
    import sqlite3
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE marker(value TEXT)")
        db.execute("INSERT INTO marker VALUES ('kept')")
    create_app(path, "https://localhost:7443")
    backup, = tmp_path.glob("old.db.before-v1-*")
    with sqlite3.connect(backup) as db:
        assert db.execute("SELECT value FROM marker").fetchone()[0] == "kept"
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        db.execute("PRAGMA user_version=99")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        create_app(path, "https://localhost:7443")
    assert path.read_bytes() == before


def test_skills_review_is_authorized_and_does_not_send_content(tmp_path,app):
    a=login(app)
    root=tmp_path/"ana"
    path=root/".agents/skills/check/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("private_content_731")
    r=post(a,"skills",project="ana")
    assert r.status_code==200 and b"private_content_731" not in r.data
    answers={q["id"]:q["default"] for q in r.json["questions"]}
    answers.update({"skill_mode":"explicit","planning.agents.check":"yes"})
    body=dict(project="ana",revision=r.json["revision"],answers=answers)
    assert post(a,"skills",**body).status_code==200
    config=root/".harness/config.yaml"
    assert not config.exists()
    assert post(a,"skills",**body,confirm=True).status_code==200
    assert "agents.check" in config.read_text()
    assert post(a,"skills",**body,confirm=True).status_code==409
    assert post(login(app,"leo"),"skills",project="ana").status_code==404
