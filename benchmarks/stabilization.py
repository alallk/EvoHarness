"""Matriz fixa de estabilização. Execute com pytest explicitamente, fora da coleta normal."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from adapters.tap_acceptance import preserves_cases
from harness import main


def run(repo, *argv):
    return subprocess.run(argv, cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


@pytest.mark.parametrize("language,case,diagnostic", [
    (language, case, False)
    for language in ("python", "typescript")
    for case in ("create", "repair", "refactor")
] + [("python", "create", True), ("python", "refactor", True)])
def test_delivery(tmp_path, language, case, diagnostic):
    """O produto deve calcular o dobro também para entradas fora do exemplo do aceite."""
    def git(*args):
        return run(tmp_path, "git", *args)

    git("init", "-q")
    git("config", "user.name", "EvoHarness")
    git("config", "user.email", "test@example.org")
    (tmp_path / ".gitignore").write_text(".harness/\n__pycache__/\n")
    if language == "python":
        name = "product.py"
        solution = "def double(n):\n    return n * 2\n"
        check = "from product import double\nassert double(3) == 6\n"
        cmd = f'"{sys.executable}" check.py'
        runner = [sys.executable, "check.py"]
    else:
        name = "product.ts"
        solution = "export function double(n: number): number { return n * 2 }\n"
        check = ('import {existsSync} from "node:fs";\nimport assert from "node:assert/strict";\n'
                 'assert.ok(existsSync("product.ts"));\nconst api = await import("./product.ts");\n'
                 'assert.equal(typeof api.double, "function");\nassert.equal(api.double(3), 6);\n')
        cmd = "node check.mjs"
        runner = ["node", "check.mjs"]
    product = tmp_path / name
    if case == "repair":
        product.write_text(solution.replace("* 2", "+ 2"))
    elif case == "refactor":
        product.write_text(solution.replace("double", "twice"))
        check = check.replace("import double", "import double, twice")
        check += "assert twice(3) == 6\n" if language == "python" else "assert.equal(api.twice(3), 6);\n"
        solution += "twice = double\n" if language == "python" else "export { double as twice };\n"
    if language == "python" and not diagnostic:
        check = ('from pathlib import Path\nassert Path("product.py").is_file()\n'
                 'import product\nassert hasattr(product, "double")\n' + check)
    (tmp_path / runner[1]).write_text(check)
    (tmp_path / "agent.py").write_text(
        f"from pathlib import Path\nPath({name!r}).write_text({solution!r})\n"
        f"print({json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[name], hipotese_ou_duvida=None))!r})\n"
    )
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    assert subprocess.run(runner, cwd=tmp_path, capture_output=True).returncode != 0
    rc = main(["run", "--repo", str(tmp_path), "--isolated", "--non-interactive", "--no-decompose",
               "--task", "Expose double(n), preserving existing exports", "--verify", cmd,
               "--max-retries", "1", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"'])
    log = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf8"))
    if diagnostic:
        result = log["results"][0]
        assert rc == 1 and result["status"] == "BLOCKED"
        assert [(a["phase"], a["stage_failed"]) for a in result["attempts"]] == [("diagnostic", "agent_scope")]
        assert git("rev-parse", "HEAD") == base and not git("status", "--porcelain")
        return
    assert rc == 0 and log["results"][0]["status"] == "PASSED"
    assert log["summary"]["agent_calls"] == 1
    assert git("diff", "--name-only", "HEAD~", "HEAD") == name
    assert not git("status", "--porcelain")
    run(tmp_path, *runner)
    if language == "python":
        run(tmp_path, sys.executable, "-c", "from product import double; assert double(-5) == -10")
    else:
        tsc = Path(__file__).resolve().parents[1] / "apps/desktop/node_modules/typescript/bin/tsc"
        run(tmp_path, "node", str(tsc), "--noEmit", "--strict", name)
        run(tmp_path, "node", "--input-type=module", "-e",
            'import {double} from "./product.ts"; if (double(-5) !== -10) process.exit(1)')


def test_tap_renamed_case(tmp_path):
    def tap(label, value):
        (tmp_path / "case.mjs").write_text(
            f'import test from "node:test"; test("{label}", () => {{ if ({value} !== 1) throw Error() }});')
        return subprocess.run(["node", "--test", "--test-reporter=tap", "case.mjs"], cwd=tmp_path,
                              capture_output=True, text=True).stdout

    original = tap("field format", 0)
    same = tap("field format", 1)
    renamed = tap("field_format", 1)
    assert "not ok 1" in original and "# pass 1" in same and "# pass 1" in renamed
    assert preserves_cases(original, same)
    assert not preserves_cases(original, renamed)
