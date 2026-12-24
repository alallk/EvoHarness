"""Check the CT02 fixtures in clean copies without invoking an LLM."""

from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from adapters.speckit_batch import plan_speckit_batch


ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "contracts"
# The failing criterion is part of the fixture, independent of the model.
CASES = [
    ("T01", "score.js", "C02"),
    ("T02", "pages.py", "C01"),
    ("T03", "queue.js", "C01"),
    ("T04", "greeting.py", "C01"),
    ("T05", "labels.js", "C02"),
    ("T06", "capacity.py", "C01"),
    ("T07", "codes.js", "C02"),
    ("T08", "prices.py", "C02"),
    ("T09", "notice.js", "C02"),
    ("T10", "duration.py", "C02"),
]


@pytest.mark.parametrize("task_id,target,criterion", CASES)
def test_contract_fixture_exposes_only_the_task_and_detects_the_defect(
    tmp_path, task_id, target, criterion
):
    folder = ROOT / task_id
    base = folder / "base"
    task, = plan_speckit_batch(base / "tasks.md", 1, strict=True, infer_criteria=True)
    assert task.id == task_id
    assert [item.id for item in task.criteria] == ["C01", "C02"]
    assert target in task.objective
    expected = {"tasks.md"}
    if task_id not in {"T01", "T03"}:
        expected.add(target)
    if target.endswith(".js"):
        expected.add("package.json")
    assert {p.name for p in base.iterdir()} == expected
    assert all(p.is_file() and not p.is_symlink() for p in base.iterdir())

    check = (folder / "check").with_suffix(Path(target).suffix).read_text(encoding="utf8")
    if target.endswith(".js"):
        node = shutil.which("node")
        if not node:
            pytest.skip("Node.js necessário para conferir esta base")
        command = [node, "--input-type=module", "-e", check]
    else:
        command = [sys.executable, "-E", "-B", "-X", "utf8", "-c", check]

    for version in ("reference", "defect"):
        project = shutil.copytree(base, tmp_path / version)
        replacement = folder / version / target
        if replacement.exists():
            shutil.copyfile(replacement, project / target)
        result = subprocess.run(command, cwd=project, capture_output=True, timeout=15)
        error = result.stderr.decode("utf8", errors="replace")
        if version == "reference":
            assert result.returncode == 0, error
        else:
            assert result.returncode != 0
            assert any(
                line.startswith("AssertionError") and line.endswith(": " + criterion)
                for line in error.splitlines()
            ), error
