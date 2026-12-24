"""MEL-21.4 — capacidades por tecnologia e leitor TAP compartilhado."""
import sys

import pytest

from adapters.task_acceptance import ACCEPTANCE_ADAPTERS
from adapters.validation_defaults import _quote
from adapters.verifier import Verifier


def test_capabilities_are_bound_to_their_runners(tmp_path):
    adapters = {a.name: a for a in ACCEPTANCE_ADAPTERS}
    assert adapters["python-script"].assertion("tests/acceptance/T01.py", "assert actual", "T01")
    assert not adapters["python-script"].assertion("tests/T01.test.js", "assert actual", "T01")
    assert adapters["pytest"].execution_error("pytest", "= 1 error in 1s =")
    assert adapters["node-tap"].missing_target("node --test missing", "Could not find 'missing'")
    assert adapters["typescript"].contract is not None
    assert adapters["node-tap"].contract is None


@pytest.mark.parametrize("report,code,expected", [
    ("ok 1 - T01: example", 0, 0),
    ("not ok 1 - T01: example\n  ---\n  code: MISMATCH\n  ...", 1, 1),
    ("not ok 1 - T01: example\n  ---\n  code: SETUP\n  ...", 1, 2),
    ("ok 1 - T010: unrelated", 0, 2),
])
def test_tap_reader_reused_by_non_node_runner(tmp_path, report, code, expected):
    from adapters.tap_runner import tap_command

    (tmp_path / "runner.py").write_text(f"print({report!r})\nraise SystemExit({code})")
    cmd = tap_command("T01", "MISMATCH", f"{_quote(sys.executable)} runner.py")
    check = Verifier(tmp_path).run_command(cmd)
    assert check.exit_code == expected, check.output
    assert check.passed == (expected == 0)
