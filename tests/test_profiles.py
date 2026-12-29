import json
import pytest
import yaml

from core import profiles as p


def test_profile_inventory(tmp_path):
    assert p.inventory(tmp_path)["phases"]["test"]["command"] is None
    cfg = tmp_path / p.CONFIG
    cfg.parent.mkdir()
    cfg.write_text("agent_cmd: tool --model local/m --token secretvalue\ntest_agent_cmd: tool --agent qa\n")
    info = p.inventory(tmp_path)
    assert "secretvalue" not in json.dumps(info)
    assert info["phases"]["planning"]["source"] == "agent_cmd"
    assert info["phases"]["implementation"]["model"] == "local/m"
    assert info["phases"]["test"]["profile"] == "qa"
    assert info["phases"]["test"]["model"] is None


def test_question_contract(tmp_path):
    questions = p.questions(p.inventory(tmp_path), {"profiles": True})
    assert p.VERSION == 1 and len({q["id"] for q in questions}) == len(questions)
    seen = set()
    for q in questions:
        assert q["help"] and q["title"] and q["validation"]
        assert all(k in seen for k in q["when"])
        assert not q["options"] or q["default"] in q["options"]
        seen.add(q["id"])
    assert {"planning","test","implementation","verify_suite"} <= seen


def test_local_capabilities(monkeypatch):
    import subprocess
    from adapters import opencode
    monkeypatch.setattr("shutil.which", lambda _: None)
    assert opencode.capabilities()["profiles"] is False
    for output, expected in [("opencode v2.4.5",True), ("1.0.0",False), ("?",None)]:
        def probe(args, **kwargs):
            assert args == ["stub","--version"]
            return subprocess.CompletedProcess(args,0,output)
        monkeypatch.setattr(subprocess,"run",probe)
        assert opencode.capabilities("stub")["permissions"] is expected


def test_guided_navigation(tmp_path):
    schema = p.questions(p.inventory(tmp_path), {"profiles":False})
    answers = iter(["bad","custom","/back","custom","tool {prompt_file}","keep"])
    out = []
    result = p.interview(schema,lambda _:next(answers),out.append)
    assert result == {"tool":"custom","custom":"tool {prompt_file}","suite":"keep"}
    assert any("inválida" in s for s in out)
    assert p.interview(schema,lambda _:"/cancel") is None
    assert not list(tmp_path.iterdir())


def test_preview_read_only(tmp_path):
    plan = p.preview(tmp_path, {"tool":"custom","custom":"tool --token hidden {prompt_file}", "suite":"keep"})
    assert plan["files"][0]["action"] == "create"
    assert "hidden" not in json.dumps(plan)
    assert plan["warning"] and not list(tmp_path.iterdir())
    assert plan["phases"]["planning"]["source"] == "agent_cmd"


def test_unattended_parity(tmp_path, capsys, monkeypatch):
    from harness import main
    import io
    cmd = ["configure","--repo",str(tmp_path),"--non-interactive"]
    assert main(cmd) != 0
    monkeypatch.setattr("sys.stdin",io.StringIO('{"tool":"custom","custom":"local {prompt_file}"}'))
    assert main(cmd+["--answers","-"]) == 0
    assert "local {prompt_file}" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError):
        p.resolve(p.questions(p.inventory(tmp_path),{"profiles":False}),{"tool":"keep","test":"enable"})


def permissions(role, folder=None):
    from adapters.profile_files import render
    from fnmatch import fnmatchcase
    header = yaml.safe_load(render(role,folder).split("---")[1])
    def allowed(tool,path):
        return next(rule["effect"] == "allow" for rule in reversed(header["permissions"])
                    if rule["action"] in ("*", tool) and fnmatchcase(path,rule["resource"]))
    return allowed


def test_planning_profile():
    from adapters.profile_files import command,render
    allowed = permissions("planning")
    assert allowed("read","src/item") and not allowed("read",".env")
    assert not allowed("edit","src/item") and not allowed("bash","git")
    assert "structured plan" in render("planning")
    assert "--standalone" in command("evo-planner")
    with pytest.raises(ValueError):
        command("evo-planner","bad/x & command")


def test_qa_profile():
    allowed = permissions("test","tests")
    assert allowed("edit","tests/unit/file.py")
    for path in ("src/a", "specs/tasks.md", ".specify/config", "tests/.env"):
        assert not allowed("edit",path)
    assert not allowed("bash","npm test")


def test_product_profile():
    from adapters.profile_files import render
    allowed = permissions("implementation","src")
    assert allowed("edit","src/pkg/file")
    for path in ("tests/item","src/tests/item","src/file.test.js",".harness/config.yaml","specs/tasks.md","src/.specify/a"):
        assert not allowed("edit",path)
    for folder in ("tests","specs",".harness","src/../docs","*"):
        with pytest.raises(ValueError):
            render("implementation", folder)

def test_developer_custom_folder():
    assert permissions("implementation","app/core")("edit","app/core/code")
    assert not permissions("implementation","app/core")("edit","app/other/code")


def defaults(repo, **kwargs):
    return p.resolve(p.questions(p.inventory(repo),{"profiles":True}),{"tool":"opencode",**kwargs})


def test_install_idempotent(tmp_path):
    cfg = tmp_path / p.CONFIG
    cfg.parent.mkdir()
    cfg.write_text("# project\nagent_cmd: custom # saved\nother: 42\n")
    answers = defaults(tmp_path,test="enable")
    plan = p.preview(tmp_path,answers)
    assert not (tmp_path/".opencode").exists()
    applied = p.apply_plan(tmp_path,answers)
    assert (tmp_path / applied.pop("backup") / p.CONFIG).exists()
    assert plan == applied
    assert "custom # saved" in cfg.read_text()
    assert yaml.safe_load(cfg.read_text())["other"] == 42
    assert (tmp_path / ".opencode/agents/evo-qa.md").exists()
    assert not p.apply_plan(tmp_path,answers)["files"]


def test_collision_backup_and_rollback(tmp_path, monkeypatch):
    from core import harness_files
    path = tmp_path / p.profile_path("evo-qa")
    path.parent.mkdir(parents=True)
    path.write_text("original")
    saved = p.snapshot(tmp_path)
    answers = defaults(tmp_path,test_collision="keep")
    assert "test" not in p.preview(tmp_path,answers)["permissions"]
    other = defaults(tmp_path,test_collision="rename")
    assert any("evo-qa-local" in f["path"] for f in p.preview(tmp_path,other)["files"])
    replace = defaults(tmp_path,test_collision="replace")
    path.write_text("changed")
    with pytest.raises(ValueError):
        p.apply_plan(tmp_path,replace,saved)
    orig = harness_files.write_snapshot
    def fail_config(dest, data):
        if dest == tmp_path / p.CONFIG:
            raise OSError("disk")
        return orig(dest,data)
    monkeypatch.setattr(harness_files,"write_snapshot",fail_config)
    with pytest.raises(OSError):
        p.apply_plan(tmp_path,replace)
    assert path.read_text()=="changed" and not (path.parent/"evo-planner.md").exists()
    monkeypatch.setattr(harness_files,"write_snapshot",orig)
    plan = p.apply_plan(tmp_path,replace)
    assert (tmp_path / plan["backup"] / p.profile_path("evo-qa")).read_text()=="changed"

def test_unattended_install(tmp_path,monkeypatch):
    from harness import main
    import io
    monkeypatch.setattr("sys.stdin",io.StringIO('{"tool":"custom","custom":"local {prompt_file}"}'))
    assert main(["configure","--repo",str(tmp_path),"--answers","-","--apply"])==0
    assert p.read_config(tmp_path)["agent_cmd"]=="local {prompt_file}"

@pytest.mark.parametrize("retry",[False,True])
def test_phase_commands(tmp_path,retry):
    import subprocess, sys
    from harness import main
    def git(*args):
        subprocess.check_call(["git", *args], cwd=tmp_path)
    git("init", "-q")
    git("config","user.email","test@example.org")
    git("config","user.name","Test")
    (tmp_path/"tasks.md").write_text("- [ ] T001 Publicar resultado\n")
    (tmp_path/".gitignore").write_text(".harness/\n")
    (tmp_path/"agent.py").write_text(f"retry={retry!r}\n"+r"""
import sys,json
from pathlib import Path
phase=sys.argv[1]
prompt=Path(sys.argv[2]).read_text(encoding="utf8")
assert phase==('planning' if 'Task decomposition' in prompt else 'test' if 'Test-first phase' in prompt else 'implementation')
if phase=='planning':
    print('{"atomic":true}')
    sys.exit()
if phase=='test':
    path=Path('tests/acceptance/T001.py')
    path.parent.mkdir(parents=True)
    path.write_text("from pathlib import Path\nassert Path('result').exists(), 'missing result'\n")
else:
    assert 'missing result' in prompt
    path=Path('result')
    if retry and not Path('partial').exists():
        path=Path('partial')
        path.write_text('preserved')
    else:
        if retry:
            assert Path('partial').read_text()=='preserved'
            assert 'Continue from the preserved implementation' in prompt
        path.write_text('ok')
print(json.dumps(dict(status_proposto='alteracao_aplicada',arquivos_alterados=['partial','result'] if retry and path.name=='result' else [path.as_posix()],hipotese_ou_duvida=None)))
""")
    cfg=tmp_path/p.CONFIG
    cfg.parent.mkdir()
    cfg.write_text(yaml.safe_dump({key:f'"{sys.executable}" agent.py {role} "{{prompt_file}}" --agent {role}' for role,key in p.PHASES.items()}))
    git("add",".")
    git("commit","-qm","base")
    assert main(["run","--repo",str(tmp_path),"--isolated","--non-interactive","--speckit","tasks.md","--max-retries","2"])==0
    attempts=json.loads((tmp_path/".harness/run_log.json").read_text(encoding="utf8"))["results"][0]["attempts"]
    assert [a["agent_profile"] for a in attempts]==["planning","test","implementation"] + ["implementation"]*retry
    assert (tmp_path/"result").read_text()=="ok"


def test_local_check(tmp_path,monkeypatch):
    monkeypatch.setattr("adapters.opencode.capabilities",lambda:{"profiles":True})
    cfg=tmp_path/p.CONFIG
    cfg.parent.mkdir()
    cfg.write_text("agent_cmd: custom\n")
    p.apply_plan(tmp_path, defaults(tmp_path,test="enable"))
    row=p.diagnose(tmp_path)["phases"]["test"]
    assert not row["issues"]
    assert any(rule["effect"]=="deny" and rule["guidance"] for rule in row["rules"])
    (tmp_path/row["path"]).unlink()
    assert row["path"] in p.diagnose(tmp_path)["phases"]["test"]["issues"][0]


def test_profile_comparison(tmp_path):
    from adapters.profile_files import metadata
    from types import SimpleNamespace
    a=metadata(SimpleNamespace(command_template="agent --agent qa --model local/m"),
               '{"usage":{"tokens":100,"cost":0.1}}')
    assert a["agent_profile"]=="qa" and a["configured_model"]=="local/m"
    attempt=dict(phase="test_first",duration_sec=2,**a)
    runs=tmp_path/".harness/runs"
    runs.mkdir(parents=True)
    (runs/"r.json").write_text(json.dumps(dict(results=[
        dict(status="FAILED",attempts=[attempt]),
        dict(status="PASSED",attempts=[attempt,attempt]),
        dict(status="PASSED",attempts=[dict(attempt,configured_model="other",cost=None)])])))
    first,other=p.metrics(tmp_path)
    assert first["per_approval"]["tokens"]==300
    assert first["per_approval"]["duration_sec"]==6
    assert other["per_approval"]["cost"] is None


def test_desktop_contract(tmp_path,monkeypatch,capsys):
    import io
    from harness import main
    monkeypatch.setattr("adapters.opencode.capabilities",lambda:{"profiles":True})
    args=["configure","--repo",str(tmp_path),"--json"]
    def call(*extra, code=0):
        monkeypatch.setattr("sys.stdin",io.StringIO('{"tool":"opencode"}'))
        assert main(args+list(extra))==code
        return json.loads(capsys.readouterr().out)
    assert call("--locale","en")["questions"][0]["title"].startswith("Which")
    form=call()
    assert form["contract_version"]==1 and form["questions"][0]["id"]=="tool"
    args.extend(["--answers","-"])
    plan=call()
    assert plan["plan"]["files"] and not (tmp_path/p.CONFIG).exists()
    assert call("--apply","--revision","old",code=1)["error"]
    assert call("--apply",code=1)["error"]
    assert not (tmp_path/p.CONFIG).exists()
    assert call("--apply","--revision",plan["revision"])["plan"]==plan["plan"]
    assert p.read_config(tmp_path)["planning_agent_cmd"].startswith("opencode ")


def test_existing_opencode_recommends_missing_profiles(tmp_path):
    (tmp_path/"app").mkdir()
    cfg=tmp_path/p.CONFIG
    cfg.parent.mkdir()
    cfg.write_text("agent_cmd: opencode run --standalone\ntest_agent_cmd: opencode run --agent evo-qa\n")
    info=p.inventory(tmp_path)
    assert info["active_profiles"]==1
    schema=p.questions(info,{"profiles":True})
    assert schema[0]["default"]=="opencode"
    assert "1/3" in schema[0]["help"]
    assert p.resolve(schema,{})["product_dir"]=="app"
    assert p.resolve(schema,{})["test"]=="keep"
    assert not p.preview(tmp_path,p.resolve(schema,{"tool":"keep"}))["files"]

def test_permission_path_and_rule(tmp_path):
    from adapters.profile_files import denials,render
    path=tmp_path/p.profile_path("evo-qa")
    path.parent.mkdir(parents=True)
    path.write_text(render("test","tests"))
    events=denials(tmp_path,"evo-qa","✗ Write src/main.py failed\nError: Permission denied: edit\nError: Permission denied: edit")
    assert len(events)==2 and events[0]["path"]=="src/main.py"
    assert events[0]["rule"]["effect"]=="deny" and events[0]["guidance"]
    assert events[1]["path"] is None

def test_session_rejection_scoped_and_check(tmp_path,monkeypatch):
    import sqlite3
    from adapters.profile_files import metadata,render
    from types import SimpleNamespace
    monkeypatch.setattr("adapters.opencode.capabilities",lambda:{"profiles":True})
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    db=tmp_path/"opencode/opencode.db"
    db.parent.mkdir()
    with sqlite3.connect(db) as conn:
        conn.execute("create table session_part(session_id,type,data,time_created,ordinal)")
        for session,path in (("a","src/item"),("b","other")):
            payload=dict(name="write",state=dict(input=dict(path=str(tmp_path/path)),error=dict(type="permission.rejected")))
            conn.execute("insert into session_part values(?, 'tool', ?, 1, 1)",(session,json.dumps(payload)))
    conn.close()
    profile=tmp_path/p.profile_path("evo-qa")
    profile.parent.mkdir(parents=True)
    profile.write_text(render("test","tests"))
    runner=SimpleNamespace(repo_path=tmp_path,command_template="opencode run --agent evo-qa")
    info=metadata(runner,"Permission denied: edit","a")
    assert info["permission_denials"]==1
    cfg=tmp_path/p.CONFIG
    cfg.parent.mkdir()
    cfg.write_text("agent_cmd: opencode run --agent evo-qa\n")
    run=dict(results=[dict(task_id="T01",attempts=[dict(info,phase="test_first",attempt=1)])])
    (cfg.parent/"run_log.json").write_text(json.dumps(run))
    event,=p.diagnose(tmp_path)["last_refusals"]
    assert event["path"]=="src/item" and event["rule"]["effect"]=="deny" and "tests/*" in event["guidance"]
    assert event["profile"]=="evo-qa" and event["task"]=="T01"


def test_inherited_developer_is_not_three_roles(tmp_path):
    (tmp_path/"tests/unit").mkdir(parents=True)
    info=p.inventory(tmp_path,{"agent_cmd":"opencode run --agent evo-developer"})
    assert info["active_profiles"]==1
    assert info["folders"]["test_dir"]==["tests","tests/unit"]
    choices=p.resolve(p.questions(info,{"profiles":True}),{})
    assert choices["implementation"]=="keep"
    assert choices["test"]==choices["planning"]=="enable"
