"""Reprodução independente de retomada após revisão recusada. Requer Node e Git."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from harness import main


AGENT = r'''
from pathlib import Path
import json, sys
role = sys.argv[1]
prompt = Path(sys.argv[2]).read_text(encoding="utf8")
path = Path("tests/T01-C01.test.js")
product = Path("product.js")
if role == "planner":
    assert "Investigate" in prompt
    print(json.dumps(dict(origin="test", test_evidence="total * 0", product_evidence="total=1",
                          reason="Multiplication discards the real result")))
    sys.exit()
if role == "qa":
    old = not path.exists()
    review = "Review the preserved acceptance" in prompt
    label = "result" if review else "total"
    expr = "total * 0" if old else "total"
    path.parent.mkdir(exist_ok=True)
    path.write_text("import assert from 'node:assert/strict';\nimport {test} from 'node:test';\n"
                    "import {total} from '../product.js';\n"
                    f"test('T01-C01: {label}',()=>{{\n  assert.equal({expr},1);\n}});\n")
else:
    assert role == "dev"
    path = product
    product.write_text("export const total=1;\n//" + "a" * len(product.read_text()) + "\n")
print(json.dumps(dict(status_proposto="alteracao_aplicada",
                      arquivos_alterados=[path.as_posix()], hipotese_ou_duvida=None)))
'''


def setup_project(tmp_path, agent, guided=True):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "package.json").write_text('{"type":"module"}')
    (tmp_path / "tasks.md").write_text(
        "#### T01: Resultado\n- [ ] Publicar resultado\n- Aceite [C01]: Total igual a 1\n")
    (tmp_path / "product.js").write_text("export const total=0;\n")
    if not guided:
        (tmp_path / "tasks.md").write_text("- [ ] T01 Publicar resultado\n")
    (tmp_path / ".agent.py").write_text(agent)
    cfg = tmp_path / ".harness/config.yaml"
    cfg.parent.mkdir()
    roles = (("agent_cmd", "dev"), ("planning_agent_cmd", "planner"), ("test_agent_cmd", "qa"))
    cfg.write_text(json.dumps({
        "config_schema_version": 1,
        **{key: f'"{sys.executable}" .agent.py {role} "{{prompt_file}}"' for key, role in roles},
    }))
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    args = ["run", "--repo", str(tmp_path), "--non-interactive"]
    return git, base, args


@pytest.mark.parametrize("guided", [False, True])
def test_reused_acceptance_investigates_third_failure(tmp_path, guided):
    agent = AGENT.replace('label = "result" if review else "total"', 'label = "total"')
    if not guided:
        agent = agent.replace("T01-C01", "T01")
    git, base, args = setup_project(tmp_path, agent, guided)
    args += ["--isolated", "--no-decompose", "--speckit", "tasks.md"]
    assert main([*args, "--max-retries", "2"]) == 1
    journal, = (tmp_path / ".harness/state").glob("*.json")
    assert git("rev-parse", "HEAD") == base
    rc = main([*args, "--max-retries", "4"])
    new, = set(journal.parent.glob("*.json")) - {journal}
    state = json.loads(new.read_text(encoding="utf8"))
    assert state.get("reused_from") == journal.stem
    attempts = state["attempts"]
    assert [a["failure_occurrence"] for a in attempts if a["phase"] == "implementation"] == [1, 2, 3]
    assert [a["phase"] for a in attempts[-3:]] == ["acceptance_investigation", "test_first", "revalidation"]
    assert attempts[-3]["investigation"]["origin"] == "test"
    assert attempts[-2]["red_check_outcome"] == "BEHAVIOR_FAILURE"
    assert attempts[-1]["passed"] and not attempts[-1]["agent_called"]
    assert rc == 0 and state["transition"] == "completed"
    assert "[x]" in (tmp_path / "tasks.md").read_text()
    assert "total=1" in (tmp_path / "product.js").read_text()
    if not guided:
        report = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf8"))
        assert report["results"][0]["diagnosis"] == "RECOVERED_AFTER_RETRY"


@pytest.mark.parametrize("repeat_rename", [False, True])
def test_retry_review_on_original_base(tmp_path, repeat_rename):
    agent = AGENT.replace('if review else', 'if not old else') if repeat_rename else AGENT
    git, base, args = setup_project(tmp_path, agent)
    assert main([*args, "--isolated", "--no-decompose", "--speckit", "tasks.md", "--max-retries", "4"]) == 1
    journal, = (tmp_path / ".harness/state").glob("*.json")
    state = json.loads(journal.read_text(encoding="utf8"))
    assert state["transition"] == "partial" and state["attempts"][-1]["stage_failed"] == "agent_scope"
    assert git("rev-parse", "HEAD") == base and "[ ]" in (tmp_path / "tasks.md").read_text()

    # Mesma asserção corrigida nos dois produtos. O repositório principal permanece intacto.
    probe = tmp_path / ".harness/probe"
    (probe / "tests").mkdir(parents=True)
    test = "tests/T01-C01.test.js"
    corrected = (Path(state["worktree"]) / test).read_text().replace("total * 0", "total")
    assert "T01-C01: total" in corrected
    (probe / test).write_text(corrected)
    for tree, expected in ((base, 1), (state["checkpoint"], 0)):
        (probe / "product.js").write_text(git("show", f"{tree}:product.js"))
        check = subprocess.run(["node", "--test", "--test-reporter=tap", test], cwd=probe,
                               text=True, capture_output=True)
        assert check.returncode == expected and f"# fail {expected}" in check.stdout
        if expected:
            assert "ERR_ASSERTION" in check.stdout

    rc = main([*args, "--resume", journal.stem])
    after = json.loads(journal.read_text(encoding="utf8"))
    resumed = after["attempts"][len(state["attempts"]):]
    assert [a["phase"] for a in resumed] == ["test_first", "revalidation"]
    assert resumed[0]["red_check_outcome"] == "BEHAVIOR_FAILURE"
    assert all(a["acceptance_review"] for a in resumed)
    assert not resumed[1]["agent_called"]
    if repeat_rename:
        assert rc == 1 and after["transition"] == "partial"
        assert resumed[1]["stage_failed"] == "agent_scope"
        assert after["checkpoint"] == state["checkpoint"]
        assert git("rev-parse", "HEAD") == base and "[ ]" in (tmp_path / "tasks.md").read_text()
        return
    assert rc == 0 and resumed[1]["passed"]
    assert after["transition"] == "completed"
    assert "[x]" in (tmp_path / "tasks.md").read_text()
    assert (tmp_path / test).read_text() == corrected
    subprocess.run(["node", "--test", test], cwd=tmp_path, check=True)
