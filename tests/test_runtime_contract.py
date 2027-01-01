"""CT01: separar evidência de fonte da execução de uma operação pública."""
import shutil
import sys

import pytest

from core.context import ContextBuilder
from core.loop import OrchestratorLoop
from core.models import RunConfig, Task


def test_prompt_requires_observable_restore_and_no_inferred_exports(tmp_path):
    task = Task("T01", "Counter", "Implement next(), save() and restore(state)")
    prompt = ContextBuilder(tmp_path).build(task, RunConfig(), test_first=True)
    assert "save, advance, restore" in prompt
    assert "individual exports" in prompt
    assert "save, advance, restore" not in ContextBuilder(tmp_path).build(task, RunConfig())


@pytest.mark.parametrize("runner", ["node", "python"])
def test_source_failure_cannot_replace_runtime_check(tmp_path, runner):
    if runner == "node" and not shutil.which("node"):
        pytest.skip("Node indisponível")
    js = runner == "node"
    path = "tests/T01.test.js" if js else "tests/test_t01.py"
    (tmp_path / "tests").mkdir()
    product = "counter.js" if js else "counter.py"
    (tmp_path / product).write_text("const x = 0;" if js else "x = 0")
    source = """
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
// import("./counter.js")
test("T01: result", () => {
  const text = fs.readFileSync("counter.js", "utf8");
  assert.ok(/export function next/.test(text));
});
""" if js else """
from pathlib import Path
import re
assert re.search("def next", Path("counter.py").read_text())
"""
    (tmp_path / path).write_text(source)
    command = "node --test " + path if js else f'"{sys.executable}" {path}'
    task = Task("T01", "Counter", "Implement next() and restore(state)", acceptance_cmd=command)
    loop = OrchestratorLoop(tmp_path, RunConfig())
    delivery = dict(name="next", kind="value", target=product, row=1, availability="new")
    ok, reason, durations, repair, outcome = loop._confirm_red(
        task, changed_paths={path}, deliveries=[delivery])
    assert not ok and repair == "source_only" and outcome == "INVALID_TEST"
    assert "red_check" in durations and "next" in reason
    for kind in ("type", "unknown"):
        assert loop._confirm_red(task, changed_paths={path}, deliveries=[dict(delivery, kind=kind)])[0]


def test_state_roundtrip_catches_stale_state_and_accepts_equivalent_api(tmp_path):
    path = "tests/test_t01.py"
    (tmp_path / "tests").mkdir()
    (tmp_path / path).write_text("""
from counter import make
obj = make()
saved = obj.save()
first = obj.next()
obj.restore(saved)
assert obj.next() == first
""")
    product = tmp_path / "counter.py"
    product.write_text("""
class Counter:
    n = 0
    def save(self): return self.n
    def next(self):
        self.n += 1
        return self.n
    def restore(self, n): self.stale = n
def make(): return Counter()
""")
    task = Task("T01", "Counter", "Implement next() and restore(state)",
                acceptance_cmd=f'"{sys.executable}" -B -m tests.test_t01')
    (tmp_path / "tests/__init__.py").touch()
    loop = OrchestratorLoop(tmp_path, RunConfig())
    accepted, output, *_ = loop._confirm_red(task, changed_paths={path},
        deliveries=[dict(name="next", kind="both", target="counter.py", row=1, availability="new")])
    assert accepted and "AssertionError" in output
    product.write_text(product.read_text().replace("self.stale", "self.n"))
    assert loop._run_validation_stages(task).passed


@pytest.mark.parametrize("filename,content", [
    ("tests/T01.test.js", """import { test } from 'node:test';
import {readFileSync} from 'node:fs';
import {next} from '../counter.js';
assert.ok(readFileSync('counter.js','utf8').includes('next'));
assert.equal(next(), 3);"""),
    ("tests/T01.test.js", """const m = await import('../counter.js');
assert.match(readFileSync('counter.js'), /next/);
assert.equal(m.next(), 3);"""),
    ("tests/test_t01.py", """from counter import make
assert 'next' in open('counter.py').read()
assert make().next() == 3"""),
    ("tests/test_t01.py", """from pathlib import Path
def test_data(client):
    assert client.next() == len(Path('fixture.py').read_text())"""),
])
def test_mixed_and_fixture_checks_stay_with_runner(tmp_path, filename, content):
    from adapters.acceptance_terminal_failure import source_only_test
    (tmp_path / "tests").mkdir()
    (tmp_path / filename).write_text(content)
    assert source_only_test(tmp_path, {filename}, "T01") is None


def test_reused_candidate_keeps_runtime_requirement(tmp_path, monkeypatch):
    from core.candidates import Candidate, _check_tests
    from adapters.verifier import CheckResult
    path = "tests/test_t01.py"
    (tmp_path / "tests").mkdir()
    (tmp_path / path).write_text("assert 'next' in open('counter.py').read()\n")
    worker = OrchestratorLoop(tmp_path, RunConfig())
    monkeypatch.setattr(worker.verifier, "changed_paths", lambda a, b: {path} if a == "base" else {"counter.py"})
    monkeypatch.setattr(worker, "_discover_acceptance", lambda *a, **kw: "check")
    monkeypatch.setattr(worker.verifier, "run_command_in_tree", lambda *a, **kw: CheckResult(False, 1, "failure", 0))
    monkeypatch.setattr("core.candidates.new_test_has_assertion", lambda *_: True)
    task = Task("T01", "Counter", "Implement next()")
    plan = {"deliveries": [dict(name="next", kind="value", target="counter.py", row=1, availability="new")]}
    candidate = Candidate("id", "product", task, plan, {"T01":"red"}, {})
    assert not _check_tests(worker, candidate, "base")
    assert not candidate.commands
