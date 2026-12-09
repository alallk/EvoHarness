import os
from pathlib import Path
import shutil
import subprocess


def test_safe_execution_stop_b14_b15_b16(tmp_path):
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    staged = tmp_path / "desktop"
    crate = staged / "src-tauri"
    shutil.copytree(desktop / "src-tauri", crate, ignore=shutil.ignore_patterns("target", "gen"))
    shutil.copy2(desktop / "rust-toolchain.toml", staged)
    if (desktop / "dist").is_dir():
        shutil.copytree(desktop / "dist", staged / "dist")

    shutil.copy2(tests / "fixtures" / "execution_stop_t013.rs", crate / "src")
    with (crate / "src" / "lib.rs").open("a", encoding="utf-8") as lib:
        lib.write("\n#[cfg(test)]\nmod execution_stop_t013;\n")

    executable = staged / ("evoharness.exe" if os.name == "nt" else "evoharness")
    build = subprocess.run(
        ["rustc", "--edition=2024", str(tests / "fixtures" / "execution_stop_cli.rs"),
         "-o", str(executable)],
        cwd=staged, capture_output=True, encoding="utf-8", errors="replace", timeout=120,
    )
    assert build.returncode == 0, build.stdout + build.stderr

    result = subprocess.run(
        [
            "cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
            "--lib", "execution_stop_t013::",
        ],
        cwd=staged,
        env={**os.environ, "T013_CLI": str(executable)},
        capture_output=True, encoding="utf-8", errors="replace", timeout=600,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "5 passed" in result.stdout, result.stdout
