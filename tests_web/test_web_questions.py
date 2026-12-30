import json
import subprocess
import time

import pytest
from test_browser import fixture_project
from test_service import login, post, state

from apps.web.server import create_app, grant


@pytest.mark.parametrize("stop", [False, True])
def test_question_reconnect_answer_once_and_acceptance(app, tmp_path, stop):
    repo = tmp_path / "project"
    fixture_project(repo, False)
    script = repo / "agent.py"
    question = json.dumps(
        {
            "status_proposto": "informacao_insuficiente",
            "arquivos_alterados": [],
            "resumo_alteracao": "I need a format",
            "hipotese_ou_duvida": "Which format?",
        }
    )
    script.write_text(
        "import sys,pathlib\np=pathlib.Path(sys.argv[1]).read_text(encoding='utf8')\nif 'use JSON-73' not in p:\n print("
        + repr(question)
        + ")\n sys.exit()\n"
        + script.read_text()
    )
    subprocess.run(["git", "commit", "-am", "ask"], cwd=repo, check=True)
    grant(app, "ana", "demo", repo, {"demo": ["task", "Update result"]})
    first = login(app)
    token = post(first, "preview", project="demo", source="demo").json["preview"]
    assert (
        post(first, "start", project="demo", preview=token, confirm=True).status_code
        == 200
    )
    for _ in range(150):
        run = state(first).json["runs"][0]
        if run.get("questions") or run["ended"]:
            break
        time.sleep(0.2)
    try:
        (q,) = run["questions"]
        assert (
            q["task"] == "T01" and q["phase"] == "implementation" and q["attempt"] == 1
        )
        assert q["question"] == "Which format?" and q["context"] == "I need a format"
        assert (repo / "result.txt").read_text() == "old"
        if stop:
            assert (
                post(first, "stop", project="demo", run=token, confirm=True).status_code
                == 200
            )
            for _ in range(100):
                run = state(first).json["runs"][0]
                if run["ended"]:
                    break
                time.sleep(0.2)
            assert run["status"] == "interrupted" and not run["questions"]
            assert (repo / "result.txt").read_text() == "old"
            return
        post(first, "logout")
        reopened = create_app(tmp_path / "test.db", "https://localhost:7443")
        c = login(reopened)
        assert state(c).json["runs"][0]["questions"] == [q]
        assert not state(login(app, "leo")).json["runs"]
        payload = {
            "project": "demo",
            "run": token,
            "question": q["id"],
            "task": q["task"],
            "answer": "use JSON-73",
            "confirm": True,
        }
        assert post(login(app, "leo"), "answer", **payload).status_code == 404
        for key, value in (
            ("task", "T02"),
            ("answer", " "),
            ("run", "other"),
            ("project", "ana"),
            ("confirm", False),
        ):
            assert post(c, "answer", **{**payload, key: value}).status_code in (
                400,
                409,
            )
        assert post(c, "answer", **payload).status_code == 200
        assert post(c, "answer", **payload).status_code == 409
        for _ in range(150):
            run = state(c).json["runs"][0]
            if run["ended"]:
                break
            time.sleep(0.2)
        assert run["status"] == "passed" and not run["questions"]
        assert (repo / "result.txt").read_text() == "new"
        journal = json.loads(
            next((repo / ".harness/state").glob("*.json")).read_text(encoding="utf8")
        )
        assert len(journal["attempts"]) == 1
    finally:
        if not run["ended"]:
            post(login(app), "stop", project="demo", run=token, confirm=True)
