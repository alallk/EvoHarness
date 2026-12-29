import json
from pathlib import Path
import subprocess

import pytest
import yaml

from harness import main


def test_reconciliation_is_bounded(tmp_path):
    from core.loop import _omitted_product_paths
    for path in ("source", "tests/case", "lib.test.js"):
        f = tmp_path / path
        f.parent.mkdir(exist_ok=True)
        f.touch()
    def check(files, name="source", authorized=True):
        return _omitted_product_paths(tmp_path, dict(status_proposto="alteracao_aplicada",
            arquivos_alterados=files), {"product", name}, {name} if authorized else set())
    assert check(["product"]) == ["source"]
    for files in ([], ["product", "product"], ["extra"]):
        assert not check(files)
    assert not check(["product"], authorized=False)
    for name in ("tests/case", "lib.test.js", "missing"):
        assert not check(["product"], name)


@pytest.mark.parametrize("role", ["planner", "qa", "developer-local"])
def test_opencode_catalog_is_private_and_restricted(role):
    from adapters.opencode import phase_catalog
    template = f'opencode run --standalone --agent evo-{role} < "{{prompt_file}}"'
    env = {}
    with phase_catalog(template, env):
        from urllib.parse import urlparse
        from urllib.request import url2pathname
        plugin = json.loads(env["OPENCODE_CONFIG_CONTENT"])["plugins"][0]
        root = Path(url2pathname(urlparse(plugin).path))
        code = """
            const plugin = (await import(process.argv[1])).default;
            const ids = new Set(["read","grep","glob","write","edit","patch","shell","opencode_worktree_remove","unknown"]);
            await plugin.setup({tool:{transform:f=>f({
                list:()=>Array.from(ids,id=>({id})),remove:id=>ids.delete(id)
            })}});
            console.log(JSON.stringify(Array.from(ids).sort()));
        """
        result = subprocess.check_output(["node","--input-type=module","-e",code,(root/"index.js").as_uri()])
        expected = ["glob", "grep", "read"]
        if role != "planner":
            expected += ["edit", "patch", "write"]
        assert json.loads(result) == sorted(expected)
    assert not root.exists()


def test_preserve_custom_opencode_config():
    from adapters.opencode import phase_catalog
    for cmd, env in [('opencode run --agent custom', {}),
                     ('opencode run --standalone --agent evo-qa', {"OPENCODE_CONFIG_CONTENT":"existing"})]:
        original = env.copy()
        with phase_catalog(cmd, env):
            assert env == original


def test_language_wizard_round_trip(tmp_path, capsys):
    base = tmp_path / ".harness/config.yaml"
    base.parent.mkdir()
    base.write_text("config_schema_version: 1\nagent_cmd: 'demo --token hidden {prompt_file}'\n"
                    "locale: pt-BR\nagent_language:\n  working: en # keep this\n")
    cmd = ["configure", "--repo", str(tmp_path), "--languages", "--json"]
    def call(*args):
        assert main([*cmd, *args]) == 0
        output = capsys.readouterr().out
        assert "hidden" not in output
        return json.loads(output)
    form = call()
    assert [q["id"] for q in form["questions"]] == ["locale", "working", "documentation", "code"]
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({"working":"pt-BR", "documentation":"en", "code":"project"}))
    preview = call("--answers", str(answers))
    assert preview["plan"]["files"] and "working: en" in base.read_text()
    call("--answers", str(answers), "--apply", "--revision", form["revision"])
    assert "# keep this" in base.read_text()
    cfg = yaml.safe_load(base.read_text())
    assert cfg["agent_language"] == {"working":"pt-BR", "documentation":"en", "code":"project"}
    assert "hidden" in cfg["agent_cmd"]
    assert call("--answers", str(answers))["plan"]["files"] == []


def test_language_policy_preserves_symbols(tmp_path):
    from core.context import ContextBuilder
    from core.models import RunConfig, Task
    from core.decomposition import planning_prompt
    from core.locale import agent_languages
    task = Task("T1", "Implement Sector", "Implement Sector with tematica")
    cfg = RunConfig(agent_language=agent_languages({"working":"pt-BR","documentation":"en","code":"project"}))
    builder = ContextBuilder(tmp_path)
    for qa in (True, False):
        prompt = builder.build(task, cfg, test_first=qa)
        assert "Working language: Brazilian Portuguese" in prompt
        assert "Documentation and comments: English" in prompt
        assert "project conventions" in prompt and "Never translate" in prompt
    prompt = planning_prompt(task, languages=cfg.agent_language)
    assert "Working language: Brazilian Portuguese" in prompt and "Never translate" in prompt
    assert "Documentation and comments" not in prompt
    for invalid in (None, [], {"code":"invent"}, {"thinking":"en"}, {"working":"project"}):
        with pytest.raises(ValueError):
            agent_languages(invalid)


@pytest.mark.parametrize("mapping", [
    "  working: en\n  documentation: pt-BR\n  code: project\n",
    " {working: en, documentation: pt-BR, code: project}\n",
])
def test_language_update_keeps_other_values(mapping):
    from core.profiles import updated_yaml
    document = "agent_cmd: keep # custom\nagent_language:" + ("\n" if mapping.startswith("  ") else "") + mapping
    updated = updated_yaml(document.encode(), {"agent_language": {
        "working": "pt-BR", "documentation": "project", "code": "en"}})
    assert yaml.safe_load(updated)["agent_language"]["working"] == "pt-BR"
    assert b"keep # custom" in updated


def test_language_preview_without_provider(tmp_path):
    from core.profiles import preview
    answers = {"locale": "en", "working": "pt-BR", "documentation": "project", "code": "en"}
    plan = preview(tmp_path, answers)
    assert plan["files"][0]["fields"]["agent_language"]["after"]["working"] == "pt-BR"
    assert not (tmp_path / ".harness/config.yaml").exists()
