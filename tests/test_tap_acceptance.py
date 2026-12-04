import subprocess
import sys
from pathlib import Path

import pytest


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
