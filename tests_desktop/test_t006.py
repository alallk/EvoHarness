from pathlib import Path
import shutil
import subprocess


def test_desktop_recognizes_advertised_execution_capabilities(tmp_path):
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
    shutil.copy2(tests / "fixtures" / "cli_execution_capabilities.rs", crate / "tests")

    result = subprocess.run(
        [
            "cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
            "--test", "cli_execution_capabilities",
        ],
        cwd=staged,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 passed" in result.stdout, result.stdout
