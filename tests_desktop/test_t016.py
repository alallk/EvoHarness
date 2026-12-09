import os
from pathlib import Path
import subprocess


def test_execution_queries_use_the_native_ipc_contract():
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    for command in (
        ["npm.cmd" if os.name == "nt" else "npm", "run", "build"],
        [
            "cargo", "build", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
            "--features", "e2e", "--target-dir", "src-tauri/target/e2e",
        ],
        [
            "node", "node_modules/@wdio/cli/bin/wdio.js", "run", "tests/e2e/wdio.conf.ts",
            "--spec", str(tests / "fixtures" / "execution_t016.spec.mjs"),
        ],
    ):
        result = subprocess.run(
            command, cwd=desktop, capture_output=True, encoding="utf-8",
            errors="replace", timeout=600,
        )
        output = result.stdout + result.stderr
        assert result.returncode == 0, output
    assert "T016 consulta execuções pelo IPC nativo" in output, output
