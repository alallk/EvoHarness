import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from harness import main


pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="Node.js indisponível")


@pytest.mark.parametrize("scenario", ["missing_target", "missing_dependency", "wrong_value"])
def test_contract_creation_retries_import_errors_and_advances_on_wrong_value(tmp_path, scenario):
    """CT05-11-02. Caracteriza o fluxo atual antes de distinguir contratos novos."""
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Evo Test")
    (tmp_path / "package.json").write_text('{"type":"module"}')
    (tmp_path / ".gitignore").write_text(".harness/\n")
    tasks = "- [ ] T01 Criar `result.js` com o valor público result igual a 1\n"
    (tmp_path / "tasks.md").write_text(tasks, encoding="utf8")
    if scenario != "missing_target":
        (tmp_path / "result.js").write_text("export const result = 0;\n")
    dependency = "  await import('../unrelated.js');\n" if scenario == "missing_dependency" else ""
    source = (
        "import { test } from 'node:test';\n"
        "import assert from 'node:assert/strict';\n"
        "test('T01: entrega o resultado esperado', async () => {\n"
        "  const output = await import('../result.js');\n"
        + dependency +
        "  assert.equal(output.result, 1);\n"
        "});\n"
    )
    (tmp_path / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "if 'Test-first phase' in Path(sys.argv[1]).read_text(encoding='utf8'):\n"
        "    path = Path('tests/T01.test.js')\n"
        "    path.parent.mkdir(exist_ok=True)\n"
        f"    path.write_text({source!r})\n"
        "else:\n"
        "    path = Path('result.js')\n"
        "    path.write_text('export const result = 1;\\n')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', "
        "arquivos_alterados=[path.as_posix()], hipotese_ou_duvida=None)))\n"
    )
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")

    code = main([
        "run", "--repo", str(tmp_path), "--isolated", "--no-decompose", "--non-interactive",
        "--speckit", "tasks.md", "--max-retries", "2",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ])

    journal, = (tmp_path / ".harness/state").glob("*.json")
    attempts = json.loads(journal.read_text(encoding="utf8"))["attempts"]
    phases = [item["phase"] for item in attempts]
    assert git("status", "--porcelain") == ""
    if scenario == "wrong_value":
        assert code == 0
        assert phases == ["test_first", "implementation"]
        assert attempts[0]["red_check_outcome"] == "BEHAVIOR_FAILURE"
        assert attempts[1].get("red_check_outcome") is None
        assert all(item["passed"] for item in attempts)
        assert (tmp_path / "result.js").read_text().strip() == "export const result = 1;"
        return

    assert code == 1
    assert phases == ["test_first", "test_first"]
    missing = "result.js" if scenario == "missing_target" else "unrelated.js"
    for item in attempts:
        assert not item["passed"] and item["stage_failed"] == "acceptance"
        assert item["red_check_outcome"] == "INCONCLUSIVE"
        assert "ERR_MODULE_NOT_FOUND" in item["error_output"]
        assert missing in item["error_output"]
    assert git("rev-parse", "HEAD") == base
    assert (tmp_path / "tasks.md").read_text(encoding="utf8") == tasks

def test_runtime_assertion_can_reject_a_declared_type(tmp_path):
    from adapters.task_acceptance import detect_task_acceptance
    from adapters.verifier import Verifier

    if subprocess.call(["node", "-e", "process.exit(process.features.typescript ? 0 : 1)"]):
        pytest.skip("Node.js sem suporte nativo a TypeScript")
    (tmp_path / "package.json").write_text('{"type":"module"}')
    (tmp_path / "result.ts").write_text(
        "export interface Result { value: number }\nexport const sample: Result = { value: 1 };\n"
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/T01.test.js").write_text(
        "import { test } from 'node:test';\n"
        "import assert from 'node:assert/strict';\n"
        "import * as output from '../result.ts';\n"
        "test('T01: expõe o resultado', () => {\n"
        "  assert.equal(output.sample.value, 1);\n"
        "  assert.ok(output.Result, 'missing runtime export Result');\n"
        "});\n"
    )

    check = Verifier(tmp_path).run_command(detect_task_acceptance(tmp_path, "T01"))

    assert "missing runtime export Result" in check.output
    assert "ERR_ASSERTION" in check.output
    assert check.functional_failure and not check.test_execution_error
