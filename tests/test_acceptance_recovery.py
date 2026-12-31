"""Regressões de descoberta e recuperação da etapa de criação do aceite."""
import json
import shutil
import subprocess
import sys

import pytest

from adapters.task_acceptance import detect_task_acceptance, new_test_has_assertion
from adapters.verifier import Verifier
from harness import main


@pytest.mark.skipif(not shutil.which("node"), reason="Node indisponível")
@pytest.mark.parametrize("title", ["T004-01", "T004-2", "T004", "T004-C01-02"])
def test_numbered_case_executes_only_its_own_task(tmp_path, title):
    task = "T004-C01" if "C01" in title else "T004"
    path = tmp_path / "tests/cases.test.js"
    path.parent.mkdir()
    path.write_text(
        "const test = require('node:test');\nconst assert = require('node:assert/strict');\n"
        "test('T0040: unrelated', () => {throw Error()});\n"
        "test('T004-C02: sibling', () => {throw Error()});\n"
        f"test('{title}: case', () => {{\n  assert.equal(1 + 1, 3);\n}});\n",
        encoding="utf8",
    )
    paths = {"tests/cases.test.js"}
    command = detect_task_acceptance(tmp_path, task, paths=paths)
    assert command
    assert new_test_has_assertion(tmp_path, paths, task)
    check = Verifier(tmp_path).run_command(command)
    assert check.functional_failure and not check.test_execution_error
    assert "ERR_ASSERTION" in check.output


def test_same_test_different_errors_repair_before_implementation(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()
    git("init", "-q")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "Test")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "tasks.md").write_text("- [ ] T001 Entregar resultado\n")
    calls = tmp_path.parent / (tmp_path.name + "-history")
    (tmp_path / "agent.py").write_text(f"""
from pathlib import Path
import json, sys
calls = Path({str(calls)!r})
i = len(list(calls.iterdir())) if calls.exists() else 0
calls.mkdir(exist_ok=True)
prompt = Path(sys.argv[1]).read_text(encoding='utf8')
(calls / str(i)).write_text(prompt,encoding='utf8')
bad = Path('tests/wrong.py')
good = Path('tests/acceptance/T001.py')
if i == 0:
    print('Error: Permission denied: edit')
    raise SystemExit()
if i == 1:
    bad.parent.mkdir(exist_ok=True)
    bad.write_text("from pathlib import Path\\nassert Path('result').exists()\\n")
    path = bad
elif i == 2:
    print(json.dumps(dict(status_proposto='alteracao_aplicada',arquivos_alterados=[],hipotese_ou_duvida=None)))
    raise SystemExit()
elif i == 3:
    good.parent.mkdir(parents=True,exist_ok=True)
    bad.rename(good)
    path = good
else:
    path = Path('result')
    path.touch()
print(json.dumps(dict(status_proposto='alteracao_aplicada',arquivos_alterados=[path.as_posix()],hipotese_ou_duvida=None)))
""",encoding="utf8")
    git("add", ".")
    git("commit", "-qm", "base")
    code = main(["run","--repo",str(tmp_path),"--isolated","--non-interactive","--no-decompose",
                 "--speckit","tasks.md","--max-retries","5","--agent-cmd",f'"{sys.executable}" agent.py "{{prompt_file}}"'])
    state = json.loads(next((tmp_path / ".harness/state").glob("*.json")).read_text(encoding="utf8"))
    assert code == 0
    assert state["attempts"][0]["permission_denials"] == 1
    assert "Permission denied" in (calls / "1").read_text(encoding="utf8")
    assert "tests/wrong.py" in state["attempts"][1]["error_output"]
    assert "tests/acceptance/T001.py" in state["attempts"][1]["error_output"]
    assert "tests/wrong.py" in (calls / "3").read_text(encoding="utf8")
    assert [a["phase"] for a in state["attempts"]] == ["test_first"] * 4 + ["implementation"]
    assert git("status","--porcelain") == ""

def test_authoring_does_not_request_shell_or_product_edits(tmp_path):
    from core.context import ContextBuilder
    from core.models import RunConfig, Task

    prompt = ContextBuilder(tmp_path).build(
        Task("T001", "Update settings", "Update settings"), RunConfig(isolated=True), test_first=True,
    )

    assert "New-Item" not in prompt
    assert "shell's syntax" not in prompt
    assert "Make the changes in the repository" not in prompt
    assert "tests/acceptance/T001.py" in prompt
    assert prompt.count("Update settings") == 1


@pytest.mark.parametrize("scenario", ["no_delivery", "blocked_repair", "exhausted"])
def test_repeated_acceptance_uses_configured_budget(tmp_path, scenario):
    def git(*args):
        subprocess.check_call(["git", *args], cwd=tmp_path)
    git("init", "-q")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "Test")
    (tmp_path/".gitignore").write_text(".harness/\n")
    (tmp_path/"tasks.md").write_text("- [ ] T001 Publicar resultado\n")
    (tmp_path/"agent.py").write_text(f"scenario={scenario!r}\n"+r"""
from pathlib import Path
import json,sys
prompt=Path(sys.argv[1]).read_text(encoding="utf8")
counter=Path.cwd().parents[1]/"counter"
n=int(counter.read_text())+1 if counter.exists() else 1
counter.write_text(str(n))
test=Path("tests/acceptance/T001.py")
if 'Test-first phase' in prompt:
    files=[]
    if scenario=='blocked_repair' and n==1:
        test.parent.mkdir(parents=True)
        test.write_text("raise RuntimeError('broken preparation')\nassert False\n")
        files=[test.as_posix()]
    elif scenario=='blocked_repair' and n==2:
        assert test.exists()
        print(json.dumps(dict(status_proposto="bloqueio_encontrado",arquivos_alterados=[],hipotese_ou_duvida="Need a different approach")))
        sys.exit()
    elif n==3 and scenario!='exhausted':
        if scenario=='blocked_repair':
            assert test.exists() and "Need a different approach" in prompt
        test.parent.mkdir(parents=True,exist_ok=True)
        test.write_text("from pathlib import Path\nassert Path('result').exists(), 'result missing'\n")
        files=[test.as_posix()]
else:
    Path("result").touch()
    files=['result']
print(json.dumps(dict(status_proposto='alteracao_aplicada',arquivos_alterados=files,hipotese_ou_duvida=None)))
""")
    git("add",".")
    git("commit","-qm","base")
    code=main(["run","--repo",str(tmp_path),"--isolated","--non-interactive","--no-decompose",
               "--speckit","tasks.md","--max-retries","3","--agent-cmd",f'"{sys.executable}" agent.py "{{prompt_file}}"'])
    attempts=json.loads((tmp_path/".harness/run_log.json").read_text(encoding="utf8"))["results"][0]["attempts"]
    tests=[a for a in attempts if a["phase"]=="test_first"]
    assert len(tests)==3
    assert [a["phase_attempt"] for a in tests]==[1,2,3]
    assert all(a["phase_limit"]==3 for a in tests)
    if scenario=="exhausted":
        assert [a["failure_occurrence"] for a in tests]==[1,2,3]
    assert all(a["error_output"] for a in tests[:2])
    if scenario=="blocked_repair":
        assert tests[1]["stage_failed"]=="agent_blocked"
    else:
        assert tests[1]["stage_failed"]=="acceptance_not_delivered"
    assert code==int(scenario=="exhausted")
    assert (tmp_path/"result").exists()==(scenario!="exhausted")

def test_empty_exception_callback_rejected(tmp_path):
    from adapters.acceptance_terminal_failure import terminal_acceptance_failures
    folder=tmp_path/"tests"
    folder.mkdir()
    path=folder/"T01.test.js"
    path.write_text("""test('T01: validates errors', () => {
  assert.throws(() => { /* empty */ }, /invalid/);
  assert.throws(() => { execute(); }, /invalid/);
  // assert.throws(() => {});
  assert.throws(() => { throw Error('invalid') });
});""")
    assert terminal_acceptance_failures(tmp_path,{"tests/T01.test.js"},"T01")==["tests/T01.test.js:2"]


@pytest.mark.skipif(not shutil.which("node"), reason="Node indisponível")
@pytest.mark.parametrize("case",["repair","no_investigator","bad_qa","real","real_failure","aux","cycle","decision","second_review","still_broken","undecided","reader","uncertain","scope","removed","product"])
def test_recurring_failure_protects_product_and_requires_evidence(tmp_path,case,monkeypatch):
    def git(*args):
        subprocess.check_call(["git",*args],cwd=tmp_path)
    git("init","-q")
    git("config","user.name","Test")
    git("config","user.email","test@example.org")
    (tmp_path/".gitignore").write_text(".harness/\n")
    (tmp_path/"package.json").write_text('{"type":"module"}')
    (tmp_path/"tasks.md").write_text("#### T01: Resultado\n- [ ] Publicar resultado\n- Aceite [C01]: Total igual a 1\n")
    (tmp_path/"product.js").write_text("export const total=0;\n")
    (tmp_path/".agent.py").write_text(f"case={case!r}\n"+r"""
import json,sys
from pathlib import Path
role=sys.argv[1]
prompt=Path(sys.argv[2]).read_text(encoding="utf8")
path=Path("tests/T01-C01.test.js")
product=Path("product.js")
if role=="planner":
    assert "Investigate" in prompt
    if case in {"second_review","still_broken","undecided"} and "total - total" in path.read_text():
        assert "total - total" in prompt and "total=1" in product.read_text()
        print(json.dumps(dict(origin="unknown" if case=="undecided" else "test",
                              test_evidence="total - total", product_evidence="total=1",
                              reason="Subtraction always yields zero")))
        sys.exit()
    if case=="product" or (case=="decision" and "total * 0" not in path.read_text()):
        print(json.dumps(dict(origin="product",test_evidence="equal(total,1)",
                              product_evidence="total=2",reason="Wrong value in product")))
        sys.exit()
    assert ("total=2" if case=="decision" else "total=1") in product.read_text()
    if case=="scope":
        product.write_text("corrupt")
    print(json.dumps(dict(origin="test",test_evidence="unknown" if case=="uncertain" else "total * 0",
                          product_evidence="total=2" if case=="decision" else "total=1",reason="Multiplication discards the real result")))
    sys.exit()
if role=="qa":
    header="import assert from 'node:assert/strict';\nimport {test} from 'node:test';\n"
    body="test('T01-C01: total',()=>{\n  assert.equal(total,1);\n});\n"
    if case=="removed" and not path.exists():
        body+="test('T01-C01: previous',()=>{ assert.equal(typeof total,'number'); });\n"
    if path.exists():
        assert 'Review the preserved acceptance' in prompt
        assert case!="real" and "total=0" in product.read_text()
        if case in {"second_review","still_broken","undecided"}:
            if "total - total" in path.read_text():
                assert "Subtraction always yields zero" in prompt
            if "total * 0" in path.read_text() or case=="still_broken":
                body=body.replace("equal(total,", "equal(total - total,") + " " * len(path.read_text())
        if case=="no_investigator":
            body=body.replace("equal(total,", "equal(total * 0,")
        if case=="bad_qa":
            product.write_text("export const total=99;")
        source="import {total} from '../product.js';\n"
    else:
        path.parent.mkdir()
        source="import {total} from '../product.js';\n" if case.startswith("real") or case in {"aux","cycle","decision","second_review","still_broken","undecided","reader","uncertain","scope","removed","product"} else "const total=0;\n"
        if case in {"aux","cycle","decision","second_review","still_broken","undecided","reader","uncertain","scope","removed"}:
            body=body.replace("equal(total,", "equal(total * 0,")
    if case=="aux" and not path.exists():
        Path("tests/T01-C01.envelope.json").write_text(" ")
    if case=="cycle":
        body+="test('T01-C01: other',()=>{ assert.equal(total,1); });\n"
    path.write_text(header+source+body)
else:
    assert role=="dev"
    path=product
    previous=product.read_text()
    if case=="product" and "Wrong value in product" in prompt:
        Path("../../feedback-seen").touch()
    product.write_text("export const total="+("2" if (case=="decision" and "human-731" not in prompt) or case in {"real_failure","product"} or (case=="cycle" and "total=1" in previous) else "1")+";\n//"+str(len(previous))+"\n"+("/"* (len(previous)+1)).replace("/"," "))
print(json.dumps(dict(status_proposto='alteracao_aplicada',arquivos_alterados=[path.as_posix()]+(["tests/T01-C01.envelope.json"] if case=="aux" and role=="qa" else []),hipotese_ou_duvida=None)))
""")
    cfg=tmp_path/".harness/config.yaml"
    cfg.parent.mkdir()
    cfg.write_text(f"""test_agent_cmd: '"{sys.executable}" .agent.py qa "{{prompt_file}}"'
agent_cmd: '"{sys.executable}" .agent.py dev "{{prompt_file}}"'
""")
    if case in {"aux","cycle","decision","second_review","still_broken","undecided","reader","uncertain","scope","removed","product"}:
        with cfg.open("a") as f:
            print(f"""planning_agent_cmd: '"{sys.executable}" .agent.py planner "{{prompt_file}}"'""",file=f)
    git("add",".")
    git("commit","-qm","base")
    options=[]
    answers=[]
    if case=="decision":
        from core.questions import Channel
        def reply(channel,key):
            event,=channel.pending()
            answers.append(event)
            assert channel.answer(key,event["task"],"human-731")
            return channel.read(key)
        monkeypatch.setattr(Channel,"wait",reply)
        options=["--questions",str(tmp_path/".harness/questions.sqlite")]
    result=main(["run",*options,"--repo",str(tmp_path),"--isolated","--non-interactive","--no-decompose",
                 "--speckit","tasks.md","--max-retries","6" if case=="product" else "4"])
    state=json.loads(next((tmp_path/".harness/state").glob("*.json")).read_text(encoding="utf8"))
    attempts=state["attempts"]
    if case in {"aux","cycle","decision","second_review","still_broken","undecided","reader","uncertain","scope","removed","product"}:
        assert attempts[4]["phase"]=="acceptance_investigation"
        assert attempts[4]["criteria_results"]==attempts[3]["criteria_results"]
        assert attempts[4]["agent_duration_sec"]>0
        if case in {"second_review","still_broken","undecided"}:
            assert sum(a["phase"]=="implementation" for a in attempts)==3
            assert attempts[6]["phase"]=="revalidation" and not attempts[6]["passed"]
            assert attempts[7]["phase"]=="acceptance_investigation"
            assert attempts[7]["tree"]==attempts[6]["tree"]
            assert attempts[7]["criteria_results"]==attempts[6]["criteria_results"]
            if case=="undecided":
                assert result==1 and attempts[-1]["stage_failed"]=="investigation_inconclusive"
            elif case=="still_broken":
                assert result==1 and sum(a["phase"]=="test_first" for a in attempts)==4
                assert attempts[-1]["stage_failed"]=="acceptance"
            else:
                assert result==0 and attempts[-1]["passed"]
                assert [a["phase"] for a in attempts[8:]]==["test_first","revalidation"]
                assert "total=1" in (tmp_path/"product.js").read_text()
            return
        if case=="decision":
            assert len(answers)==1 and answers[0]["task"]=="T01-C01"
            detail=answers[0]["decision"]
            assert "Total igual a 1" in detail["objective"]
            assert "Multiplication discards" in detail["previous_hypothesis"]
            assert detail["criteria"][0]["status"]=="FAILED"
            assert detail["criteria"][0]["cases"]
            assert len(detail["suggestions"])>=2
            assert attempts[6]["phase"]=="revalidation" and not attempts[6]["passed"]
            assert attempts[7]["investigation"]["origin"]=="product"
            assert attempts[8]["phase"]=="implementation" and attempts[8]["passed"]
            assert answers[0]["attempt"]==attempts[8]["attempt"]
            assert result==0
            return
        if case=="scope":
            from pathlib import Path
            assert "total=1" in (Path(state["worktree"])/"product.js").read_text()
        if case=="removed":
            assert result==1 and attempts[-1]["stage_failed"]=="agent_scope"
            assert "total=0" in (tmp_path/"product.js").read_text()
            return
        if case=="product":
            assert (tmp_path/".harness/feedback-seen").exists()
            assert result==1 and len(attempts)==6
            assert attempts[-1]["phase"]=="implementation"
            assert not any(a["acceptance_review"] for a in attempts)
            return
        if case not in {"reader","aux","cycle"}:
            assert result==1 and len(attempts)==5
            assert attempts[-1]["stage_failed"]==("investigation_scope" if case=="scope" else "investigation_format")
            assert "total=0" in (tmp_path/"product.js").read_text()
            return
        assert attempts[5]["acceptance_review"] and attempts[6]["phase"]=="revalidation"
        assert attempts[6]["acceptance_review"] and not attempts[6]["agent_called"]
        assert attempts[6]["passed"] and result==0
        return
    if case=="no_investigator":
        from pathlib import Path
        assert result==1
        assert attempts[-1]["phase"]=="revalidation" and attempts[-1]["stage_failed"]=="acceptance"
        assert sum(a["phase"]=="implementation" for a in attempts)==3
        assert "total=1" in (Path(state["worktree"])/"product.js").read_text()
        return
    assert result==int(case in {"bad_qa","real_failure"})
    if case.startswith("real"):
        assert sum(a["phase"]=="implementation" and a["agent_called"] for a in attempts)==(4 if case=="real_failure" else 1)
        assert len([a for a in attempts if a["phase"]=="test_first"])==1
        return
    impl=[a for a in attempts if a["phase"]=="implementation" and a.get("agent_called")]
    assert [a["failure_occurrence"] for a in impl]==[1,2,3]
    assert attempts[4]["phase"]=="test_first" and attempts[4]["acceptance_review"]
    if case=="bad_qa":
        from pathlib import Path
        assert "total=1" in (Path(state["worktree"])/"product.js").read_text()
        assert "total=0" in (tmp_path/"product.js").read_text()
    else:
        assert "total=1" in (tmp_path/"product.js").read_text()
        assert "../product.js" in (tmp_path/"tests/T01-C01.test.js").read_text()

def test_interrupted_audit_never_reports_clean(tmp_path):
    from core.auditor import HarnessAuditor
    (tmp_path/".harness").mkdir()
    (tmp_path/".harness/run_log.json").write_text(json.dumps({
        "summary":{"total_tasks":1,"interrupted_tasks":1},
        "results":[{"task_id":"T01","status":"INTERRUPTED","diagnosis":"Ctrl+C"}]}))
    report=HarnessAuditor(tmp_path).generate_heuristic_report().read_text(encoding="utf8")
    assert "Execução Limpa" not in report and "Clean Run" not in report
    assert "Interrompidas: **1**" in report or "Interrupted: **1**" in report


def test_investigation_uses_available_context_for_test_reader():
    from core.acceptance_investigation import failure_origin_prompt
    source = "start\n" + "x" * 7200 + "\nreader\n" + "y" * 8200 + "\nend"
    for budget in (32000, 2000):
        prompt = failure_origin_prompt("goal", "tests/a", "failure", source, "product", budget)
        assert len(prompt) <= budget
        assert all(value in prompt for value in ("goal", "tests/a", "failure", "start", "end", "product"))
        if budget == 32000:
            assert "reader" in prompt


@pytest.mark.parametrize("invalid", [{"origin":"other"}, {"reason":""}, {"product_evidence":"made up"}])
def test_unverified_diagnosis_cannot_authorize_test_review(invalid):
    from core.acceptance_investigation import parse_failure_origin
    data = dict(origin="test", reason="wrong reader", test_evidence="read()", product_evidence="value")
    with pytest.raises(ValueError):
        parse_failure_origin(json.dumps(data | invalid), "read()", "value")


def test_diagnosis_requests_quotes_before_conclusion_and_bounds_reason():
    from core.acceptance_investigation import failure_origin_prompt
    prompt = failure_origin_prompt("goal", "tests/a", "failure", "reader", "actual", 32000)
    tail = prompt.split("Product: actual")[-1]
    assert tail.index('"test_evidence"') < tail.index('"reason"') < tail.index('"origin"')
    assert "one sentence" in tail
    assert "No prose" in tail and "verbatim" in tail
    assert "Never quote Failure" in tail
