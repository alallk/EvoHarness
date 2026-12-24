"""MEL-21.1: caracterizar o teste de aceite antes da implementação."""
import json
import os
from pathlib import Path
import shutil
from subprocess import CompletedProcess

import pytest

from adapters import task_acceptance
from core.loop import OrchestratorLoop, RunConfig, Task

LOCAL_TSC = Path(__file__).resolve().parents[1] / "apps/desktop/node_modules/typescript/bin/tsc"
TSC = Path(os.environ.get("EVO_MEL21_TSC", LOCAL_TSC))
CASES = ("success", "functional", "execution", "unavailable", "missing")
RUNNERS = {
    "python": ("tests/acceptance/T001.py", "python_acceptance.py"),
    "node": ("tests/T001.test.js", "tap_acceptance.py"),
    "typescript": ("tests/acceptance/T001.ts", "--noEmit"),
}


def prepare(repo, tech, case):
    path, marker = RUNNERS[tech]
    test = repo / path
    test.parent.mkdir(parents=True)
    if tech == "python":
        source = "from result import value\nassert value == 1\n"
        if case != "missing":
            (repo / "result.py").write_text({
                "execution": "raise RuntimeError('setup')",
                "functional": "value = 0",
            }.get(case, "value = 1"))
    elif tech == "node":
        (repo / "package.json").write_text('{"type":"module"}')
        source = (
            "import { test } from 'node:test';\nimport assert from 'node:assert/strict';\n"
            "test('T001: public value', async () => {\n"
            "  const { value } = await import('../result.js');\n  assert.equal(value, 1);\n});\n"
        )
        if case != "missing":
            (repo / "result.js").write_text({
                "execution": "throw new Error('setup');",
                "functional": "export const value = 0;",
            }.get(case, "export const value = 1;"))
    else:
        if case != "unavailable" and not TSC.is_file():
            pytest.skip("Compilador TypeScript local indisponível")
        compiler = repo / "node_modules/typescript/bin/tsc"
        compiler.parent.mkdir(parents=True)
        compiler.write_text(f"require({json.dumps(str(TSC))});")
        source = "import type { Result } from '../../result.ts';\nexport type Check = Result['id'];"
        if case != "missing":
            (repo / "result.ts").write_text({
                "execution": "export interface Result {",
                "functional": "export interface Result {}",
            }.get(case, "export interface Result { id: number }"))
    test.write_text(source)
    return path, marker


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("tech", RUNNERS)
def test_mel21(tmp_path, monkeypatch, tech, case):
    if tech != "python" and case != "unavailable" and not shutil.which("node"):
        pytest.skip("Node.js indisponível")
    path, marker = prepare(tmp_path, tech, case)
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True))
    cmd = loop._discover_acceptance("T001", paths={path}, trace_assertions=True)
    assert marker in cmd and path in cmd
    if case == "unavailable":
        def unavailable(command, *_):
            assert command == cmd
            return CompletedProcess(command, 127, "command not found")
        monkeypatch.setattr("adapters.verifier.run_shell", unavailable)

    delivery = dict(row=1, name="Result", target="result.ts", kind="type", availability="new")
    advance, output, durations, repair, outcome = loop._confirm_red(
        Task("T001", "Result", "Result", acceptance_cmd=cmd),
        changed_paths={path}, deliveries=[delivery] if tech == "typescript" else [],
        has_test_assertion=task_acceptance.new_test_has_assertion(tmp_path, {path}, "T001"),
    )
    expected = ("INCONCLUSIVE", False, "execution_error")
    if case == "success":
        expected = ("PASSED", False, "already_passed")
    elif case == "functional" and tech != "typescript":
        expected = ("BEHAVIOR_FAILURE", True, "")
    elif case == "missing" and tech == "typescript":
        expected = ("CONTRACT_MISSING", True, "")
    assert "red_check" in durations
    assert (outcome, advance, repair) == expected, (cmd, output)
