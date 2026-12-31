"""Aceite em loopback com a CLI instalada e agentes determinísticos."""

import json
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_service import login, post, state

from apps.web.server import add_user, create_app, grant

playwright = pytest.importorskip("playwright.sync_api")


def fixture_project(repo, node):
    repo.mkdir()

    def git(*args):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

    git("init")
    git("config", "user.name", "Web Test")
    git("config", "user.email", "test@example.org")
    (repo / ".gitignore").write_text(".harness/\n")
    (repo / "result.txt").write_text("old")
    response = json.dumps(
        {
            "status_proposto": "alteracao_aplicada",
            "arquivos_alterados": ["result.txt"],
            "resumo_alteracao": "OK",
            "hipotese_ou_duvida": None,
        }
    )
    if node:
        (repo / "agent.cjs").write_text(
            'require("fs").writeFileSync("result.txt","new");console.log('
            + json.dumps(response)
            + ")"
        )
        (repo / "check.cjs").write_text(
            'process.exit(require("fs").readFileSync("result.txt","utf8")==="new"?0:1)'
        )
        agent = "node agent.cjs"
        check = "node check.cjs"
    else:
        (repo / "agent.py").write_text(
            "from pathlib import Path\nPath('result.txt').write_text('new')\nprint("
            + repr(response)
            + ")"
        )
        (repo / "check.py").write_text(
            "from pathlib import Path\nraise SystemExit(Path('result.txt').read_text()!='new')"
        )
        agent = f'"{sys.executable}" agent.py'
        check = f'"{sys.executable}" check.py'
    (repo / ".harness").mkdir()
    (repo / ".harness/config.yaml").write_text(
        json.dumps(
            {
                "agent_cmd": agent + ' "{prompt_file}"',
                "verify": check,
                "allowed_commands": [check],
            }
        )
    )
    git("add", ".")
    git("commit", "-qm", "base")


@pytest.mark.parametrize("direct", [False, True], ids=["localhost", "direct-ip"])
def test_loopback_two_browsers(tmp_path, direct):
    programs = [
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe"),
    ]
    if not all(p.is_file() for p in programs):
        pytest.skip("Chrome e Brave necessários para a matriz Windows")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    host = "127.0.0.1" if direct else "localhost"
    url = f"http://{host}:{port}"
    home = tmp_path / "home"
    home.mkdir()
    app = create_app(
        home / "web.sqlite", f"http://localhost:{port}", bind=host if direct else None
    )
    password = secrets.token_hex(16)
    for user in ("alpha", "beta"):
        fixture_project(tmp_path / user, user == "beta")
        add_user(app, user, password)
        grant(
            app, user, user, tmp_path / user, {"check": ["task", "Atualizar resultado"]}
        )
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "apps.web",
            "--home",
            str(home),
            *(
                ["serve", "--bind", host, "--port", str(port)]
                if direct
                else ["--origin", url, "serve"]
            ),
        ]
    )
    try:
        for _ in range(120):
            assert server.poll() is None
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        with playwright.sync_playwright() as pw:
            for executable, user in zip(programs, ("alpha", "beta")):
                browser = pw.chromium.launch(
                    executable_path=str(executable), headless=True
                )
                ctx = browser.new_context(viewport={"width": 1200, "height": 790})
                page = ctx.new_page()
                page.set_default_timeout(10000)
                errors = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                response = page.goto(url)
                assert response.ok, (
                    response.status,
                    page.locator("body").inner_text()[:500],
                    errors,
                )
                page.fill("[name=user]", user)
                page.fill("[name=password]", password)
                page.click("#login button")
                page.wait_for_selector("#source")
                assert page.locator("#list").inner_text() == user
                other = "alpha" if user == "beta" else "beta"
                assert (
                    page.request.post(
                        url + "/v1/preview",
                        headers={"Origin": url},
                        data={"project": other, "source": "check"},
                    ).status
                    == 404
                )
                ctx.set_offline(True)
                page.click("#reload")
                page.wait_for_selector("#details[inert]")
                ctx.set_offline(False)
                page.click("#reload")
                page.wait_for_selector("#details:not([inert])")
                page.click("#details .primary")
                page.click("#accept")
                page.wait_for_selector(".row")
                page.close()
                page = ctx.new_page()
                response = page.goto(url)
                assert response.ok, (
                    response.status,
                    page.locator("body").inner_text()[:500],
                    errors,
                )
                page.wait_for_selector(".row")
                for _ in range(30):
                    label = page.locator(".row .badge").first.inner_text()
                    if label != "Em andamento":
                        break
                    page.wait_for_timeout(600)
                assert label == "Aprovada", label
                history = page.request.get(url + "/v1/state").json()["runs"]
                assert len(history) == 1 and history[0]["project"] == user
                reports = list((tmp_path / user / ".harness/runs").glob("*.json"))
                assert len(reports) == 1
                report = json.loads(reports[0].read_text(encoding="utf8"))
                assert (
                    history[0]["status"] == "passed"
                    and report["summary"]["passed_tasks"] == 1
                )
                assert (tmp_path / user / "result.txt").read_text() == "new"
                assert not errors
                page.click("#exit")
                page.wait_for_selector("#signin")
                browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_real_stop(app, tmp_path):
    root = tmp_path / "slow"
    fixture_project(root, False)
    agent = root / "agent.py"
    agent.write_text("import time\ntime.sleep(15)\n" + agent.read_text())
    subprocess.run(["git", "commit", "-am", "slow"], cwd=root, check=True)
    grant(app, "ana", "slow", root, {"demo": ["task", "Update result"]})
    token = post(login(app), "preview", project="slow", source="demo").json["preview"]
    c = login(app)
    assert (
        post(c, "start", project="slow", preview=token, confirm=True).status_code == 200
    )
    for _ in range(100):
        if list((root / ".harness/state").glob("*.json")):
            break
        time.sleep(0.1)
    time.sleep(0.5)
    assert post(c, "stop", project="slow", run=token, confirm=True).status_code == 200
    for i in range(180):
        run = state(c).json["runs"][0]
        if run["ended"]:
            break
        time.sleep(0.1)
    assert run["status"] == "interrupted", run
    entries = post(c, "commands", project="slow", run=token).json["entries"]
    assert entries[0]["kind"] == "cli"
    assert (root / "result.txt").read_text() == "old"


def test_speckit_confirmation_in_browser(tmp_path):
    import threading

    from werkzeug.serving import make_server

    chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
    if not chrome.is_file():
        pytest.skip("Chrome necessário para o aceite da prévia")
    root = tmp_path / "demo"
    root.mkdir()
    spec = root / "tasks.md"
    title = (
        "Revisar a integração e conferir o resultado em um segundo dispositivo remoto"
    )
    text = f"- [ ] T002 Segunda\n- [ ] T001 {title}\n\nT001 -> T002\n"
    spec.write_text(text, encoding="utf8")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    origin = f"http://localhost:{port}"
    app = create_app(tmp_path / "demo.db", origin)
    password = secrets.token_hex(16)
    add_user(app, "demo", password)
    grant(app, "demo", "demo", root, {"sprint": ["speckit", "tasks.md"]})
    from apps.web.server import connect

    add_user(app, "visitor", password)
    events = [
        {
            "task": "T001",
            "phase": phase,
            "attempt": 1,
            "limit": 3,
            "seconds": 5,
            "result": "acceptance",
        }
        for phase in ("planning", "implementation")
    ]
    with connect(app) as db:
        db.execute(
            "INSERT INTO runs(id,owner,project,source,status,started,ended,task) VALUES ('abc','demo','demo','sprint','failed',?,?, 'T001')",
            (time.time() - 10, time.time()),
        )
        db.execute("INSERT INTO timelines VALUES ('abc',?)", (json.dumps(events),))
    server = make_server("127.0.0.1", port, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome))
            page = browser.new_page(viewport={"width": 390, "height": 760})
            page.set_default_timeout(6000)
            starts = []
            page.on(
                "request",
                lambda req: (
                    starts.append(req) if req.url.endswith("/v1/start") else None
                ),
            )
            page.goto(origin)
            page.fill("[name=user]", "demo")
            page.fill("[name=password]", password)
            page.click("#login button")
            page.wait_for_selector("#source")
            for batch in (1, 2):
                if batch == 2:
                    assert page.request.post(
                        origin + "/v1/profile",
                        headers={"Origin": origin},
                        data={
                            "project": "demo",
                            "scope": "local",
                            "options": {"batch": 2},
                            "confirm": True,
                        },
                    ).ok
                page.click("#details .primary")
                page.wait_for_selector("#modal[open]")
                summary = page.locator("#content")
                visible = summary.inner_text()
                assert (
                    title in visible and "T001" in visible and "Projeto demo" in visible
                )
                assert page.locator("#modal").evaluate(
                    "e => e.scrollWidth <= e.clientWidth"
                )
                assert (
                    "Parar na primeira falha" in visible and "--isolated" not in visible
                )
                if batch == 1:
                    assert "T002" not in visible
                else:
                    assert (
                        visible.index("T001") < visible.index("T002")
                        and "Depende de T001" in visible
                    )
                assert "Tempo do agente" in visible and "--extend-timeout" in visible
                assert "Origem" in visible
                summary.locator("summary").click()
                for flag in (
                    "--speckit",
                    f"--batch-size {batch}",
                    "--isolated",
                    "--non-interactive",
                ):
                    assert flag in summary.inner_text()
                if batch == 1:
                    page.fill("#content [name=timeout]", "0")
                    assert page.is_disabled("#accept")
                    page.fill("#content [name=timeout]", "300")
                    page.select_option("#content [name=batch]", "2")
                    assert page.is_disabled("#accept")
                    page.get_by_text("Atualizar prévia", exact=True).click()
                    page.wait_for_selector("#accept:enabled")
                    assert "T002" in summary.inner_text()
                    assert "--batch-size 2" in summary.locator("code").text_content()
                    assert "--timeout 300" in summary.locator("code").text_content()
                    assert "Escolha nesta execução" in summary.inner_text()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.click("#cancel")
            assert not starts and spec.read_text(encoding="utf8") == text
            spec.write_text("- [ ] T001 secret\n- [ ] T001 secret\n", encoding="utf8")
            page.click("#details .primary")
            page.wait_for_selector("#modal[open]")
            assert "Linha 2 · T001 · ID repetido" in page.inner_text("#modal")
            assert "secret" not in page.inner_text("#modal")
            assert page.is_hidden("#accept") and not starts
            page.click("#cancel")
            spec.write_text(text, encoding="utf8")
            for _ in range(2):
                page.reload()
                page.wait_for_selector(".run-summary")
                assert "Implementação" in page.inner_text(".run-summary")
                assert "1/3" in page.inner_text(".run-summary")
                page.get_by_text("Eventos (2)", exact=False).first.click()
                assert page.locator("#details ol li").count() == 2
                page.locator("#details details select").select_option("implementation")
                assert page.locator("#details ol li").count() == 1
                assert "1/3" in page.inner_text("#details ol")
                assert "falha no teste de aceite" in page.inner_text("#details")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

            events[-1].update(
                result="weak_acceptance",
                controls=[{"target": "Item.name", "kind": "missing"}],
                suite_passed=True,
            )
            with connect(app) as db:
                db.execute(
                    "UPDATE timelines SET events=? WHERE run='abc'",
                    (
                        json.dumps(
                            {
                                "events": events,
                                "activity": {
                                    "transition": "partial",
                                    "preserved": True,
                                },
                            }
                        ),
                    ),
                )
            page.reload()
            page.wait_for_selector(".badge.partial")
            assert "Item.name" in page.inner_text(".row")
            assert "implementação preservada" in page.inner_text(".row")
            assert "suíte de regressão passou" in page.inner_text(".row")

            def request(client, options):
                return client.request.post(
                    origin + "/v1/preview",
                    headers={"Origin": origin},
                    data={"project": "demo", "source": "sprint", "options": options},
                )

            assert request(page, {"agent_cmd": "echo malicious"}).status == 400
            other = browser.new_page()
            other.goto(origin)
            other.fill("[name=user]", "visitor")
            other.fill("[name=password]", password)
            other.click("#login button")
            other.wait_for_selector("#exit")
            response = other.request.get(origin + "/v1/state").json()
            assert response["runs"] == [] and response["projects"] == []
            assert request(other, {}).status == 404
            browser.close()
    finally:
        server.shutdown()
        thread.join()


def test_dirty_checkout_blocks_start_before_spawn(app, tmp_path, monkeypatch):
    root = tmp_path / "dirty"
    fixture_project(root, False)
    grant(app, "ana", "dirty", root, {"demo": ["task", "Update result"]})
    c = login(app)
    token = post(c, "preview", project="dirty", source="demo").json["preview"]
    (root / "private.txt").write_text("keep")
    monkeypatch.setattr("apps.web.runs.spawn", lambda *_: pytest.fail("spawn"))
    result = post(c, "start", project="dirty", preview=token, confirm=True)
    assert result.status_code == 409 and result.json == {"error": "dirty_worktree"}
    assert not state(c).json["runs"] and (root / "private.txt").read_text() == "keep"


def test_notification_opens_question_and_survives_reload(tmp_path):
    import threading

    from werkzeug.serving import make_server

    from apps.web.server import connect
    from core.questions import Channel

    chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
    if not chrome.is_file():
        pytest.skip("Chrome necessário para as notificações")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    origin = f"http://localhost:{port}"
    app = create_app(tmp_path / "web.db", origin)
    pwd = secrets.token_hex(16)
    add_user(app, "demo", pwd)
    for name in ("alpha", "beta"):
        (tmp_path / name).mkdir()
        grant(app, "demo", name, tmp_path / name, {"demo": ["task", "Update"]})
    with connect(app) as db:
        db.execute(
            "INSERT INTO runs (id,owner,project,source,status,started) VALUES ('abc','demo','beta','demo','running',?)",
            (time.time(),),
        )
    channel = Channel(app.config["QUESTIONS"], "abc", tmp_path / "beta")
    server = make_server("127.0.0.1", port, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome))
            page = browser.new_page(viewport={"width": 390, "height": 760})
            page.set_default_timeout(6500)
            page.goto(origin)
            page.fill("[name=user]", "demo")
            page.fill("[name=password]", pwd)
            page.click("#login button")
            page.wait_for_selector("#source")
            page.wait_for_selector(".run-summary")
            assert "beta" in page.inner_text("#details")
            page.get_by_role("button", name="alpha", exact=True).click()
            page.get_by_text("Acompanhar execução", exact=False).click()
            assert "beta" in page.inner_text("#details")
            q = channel.publish(
                "T014", "implementation", 1, "Qual formato?", "<b>Contexto</b>", "task"
            )
            page.click("#reload")
            page.click(".question-alert")
            assert "Qual formato?" in page.inner_text("#modal")
            assert page.locator("#modal b").count() == 0
            page.reload()
            page.click(".question-alert")
            assert "T014" in page.inner_text("#modal")
            page.fill("#decision", "Usar JSON")
            page.click("#accept")
            page.wait_for_selector(".question-alert", state="detached")
            assert channel.read(q["id"]) == "Usar JSON"
            browser.close()
    finally:
        server.shutdown()
        thread.join()


def test_resume_authorized_cleanup(app, tmp_path):
    root = tmp_path / "resume"
    fixture_project(root, False)
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    token = "a" * 32
    folder = root / ".harness" / "state"
    folder.mkdir(parents=True, exist_ok=True)
    journal = folder / (token + ".json")
    head = git("rev-parse", "HEAD")
    journal.write_text(json.dumps(dict(schema_version=1, transition="cleaning", base=head,
                                       candidate=head, publication=None, task={"id":"T01"},
                                       original_branch=git("branch", "--show-current"))))
    grant(app, "ana", "resume", root, {"continue": ["resume", token]})
    c = login(app)
    plan = post(c, "preview", project="resume", source="continue").json
    assert not plan["advanced"] and "--resume" in plan["command"]
    assert post(c, "start", project="resume", preview=plan["preview"], confirm=True).status_code == 200
    for _ in range(100):
        run = state(c).json["runs"][0]
        if run["ended"]:
            break
        time.sleep(.1)
    assert run["status"] == "passed"
    assert json.loads(journal.read_text())["transition"] == "completed"
    assert git("rev-parse", "HEAD") == head
