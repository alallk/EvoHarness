"""Identidade do código-fonte usado para executar ou empacotar o EvoHarness."""

import json
import subprocess
import tomllib
from importlib.metadata import version
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parent
BUILD_INFO = "_build_info.json"


def source_revision(root: Path) -> dict:
    """Usa apenas o Git do próprio checkout e mantém os metadados de um sdist."""
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=5,
        ).stdout.strip()

    try:
        if Path(git("rev-parse", "--show-toplevel")).resolve() == root.resolve():
            commit = git("rev-parse", "HEAD")
            dirty = bool(git("status", "--porcelain", "--untracked-files=normal"))
            return {"commit": commit, "dirty": dirty}
    except (OSError, subprocess.SubprocessError):
        pass
    info = root / "core" / BUILD_INFO
    if info.is_file():
        return json.loads(info.read_text(encoding="utf-8"))
    return {"commit": None, "dirty": None}


def package_version() -> str:
    """Return the version of this checkout or the installed distribution."""
    project = PACKAGE_ROOT.parent / "pyproject.toml"
    if project.is_file():
        return tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
    return version("evoharness")


def cli_capabilities() -> dict:
    """Describe the current CLI contract independently of any target repository."""
    return {
        "contract_version": 1,
        "product": "evoharness",
        "version": package_version(),
        "capabilities": ["init-repo:1", "reset-repo:1", "configure-profiles:1", "questions:1"],
    }


def release_info() -> dict:
    root = PACKAGE_ROOT.parent
    project = root / "pyproject.toml"
    if project.is_file():
        revision = source_revision(root)
    else:
        info = PACKAGE_ROOT / BUILD_INFO
        revision = json.loads(info.read_text(encoding="utf-8")) if info.is_file() else {"commit": None, "dirty": None}
    return {"version": package_version(), **revision}
