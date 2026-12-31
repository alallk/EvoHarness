"""Painel da Web com respostas sintéticas e sem acesso ao serviço instalado."""

from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")
STATIC = Path(__file__).resolve().parents[1] / "apps/web/static"
CHROME = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")


@pytest.fixture
def dashboard():
    event = dict(task="T014", phase="implementation", attempt=2, limit=3,
                 result="acceptance", at="2026-12-31T12:00:00Z")
    run = dict(id="12345678", project="Projeto exemplo", source="spec-kit",
               task="T014", phase="implementation", status="failed", guidance="acceptance",
               started=1798718300, ended=1798718400, attempt=2, activity={},
               events=[dict(event, phase="planning", result="passed"), event])
    project = dict(id=run["project"], settings={}, available=True, sources={"demo": "task"})
    state = dict(user="demo", projects=[project], cli={"version": "1.0"}, runs=[run])
    with pw.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=str(CHROME) if CHROME.exists() else None)
        page = browser.new_page(viewport={"width": 360, "height": 800}, has_touch=True, is_mobile=True)
        page.set_default_timeout(3000)

        def route(req):
            path = req.request.url.split("example.test")[-1]
            if path == "/v1/state":
                req.fulfill(json=state)
            elif path in ("/", "/static/web.js", "/static/web.css"):
                req.fulfill(path=STATIC / (path.split("/")[-1] or "index.html"))
            else:
                req.abort()

        page.route("**/*", route)
        page.goto("https://example.test/")
        page.wait_for_selector(".row")
        yield page, run
        browser.close()


def test_status_before_controls(dashboard):
    page, run = dashboard
    for status, guidance, phrase in [
        ("failed", "acceptance", "Confira o critério"),
        ("running", "running", "Nenhuma ação"),
        ("running", "waiting", "resposta"),
        ("stopping", "stopping", "Aguarde"),
        ("passed", "passed", "concluída"),
        ("partial", "partial", "Revise"),
        ("unknown", "unknown", "servidor"),
        ("interrupted", "interrupted", "interrupção"),
        ("unverified", "unverified", "resultado"),
    ]:
        run.update(status=status, guidance=guidance,
                   ended=None if status in ("running", "stopping") else 1798718400)
        page.evaluate("refresh()")
        action = page.locator(".next-action").first
        assert phrase in action.inner_text()
        assert action.bounding_box()["y"] + action.bounding_box()["height"] < 800
        assert "Projeto exemplo" in page.inner_text(".run-heading")
        assert "T014" in page.inner_text(".run-summary")
    page.context.set_offline(True)
    page.unroute("**/*")
    page.evaluate("refresh()")
    assert "Sem conexão" in page.inner_text(".next-action")
    assert page.locator("#details").evaluate("n => n.inert")


def test_event_diagnosis(dashboard):
    page, run = dashboard
    run.update(guidance="failed")
    run["events"][-1].update(result="verify_suite", origin="ENVIRONMENT_FAILURE")
    page.evaluate("refresh()")
    page.locator(".row summary").click()
    page.locator(".row select").select_option("planning")
    page.get_by_role("button", name="Ver evento da tentativa").click()
    assert "Implementação" in page.inner_text("#modal")
    assert "2/3" in page.inner_text("#modal")
    assert "dependências" in page.inner_text("#modal")
    page.evaluate("refresh()")
    page.keyboard.press("Escape")
    assert page.locator(".row select").input_value() == "planning"
    assert page.locator(".row li").count() == 1
    assert page.inner_text(".run-heading") == run["project"]
    run.update(events=[])
    page.evaluate("refresh()")
    assert "Sem eventos" in page.inner_text(".run-summary")
    assert "diário" in page.inner_text(".next-action")
    assert not page.locator(".event-link").count()
