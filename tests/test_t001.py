from pathlib import Path
import subprocess


def test_desktop_execution_contract():
    desktop = Path(__file__).resolve().parents[1] / "apps" / "desktop"
    result = subprocess.run(
        [
            "cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
            "--test", "execution_contract",
        ],
        cwd=desktop,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "running 0 tests" not in result.stdout, result.stdout
