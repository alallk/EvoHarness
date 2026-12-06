import os
from pathlib import Path
import shutil
import subprocess


def test_execution_start_b08_b12(tmp_path):
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    staged = tmp_path / "desktop"
    crate = staged / "src-tauri"
    shutil.copytree(desktop / "src-tauri", crate, ignore=shutil.ignore_patterns("target", "gen"))
    shutil.copy2(desktop / "rust-toolchain.toml", staged)
    if (desktop / "dist").is_dir():
        shutil.copytree(desktop / "dist", staged / "dist")

    # Use the same installed-CLI preparation path as the IPC handler.
    shutil.copy2(tests / "fixtures" / "execution_start_t012.rs", crate / "src")
    with (crate / "src" / "lib.rs").open("a", encoding="utf-8") as lib:
        lib.write("\n#[cfg(test)]\nmod execution_start_t012;\n")

    executable = staged / ("evoharness.exe" if os.name == "nt" else "evoharness")
    build = subprocess.run(
        ["rustc", str(tests / "fixtures" / "execution_start_cli.rs"), "-o", str(executable)],
        cwd=staged, capture_output=True, encoding="utf-8", errors="replace", timeout=120,
    )
    assert build.returncode == 0, build.stdout + build.stderr

    result = subprocess.run(
        [
            "cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
            "--lib", "execution_start_t012::",
        ],
        cwd=staged,
        env={**os.environ, "T012_CLI": str(executable)},
        capture_output=True, encoding="utf-8", errors="replace", timeout=600,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 passed" in result.stdout, result.stdout
