import os
from pathlib import Path
import subprocess


def test_desktop_execution_control():
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    for command in (
        ["npm.cmd" if os.name == "nt" else "npm", "run", "build"],
        [
            "node", "node_modules/@wdio/cli/bin/wdio.js", "run",
            str(tests / "fixtures" / "preparation_t011.wdio.mjs"),
            "--spec", str(tests / "fixtures" / "execution_t017.spec.mjs"),
        ],
    ):
        result = subprocess.run(
            command, cwd=desktop, capture_output=True, encoding="utf-8",
            errors="replace", timeout=180,
        )
        output = result.stdout + result.stderr
        assert result.returncode == 0, output
    for number in range(12, 18):
        assert f"B{number}" in output, output
