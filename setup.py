"""Grava a origem Git nos artefatos distribuídos pelo setuptools."""

import json
from pathlib import Path
from runpy import run_path

from setuptools import setup
from setuptools.command.build_py import build_py
from setuptools.command.sdist import sdist


ROOT = Path(__file__).resolve().parent
release = run_path(str(ROOT / "core" / "release.py"))


def write_build_info(package_dir: Path, stamp: dict) -> None:
    target = package_dir / release["BUILD_INFO"]
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(stamp) + "\n", encoding="utf-8")
    temporary.replace(target)


class BuildWithRevision(build_py):
    def run(self):
        stamp = release["source_revision"](ROOT)
        super().run()
        write_build_info(Path(self.build_lib) / "core", stamp)


class SourceWithRevision(sdist):
    def make_release_tree(self, base_dir, files):
        stamp = release["source_revision"](ROOT)
        super().make_release_tree(base_dir, files)
        write_build_info(Path(base_dir) / "core", stamp)


setup(cmdclass={"build_py": BuildWithRevision, "sdist": SourceWithRevision})
