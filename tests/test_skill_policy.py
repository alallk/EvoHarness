import json
from types import SimpleNamespace

import pytest
import yaml

from core import command_log as log
from core.loop import OrchestratorLoop
from core.models import RunConfig
from harness import main


def install(repo,name="counter",content="Use only the public method."):
    path=repo/".agents"/"skills"/name/"SKILL.md"
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(content,encoding="utf8")
    return path


def test_catalog_preview_commit_and_stale_revision(tmp_path,capsys):
    path=install(tmp_path)
    config=tmp_path/".harness/config.yaml"
    config.parent.mkdir()
    config.write_text("agent_cmd: custom {prompt_file} # retain\n")
    args=["configure","--repo",str(tmp_path),"--skills","--json"]
    assert main(args)==0
    raw=capsys.readouterr().out
    assert "Use only the public" not in raw
    response=json.loads(raw)
    keys={q["id"] for q in response["questions"]}
    assert "skill_mode" in keys and "test_first.agents.counter" in keys
    answers=tmp_path/"answers.json"
    answers.write_text(json.dumps({"skill_mode":"explicit","test_first.agents.counter":"yes"}))
    args+=["--answers",str(answers),"--revision",response["revision"]]
    assert main(args)==0 and "skill_policy" not in config.read_text()
    assert main(args+["--apply"])==0
    assert "# retain" in config.read_text()
    policy=yaml.safe_load(config.read_text())["skill_policy"]
    assert "agents.counter" in policy["grants"]["test_first"]
    assert main(["configure","--repo",str(tmp_path),"--skills","--json"])==0
    latest=json.loads(capsys.readouterr().out.splitlines()[-1])
    path.write_text("changed")
    assert main(args[:-1]+[latest["revision"],"--apply"])!=0


def test_stage_selection_budget_and_audit(tmp_path,monkeypatch):
    from core.skill_policy import policy_from_answers
    monkeypatch.setattr(log,"HOME",tmp_path/"logs")
    marker="PRIVATE_SKILL_CONTENT"
    path=install(tmp_path,content=marker)
    policy=policy_from_answers(tmp_path,{"skill_mode":"explicit","skill_budget":"512",
                                      "test_first.agents.counter":"yes"})
    loop=OrchestratorLoop(tmp_path,RunConfig(skill_policy=policy))
    seen=[]
    def run(prompt):
        seen.append(prompt)
        with log.agent(prompt, tmp_path/"prompt"):
            log.invoke("tool",tmp_path,5,lambda:SimpleNamespace(returncode=0,stdout="",stderr=""))
    runner=SimpleNamespace(run=run,command_template="custom")
    with log.session(tmp_path) as session:
        def call(phase,prompt="Exercise counter"):
            log.stage("T1",phase,len(seen)+1)
            loop._call_agent(runner,prompt,[],phase)
            return seen[-1]
        assert marker in call("test_first")
        for phase in ("planning","implementation","diagnostic","acceptance_investigation"):
            assert marker not in call(phase)
        policy["mode"]="automatic"
        assert marker not in call("test_first","different task")
        assert marker in call("test_first")
        for mode in ("inherit","disabled"):
            policy["mode"]=mode
            assert marker not in call("test_first")
        policy["mode"]="explicit"
        loop.config.max_context_chars=24
        assert marker not in call("test_first")
        loop.config.max_context_chars=32000
        path.write_text("tampered")
        assert "tampered" not in call("test_first")
        path.unlink()
        call("test_first")
    assert marker not in log.path(tmp_path,session).read_text()
    audits=[e for e in log.timeline(tmp_path,session)["events"] if e["event"]=="skills"]
    assert audits[0]["selected"]==["agents.counter"] and audits[0]["confirmed"] is None
    assert audits[-1]["excluded"]["agents.counter"]=="missing"
    assert audits[-2]["excluded"]["agents.counter"]=="changed"
    assert audits[-3]["excluded"]["agents.counter"]=="budget"


def test_reject_invalid_skill_config_and_paths(tmp_path):
    from core.skill_policy import validate_policy, catalog
    for policy in ([],{"mode":"arbitrary"},{"mode":"explicit","grants":{"planning":{"../x":"bad"}}}):
        with pytest.raises(ValueError):
            validate_policy(policy)
    install(tmp_path,content="x"*90000)
    assert not catalog(tmp_path)


def test_switch_skill_policy_preserves_command_and_local_files(tmp_path):
    from core.profiles import apply_plan,read_config
    from adapters.opencode import skill_access
    install(tmp_path)
    args=dict(skill_mode="explicit",skill_budget="512")
    apply_plan(tmp_path,args)
    cfg=tmp_path/".harness/config.yaml"
    with cfg.open("a") as stream:
        stream.write("custom_field: unchanged # keep\n")
    apply_plan(tmp_path,dict(args,skill_mode="disabled"))
    assert read_config(tmp_path)["skill_policy"]["mode"]=="disabled"
    assert "custom_field: unchanged # keep" in cfg.read_text()
    assert skill_access("opencode run --standalone --agent evo-qa", "host")=="tool_filtered"
    assert skill_access("other", "host")=="unknown"


def test_unconfigured_call_does_not_scan_or_modify(tmp_path,monkeypatch):
    from core import skill_policy
    monkeypatch.setattr(skill_policy,"catalog",lambda _:pytest.fail("unexpected catalog scan"))
    loop=OrchestratorLoop(tmp_path,RunConfig())
    assert loop._call_agent(SimpleNamespace(run=lambda s:s),"original",[],"planning")=="original"
