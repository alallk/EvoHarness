import os
from pathlib import Path
import shutil
import subprocess


def test_desktop_execution_preparation():
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    assert npm, "O runner npm do Desktop precisa estar disponível"
    for command in (
        [npm, "run", "build"],
        ["node", "node_modules/@wdio/cli/bin/wdio.js", "run",
         str(tests / "fixtures" / "preparation_t011.wdio.mjs")],
    ):
        result = subprocess.run(
            command,
            cwd=desktop,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
    assert "T011 e a preparação da execução" in result.stdout + result.stderr
