import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from adapters.tap_acceptance import classify_tap, preserves_cases


@pytest.mark.parametrize(("body", "expected"), [
    ("test('criterion', () => assert.equal(2, 2));", 0),
    ("test('criterion', () => assert.equal(2, 3));", 1),
    ("test('criterion', () => { throw new Error('setup'); });", 2),
    ("test.skip('criterion', () => {});", 2),
    ("test('criterion', () => assert.fail('mismatch')); test('fixture', () => { throw new Error('setup'); });", 2),
])
def test_node_tap_evaluates_leaf_tests_inside_selected_suite(tmp_path, body, expected):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js indisponível")
    script = tmp_path / "acceptance.mjs"
    script.write_text(
        "import { describe, test } from 'node:test';\n"
        "import assert from 'node:assert/strict';\n"
        f"describe('T001: target', () => describe('criteria', () => {{ {body} }}));\n"
        "test('unrelated', () => {});\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [node, "--test", "--test-reporter=tap", str(script)], capture_output=True, encoding="utf-8",
    )
    assert classify_tap(result.stdout, result.returncode, "T001:", "ERR_ASSERTION") == expected


def test_node_tap_does_not_count_tests_in_an_unrelated_suite(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js indisponível")
    script = tmp_path / "acceptance.mjs"
    script.write_text(
        "import { describe, test } from 'node:test';\n"
        "describe('T001: target', () => test.skip('ignored', () => {}));\n"
        "describe('T002: unrelated', () => test('passes', () => {}));\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [node, "--test", "--test-reporter=tap", str(script)], capture_output=True, encoding="utf-8", check=True,
    )
    assert classify_tap(result.stdout, result.returncode, "T001:", "ERR_ASSERTION") == 2


@pytest.mark.parametrize(
    ("report", "runner_exit", "expected"),
    [
        ("ok 1 - T001: ready\n1..1\n", 0, 0),
        ("not ok 1 - T001: mismatch\n  ---\n  code: CHECK_FAILED\n  ...\n1..1\n", 1, 1),
        ("not ok 1 - T001: crash\n  ---\n  code: SETUP_ERROR\n  ...\n1..1\n", 1, 2),
        ("ok 1 - T001: skipped # skip unavailable\n1..1\n", 0, 2),
        ("ok 1 - T002: unrelated\n1..1\n", 0, 2),
        ("not ok 1 - T001: mismatch\n  ---\n  code: CHECK_FAILED\n  ...\nBail out!\n", 1, 2),
    ],
)
def test_tap_acceptance_uses_the_runner_and_assertion_code_supplied_by_the_caller(
    tmp_path, report, runner_exit, expected,
):
    reader = Path(__file__).resolve().parents[1] / "adapters/tap_acceptance.py"
    script = tmp_path / "runner.py"
    script.write_text(f"print({report!r}, end='')\nraise SystemExit({runner_exit})\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable, str(reader), "--prefix", "T001:", "--assertion-code", "CHECK_FAILED",
            "--", sys.executable, str(script),
        ],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == expected
    assert result.stdout.endswith(report)


@pytest.mark.parametrize("replacement", ["", "ok 2 - same # SKIP", "ok 2 - same # TODO"])
def test_review_keeps_duplicate_active_cases(replacement):
    original = "TAP version 13\nok 1 - same\nnot ok 2 - same\n"
    assert not preserves_cases(original, "TAP version 13\nok 1 - same\n" + replacement)
    assert preserves_cases(original, original.replace("not ok", "ok"))
