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
