import json
import subprocess
import sys
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_capabilities_describes_invoked_cli_without_writing_to_project(tmp_path):
    protected = (".specify", ".specs", "specs", ".harness")
    for name in protected:
        directory = tmp_path / name
        directory.mkdir()
        (directory / "existing").write_bytes(b"preserve me")
    before = {path.relative_to(tmp_path): path.read_bytes()
              for path in tmp_path.rglob("*") if path.is_file()}

    result = subprocess.run(
        [sys.executable, str(ROOT / "harness.py"), "capabilities", "--json"],
        cwd=tmp_path, capture_output=True, text=True, timeout=10,
    )

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    release = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert json.loads(result.stdout) == {
        "contract_version": 1,
        "product": "evoharness",
        "version": release["version"],
        "capabilities": ["init-repo:1", "reset-repo:1", "configure-profiles:1", "questions:1"],
    }
    assert {path.relative_to(tmp_path): path.read_bytes()
            for path in tmp_path.rglob("*") if path.is_file()} == before
    assert {path.name for path in tmp_path.iterdir()} == set(protected)
