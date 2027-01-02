"""Painel da Web com respostas sintéticas e sem acesso ao serviço instalado."""

from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")
STATIC = Path(__file__).resolve().parents[1] / "apps/web/static"
CHROME = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")


@pytest.fixture
def dashboard():
    event = {
        "task": "T014",
        "phase": "implementation",
        "attempt": 2,
        "limit": 3,
        "result": "acceptance",
        "at": "2026-12-31T12:00:00Z",
    }
    run = {
        "id": "12345678",
        "project": "Projeto exemplo",
        "source": "spec-kit",
        "task": "T014",
        "phase": "implementation",
        "status": "failed",
        "guidance": "acceptance",
        "started": 1798718300,
        "ended": 1798718400,
        "attempt": 2,
        "activity": {},
        "events": [dict(event, phase="planning", result="passed"), event],
    }
    project = {
        "id": run["project"],
        "settings": {},
        "available": True,
        "sources": {"demo": "task"},
    }
    state = {
        "user": "demo",
        "projects": [project],
        "cli": {"version": "1.0"},
        "runs": [run],
    }
    with pw.sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=str(CHROME) if CHROME.exists() else None
        )
        page = browser.new_page(
            viewport={"width": 360, "height": 800}, has_touch=True, is_mobile=True
        )
        page.set_default_timeout(3000)

        def route(req):
            path = req.request.url.split("example.test")[-1]
            if path == "/v1/state":
                req.fulfill(json=state)
            elif path == "/v1/preview":
                req.fulfill(
                    json={
                        "source": "demo",
                        "kind": "task",
                        "command": ["run", "a" * 200],
                        "tasks": ["T014"],
                        "items": [],
                        "advanced": True,
                    }
                )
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
        run.update(
            status=status,
            guidance=guidance,
            ended=None if status in ("running", "stopping") else 1798718400,
        )
        page.evaluate("refresh()")
        action = page.locator(".next-action").first
        assert phrase in action.inner_text()
        assert action.bounding_box()["y"] + action.bounding_box()["height"] < 800
        assert "Projeto exemplo" in page.inner_text(".run-heading")
        assert "T014" in page.inner_text(".run-summary")
    page.route("**/v1/state", lambda request: request.abort())
    page.evaluate("refresh()")
    assert "Sem conexão" in page.inner_text(".next-action")
    assert page.locator("#details").evaluate("n => n.inert")
    page.unroute("**/v1/state")
    page.evaluate("refresh()")
    assert not page.locator("#details").evaluate("n => n.inert")
    assert "Sem conexão" not in page.inner_text(".next-action")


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


def test_mobile_layout(dashboard):
    page, run = dashboard
    run["source"] = "source" * 32
    run.update(status="running", ended=None, guidance="running")
    page.evaluate("refresh()")
    for width in (320, 360, 390):
        page.set_viewport_size({"width": width, "height": 800})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("""Array.from(document.querySelectorAll(
            "button,select,summary,input")).filter(e=>e.getClientRects().length)
            .every(e=>e.offsetHeight>=44 && e.offsetWidth>=44)""")
        page.get_by_role("button", name="Parar", exact=True).tap()
        assert "Solicitar parada" in page.inner_text("#modal")
        page.tap("#cancel")
    run.update(status="passed", ended=1798718400, guidance="passed")
    page.evaluate("refresh()")
    for width in (320, 360, 390):
        page.set_viewport_size({"width": width, "height": 800})
        page.tap("#details .primary")
        page.tap(".plan summary")
        page.set_viewport_size({"width": width, "height": 360})
        assert page.locator("#modal").evaluate("e=>e.scrollWidth<=e.clientWidth")
        for selector in ("#accept", "#cancel"):
            box = page.locator(selector).bounding_box()
            assert box["y"] >= 0 and box["y"] + box["height"] <= 360
        page.tap("#cancel")
    page.evaluate("""() => {
        data.projects.push({...data.projects[0], id:"beta"}, {...data.projects[0], id:"gamma"});
        render();
    }""")
    page.select_option("#project-select", "gamma")
    assert "gamma" in page.inner_text("#details")
    page.select_option("#project-select", run["project"])
    page.focus("#source")
    page.evaluate("refresh()")
    assert page.evaluate("document.activeElement.id") == "source"


def test_mobile_decision_and_desktop_keyboard(dashboard):
    page, run = dashboard
    run.update(
        status="running",
        ended=None,
        guidance="waiting",
        questions=[
            {
                "task": "T014",
                "phase": "implementation",
                "attempt": 2,
                "id": "question",
                "question": "Qual formato?",
                "context": "Contexto " * 90,
            }
        ],
    )
    page.evaluate("refresh()")
    page.tap(".question-alert")
    page.fill("#decision", "Arquivo único")
    page.set_viewport_size({"width": 320, "height": 360})
    page.evaluate("refresh()")
    assert page.input_value("#decision") == "Arquivo único"
    assert page.locator("#accept").bounding_box()["y"] < 315
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.tap("#cancel")
    page.set_viewport_size({"width": 1280, "height": 800})
    page.focus(".event-link")
    page.keyboard.press("Enter")
    assert "Evento da tentativa" in page.inner_text("#modal")
    # A delayed close from the question must not consume the event dialog's focus handler.
    page.evaluate("document.getElementById('modal').dispatchEvent(new Event('close'))")
    page.evaluate("refresh()")
    page.keyboard.press("Escape")
    page.wait_for_selector(".event-link:focus")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.textContent") == "Parar"
    page.keyboard.press("Enter")
    assert "Solicitar parada" in page.inner_text("#modal")
    page.keyboard.press("Escape")
    assert page.locator("#modal").is_hidden()


def test_review_drafts_require_explicit_send(dashboard):
    page, run = dashboard
    question = {
        "id": "q1",
        "task": "T014",
        "phase": "implementation",
        "attempt": 3,
        "question": "Qual é o resultado esperado?",
        "context": "total",
        "decision": {
            "objective": "Publicar o total",
            "previous_hypothesis": "O cálculo pode descartar o valor",
            "criteria": [
                {
                    "id": "A",
                    "description": "Total igual a 1",
                    "status": "FAILED",
                    "cases": ["<b>total</b>"],
                    "repeated": [True],
                    "omitted": 2,
                },
                {"id": "B", "description": "Unidade", "status": "PASSED", "cases": []},
            ],
            "alternatives": [{"criteria":["A"],"consequence":"Manter todos os casos"}],
            "suggestions": ["Permitir equivalentes", "Corrigir o produto"],
        },
    }
    run.update(status="running", ended=None, guidance="waiting", questions=[question])
    sent = []

    def capture(route):
        sent.append(route.request.post_data_json)
        run.update(questions=[], guidance="running")
        route.fulfill(json={"ok": True})

    page.route("**/v1/answer", capture)
    page.evaluate("refresh()")
    page.tap(".question-alert")
    body = page.inner_text("#content")
    for item in (
        "Implementação",
        "Publicar o total",
        "Total igual a 1",
        "Unidade",
        "O cálculo pode descartar",
        "Manter todos os casos",
        "<b>total</b>",
        "mais 2",
        "Já falhava",
    ):
        assert item in body
    assert page.locator("#content b").count() == 0
    assert page.input_value("#decision") == ""
    assert page.locator("#accept").is_disabled()
    page.tap(".suggestion button")
    assert page.input_value("#decision") == "Permitir equivalentes"
    page.fill("#decision", "Permitir equivalentes com total 1")
    page.evaluate("refresh()")
    assert not sent
    assert page.input_value("#decision") == "Permitir equivalentes com total 1"
    assert page.locator("#modal").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.tap("#accept")
    page.wait_for_selector("#modal", state="hidden")
    assert len(sent) == 1
    assert sent[0]["answer"] == "Permitir equivalentes com total 1"
    assert sent[0]["question"] == "q1" and sent[0]["confirm"]


def test_journal_mobile(dashboard):
    page, run = dashboard
    page.set_viewport_size({"width": 360, "height": 760})
    row = dict(id="key", task="T1", phase="test", kind="agent", attempt=2, status="ok", previous=1)

    def commands(route):
        body = route.request.post_data_json
        if "compare" in body:
            route.fulfill(json={"changes":[{"kind":"agent","position":1,"changes":{"stdout":["old","new"*300]}}]})
        elif "detail" in body:
            route.fulfill(json=dict(row, stdout="answer"*200))
        else:
            route.fulfill(json={"entries":[row]})

    page.route("**/v1/commands", commands)
    page.get_by_text("Comandos e resultados", exact=True).first.click()
    page.locator("#content pre").filter(has_text="answer").first.wait_for(timeout=4000)
    page.evaluate("window.copied='';Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>window.copied=text}})")
    page.get_by_text("Copiar dados filtrados", exact=True).click()
    page.wait_for_function("window.copied.includes('answer') && !window.copied.includes('secret731')", timeout=4000)
    page.get_by_text("Comparar com a tentativa 1", exact=True).click()
    page.locator("#content pre").filter(has_text="new").wait_for(timeout=4000)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth && document.querySelector('#content').scrollWidth <= document.querySelector('#content').clientWidth")
    run["id"] = "another"
    page.evaluate("refresh()")
    page.locator("#modal").wait_for(state="hidden", timeout=5000)
    assert not page.locator("#content pre").count()


def test_suggestion_requires_new_preview(dashboard):
    page, run = dashboard
    calls = []

    def route(req):
        options = req.request.post_data_json["options"]
        calls.append(options)
        plan = dict(tasks=["T014"], kind="task", source="demo", command=["run"], items=[],
                    options=[dict(flag="--extend-timeout", key="extend", value=options.get("extend", 0),
                                  minimum=0, sent=bool(options), origin="explicit" if options else "default")])
        if not options:
            plan["advice"] = dict(reason="timeout", task="T014", extra=45, limit=180,
                                  runs=["abc", "def"], inherited=True, value=45)
        req.fulfill(json=plan)

    page.route("**/v1/preview", route)
    page.tap("#details .primary")
    page.get_by_text("Manter configuração", exact=True).click()
    assert calls == [{}] and page.locator("[name=extend]").input_value() == "0"
    page.tap("#cancel")
    page.tap("#details .primary")
    page.get_by_text("Usar sugestão na prévia", exact=True).click()
    page.get_by_text("Desfazer escolha", exact=True).wait_for()
    assert calls[-1] == {"extend": 45}
    assert page.locator("#modal").is_visible()
    page.fill("[name=extend]", "17")
    assert page.is_disabled("#accept")
    page.tap("#cancel")


def test_composer_language(dashboard):
    page, _ = dashboard
    page.route("**/v1/preview", lambda req: req.fulfill(json={
        "kind":"task","tasks":["T01"],"items":[],"source":"demo","command":["run"],
        "options":[dict(flag="--timeout", key="timeout", value=180, minimum=1, origin="project", sent=False)],
        "advice":{"reason":"insufficient"},
    }))
    for lang, text, hint in (("pt-BR","Tempo do agente","Faltam duas execuções"),
                             ("en","Agent timeout","Two comparable runs")):
        assert page.locator("html").get_attribute("lang") == lang
        page.tap("#details .primary")
        page.wait_for_selector("[name=timeout]")
        assert text in page.inner_text("#content") and hint in page.inner_text("#content")
        page.tap("#cancel")
        page.tap("#language")


def test_timeline_mobile(dashboard):
    page, run = dashboard
    page.set_viewport_size({"width":360,"height":760})
    events = [dict(id="op", event="start", kind="validation", task="T1", phase="test", attempt=2,
                   sequence=1, command="check public API", at="2027-01-01T12:30:00Z"),
              dict(id="op", event="end", status="error", sequence=2, exit=1, seconds=2,
                   stdout="answer " * 250, stderr="broken")]
    def serve(route):
        body = route.request.post_data_json
        route.fulfill(json=dict(events=events[body["after"]:],cursor=2,more=False)
                      if "after" in body else dict(entries=[]))
    page.route("**/v1/commands", serve)
    page.get_by_text("Comandos e resultados", exact=True).first.click()
    page.get_by_text("Linha do tempo",exact=True).click()
    page.get_by_text("Expandir tudo",exact=True).click()
    page.locator(".timeline pre").filter(has_text="broken").first.wait_for(timeout=4000)
    assert "check public API" in page.inner_text(".timeline")
    assert page.evaluate("document.querySelector('#content').scrollWidth <= document.querySelector('#content').clientWidth")


def test_timeline_reconnect(dashboard):
    page, run = dashboard
    run["ended"] = None
    page.evaluate("refresh()")
    after = []
    def serve(route):
        body = route.request.post_data_json
        if "after" not in body:
            return route.fulfill(json=dict(entries=[]))
        after.append(body["after"])
        if len(after)==2:
            return route.abort()
        if len(after)==1:
            return route.fulfill(json=dict(events=[dict(event="start",sequence=1,kind="agent",
                task="A",phase="planning",attempt=1,command="once",id="x")], cursor=1,more=True))
        if len(after)==3:
            return route.fulfill(json=dict(events=[dict(event="end",sequence=2,status="ok",
                stdout="reconnected",id="x")],cursor=2))
        route.fulfill(status=404,json={})
    page.route("**/v1/commands", serve)
    page.get_by_text("Comandos e resultados",exact=True).first.click()
    page.get_by_text("Linha do tempo",exact=True).click()
    page.locator(".timeline pre").filter(has_text="reconnected").wait_for(state="attached",timeout=6000)
    assert after[:3] == [0,1,1] and page.locator(".timeline-entry summary").count()==1
    page.locator("#modal").wait_for(state="hidden",timeout=6000)
    assert not page.locator(".timeline").count()


@pytest.mark.parametrize("width",[360,1200])
def test_timeline_groups(dashboard,width):
    page,run=dashboard
    page.set_viewport_size({"width":width,"height":760})
    events=[]
    for i,status in enumerate(["ok","ok","error","ok","ok","ok"]):
        events.extend([dict(event="start",id=str(i),command="same",task="T1",phase="qa",
                            attempt=1 if i<5 else 2,kind="validation",sequence=i*2+1),
                       dict(event="end",id=str(i),status=status,stdout=f"output{i}",sequence=i*2+2)])
    page.route("**/v1/commands",lambda r:r.fulfill(json=dict(events=events,cursor=12,entries=[])))
    page.get_by_text("Comandos e resultados",exact=True).first.click()
    page.get_by_text("Linha do tempo",exact=True).click()
    page.locator(".timeline-group").first.wait_for(timeout=2000)
    assert page.locator(".timeline-group").count()==2
    page.get_by_text("Expandir tudo",exact=True).click()
    assert page.locator(".timeline details[open] pre").filter(has_text="output").all_text_contents()==[f"output{i}" for i in range(6)]
    page.locator(".timeline select").nth(1).select_option("failed")
    assert page.locator(".timeline-entry").count()==1 and page.locator(".timeline-error").count()==1


def test_timeline_metrics(dashboard):
    page,_=dashboard
    values = page.evaluate("""() => {
      const rows=[
        {kind:"state",command:"waiting_for_answer",at:"2027-01-01T00:00:00Z",task:"A"},
        {kind:"state",command:"running_agent",at:"2027-01-01T00:00:05Z",task:"A",budget:10,spent:3},
        {kind:"agent",started:"2027-01-01T00:00:05Z",ended:"2027-01-01T00:00:09Z",id:"a"},
        {kind:"agent",started:"2027-01-01T00:00:07Z",ended:"2027-01-01T00:00:10Z",id:"b"},
        {kind:"decision",tokens:0,cost:0,rule:"inconclusive_repeated"}
      ];return timelineMetrics([...rows,rows[2]])
    }""")
    assert values["calls"]==2 and values["agent"]==5 and values["wait"]==5
    assert values["tokens"]==values["cost"]==0 and values["stalled"]==1
    assert values["total"]==10 and values["remaining"]==7
    assert page.evaluate("timelineMetrics([]).tokens") is None


def test_timeline_replay_hides_future(dashboard):
    page,_=dashboard
    events=[dict(id="A",sequence=1,event="start",kind="validation",task="T1",command="validate",attempt=1),
            dict(id="A",sequence=2,event="output",stream="stdout",text="first fragment"),
            dict(id="A",sequence=3,event="end",status="error",exit=1,stdout="final output")]
    page.route("**/v1/commands",lambda r:r.fulfill(json=dict(events=events,cursor=3,entries=[])))
    page.get_by_text("Comandos e resultados",exact=True).first.click()
    page.get_by_text("Linha do tempo",exact=True).click()
    page.get_by_text("Evento anterior",exact=True).click(timeout=2500)
    assert "first fragment" in page.locator(".timeline").text_content()
    assert "final output" not in page.locator(".timeline").text_content()
    page.get_by_text("Próxima falha",exact=True).click()
    assert "final output" in page.locator(".timeline").text_content()
    page.get_by_text("Evento anterior",exact=True).click()
    page.get_by_text("Reproduzir",exact=True).click()
    page.locator(".timeline pre").filter(has_text="final output").wait_for(state="attached",timeout=4000)


def test_compare_history(dashboard):
    page,run=dashboard
    page.evaluate("""() => {clearTimeout(tick);data.runs.push({...data.runs[0],id:"other123"})}""")
    def serve(route):
        body=route.request.post_data_json
        key=body["run"]
        route.fulfill(json=dict(entries=[],events=[
            dict(id="A",event="state",sequence=1,kind="state",command="completed",task="T1",base=key),
            dict(id="B",event="start",sequence=2,kind="decision",command="check",model=key+"-model",
                 criteria=[["C01","PASSED"]],task="T1",phase="implementation",attempt=1),
            dict(id="B",event="end",sequence=3,status="passed")],cursor=3))
    page.route("**/v1/commands",serve)
    page.get_by_text("Comandos e resultados",exact=True).first.click()
    page.get_by_text("Linha do tempo",exact=True).click()
    page.get_by_text("Comparar execuções",exact=True).click()
    page.locator(".run-diff").filter(has_text="other123-model").wait_for()
    assert "Bases diferentes" in page.inner_text(".run-diff")
    assert "12345678-model" in page.inner_text(".run-diff")
    page.evaluate("data.runs.pop();render()")
    assert not page.locator(".run-diff").count()


def test_skill_editor_mobile(dashboard):
    page,run=dashboard
    seen=[]
    def serve(route):
        body=route.request.post_data_json
        seen.append(body)
        route.fulfill(json=dict(revision="abc",questions=[
            dict(id="skill_mode",title="Modo",help="Escolha o modo",current="inherit",
                 options={"inherit":"Herdar","explicit":"Explícito"}),
            dict(id="skill_budget",title="Limite",help="Limite estimado",current="512",options={"512":"512"}),
            dict(id="planning.agents.alpha",title="Planejamento",help="Guia",current="no",
                 options={"no":"Desligado","yes":"Ligado"})]))
    page.route("**/v1/skills",serve)
    page.get_by_text("Skills",exact=True).first.click()
    page.locator("#content select").last.select_option("yes")
    page.get_by_text("Revisar",exact=True).last.click()
    page.get_by_text("Voltar à seleção",exact=True).click()
    assert page.locator("#content select").last.input_value()=="yes"
    page.get_by_text("Revisar",exact=True).last.click()
    page.locator("#accept").click()
    page.locator("#modal").wait_for(state="hidden")
    assert sum(bool(item.get("confirm")) for item in seen)==1
