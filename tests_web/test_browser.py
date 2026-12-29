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


def test_loopback_two_browsers(tmp_path):
    programs = [
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe"),
    ]
    if not all(p.is_file() for p in programs):
        pytest.skip("Chrome e Brave necessários para a matriz Windows")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://localhost:{port}"
    home = tmp_path / "home"
    home.mkdir()
    app = create_app(home / "web.sqlite", url)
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
            "--origin",
            url,
            "serve",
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
    assert (root / "result.txt").read_text() == "old"
