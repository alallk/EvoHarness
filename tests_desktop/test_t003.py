import os
from pathlib import Path
import shutil
import subprocess
import sys


def test_desktop_execution_invoker(tmp_path):
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    staged = tmp_path / "desktop"
    crate = staged / "src-tauri"
    shutil.copytree(
        desktop / "src-tauri",
        crate,
        ignore=shutil.ignore_patterns("target", "gen"),
    )
    shutil.copy2(desktop / "rust-toolchain.toml", staged)
    if (desktop / "dist").is_dir():
        shutil.copytree(desktop / "dist", staged / "dist")
    shutil.copy2(tests / "fixtures" / "execution_invoker.rs", crate / "tests")

    result = subprocess.run(
        [
            "cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
            "--test", "execution_invoker",
        ],
        cwd=staged,
        env={**os.environ, "T003_PYTHON": sys.executable},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "4 passed" in result.stdout, result.stdout
