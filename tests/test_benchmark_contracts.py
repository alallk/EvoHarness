"""Testes observáveis do executor de uma unidade da CT04."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from scripts import benchmark_contracts as bench


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def repo(tmp_path):
    project = tmp_path / "lab"
    project.mkdir()
    shutil.copyfile(ROOT / "pyproject.toml", project / "pyproject.toml")
    shutil.copytree(ROOT / "benchmarks/contracts", project / "benchmarks/contracts")
    (project / "scripts").mkdir()
    shutil.copyfile(ROOT / "scripts/benchmark_contracts.py", project / "scripts/benchmark_contracts.py")
    return project


def invoke(repo, *args):
    return subprocess.run([sys.executable, str(repo / "scripts/benchmark_contracts.py"), *args],
                          cwd=repo.parent, capture_output=True, timeout=30)


def files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def rows(output):
    return [json.loads(line) for line in (output / "resultados.jsonl").read_text(encoding="utf8").splitlines()]


def test_repeat_preserves_evidence_and_uses_only_one_scenario(repo):
    output = repo / ".harness/benchmarks/contratos"
    base = repo / "benchmarks/contracts"
    (base / "T06/base/.env").write_text("SECRET=private")
    (base / "T02/check.py").write_text("raise Exception()")
    before = files(repo)
    first = invoke(repo, "--scenario", "T06")
    assert first.returncode == 0, first.stderr
    one, = rows(output)
    assert one["scenario"] == "T06" and one["status"] == "passed"
    assert one["mode"] == "simulation" and one["agent_calls"] == 0
    assert one["model"] is None and one["tokens"] is None
    assert one["duration_sec"] >= 0 and one["evoharness_version"]
    assert one["checks"]["reference"]["exit_code"] == 0
    assert one["checks"]["defect"]["observed"] == "C01"
    folder = output / one["run_id"]
    saved = files(folder)
    assert json.loads((folder / "result.json").read_text()) == one
    assert (folder / "inputs/base/tasks.md").read_bytes() == (base / "T06/base/tasks.md").read_bytes()
    assert not any(b"SECRET=private" in data for data in files(output).values())
    assert invoke(repo, "--scenario", "T06").returncode == 0
    previous, two = rows(output)
    assert previous == one and one["run_id"] != two["run_id"]
    assert two["input_sha256"] == one["input_sha256"]
    assert saved == files(folder)
    assert before == {k: v for k, v in files(repo).items() if k.parts[0] != ".harness"}


@pytest.mark.parametrize("args", [[], ["--scenario", "../T06"], ["--scenario", "T01", "--scenario", "T02"]])
def test_invalid_selection_writes_nothing(repo, args):
    assert invoke(repo, *args).returncode == 2
    assert not (repo / ".harness").exists()


@pytest.mark.parametrize("code,expected", [
    ("pass", "failed"),
    ("raise AssertionError('C02')", "failed"),
    ("raise RuntimeError('C01')", "error"),
])
def test_wrong_outcome_is_recorded(repo, code, expected):
    (repo / "benchmarks/contracts/T06/check.py").write_text(code)
    result = invoke(repo, "--scenario", "T06")
    assert result.returncode == 1
    record, = rows(repo / ".harness/benchmarks/contratos")
    assert record["status"] == expected


def test_timeout_preserves_record(repo, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("check", 15)

    monkeypatch.setattr(bench.subprocess, "run", timeout)
    assert bench.main(["--scenario", "T06"], root=repo) == 1
    record, = rows(repo / ".harness/benchmarks/contratos")
    assert record["checks"]["reference"]["observed"] == "timeout"


def test_missing_node_is_not_a_success(repo, monkeypatch):
    monkeypatch.setattr(bench.shutil, "which", lambda _: None)
    assert bench.main(["--scenario", "T01"], root=repo) == 1
    record, = rows(repo / ".harness/benchmarks/contratos")
    assert record["status"] == "error"
    assert record["checks"]["defect"]["observed"] == "runner_unavailable"


@pytest.mark.parametrize("scenario", [f"T{i:02}" for i in range(1, 11)])
def test_each_scenario_runs_both_controls(repo, scenario):
    if scenario in {"T01", "T03", "T05", "T07", "T09"} and not shutil.which("node"):
        pytest.skip("Node.js necessário para esta base")
    assert bench.main(["--scenario", scenario], root=repo) == 0
    result, = rows(repo / ".harness/benchmarks/contratos")
    assert result["scenario"] == scenario
    assert result["checks"]["reference"]["observed"] == "passed"
    assert result["checks"]["defect"]["exit_code"] != 0


def test_missing_input_cannot_fall_back_to_another_version(repo):
    (repo / "benchmarks/contracts/T04/defect/greeting.py").unlink()
    assert bench.main(["--scenario", "T04"], root=repo) == 1
    result, = rows(repo / ".harness/benchmarks/contratos")
    assert result["status"] == "error" and not result["checks"]


def test_prior_assertion_does_not_hide_final_execution_error(repo):
    check = repo / "benchmarks/contracts/T06/check.py"
    check.write_text(
        "from capacity import allowed\n"
        "if not allowed(8):\n"
        "    try:\n"
        "        raise AssertionError('C01')\n"
        "    except AssertionError:\n"
        "        raise RuntimeError('broken runner')\n"
    )
    assert bench.main(["--scenario", "T06"], root=repo) == 1
    record, = rows(repo / ".harness/benchmarks/contratos")
    assert record["status"] == "error"
