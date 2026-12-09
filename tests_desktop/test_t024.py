import os
from pathlib import Path
import subprocess


def test_b25_desktop_execution_translations():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            "npm.cmd" if os.name == "nt" else "npm", "test", "--",
            "--config", str(root / "tests_desktop/fixtures/i18n_t024.config.mjs"),
            "--root", str(root),
        ],
        cwd=root / "apps/desktop",
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )
    assert result.returncode == 0, f"B25\n{result.stdout}\n{result.stderr}"
