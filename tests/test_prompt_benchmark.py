import json
import os
from pathlib import Path
import subprocess
import sys


def test_prompt_benchmark_runs_and_compares_all_scenarios(tmp_path):
    root = Path(__file__).resolve().parents[1]
    script = root / "benchmarks" / "prompt_benchmark.py"
    agent = tmp_path / "simulated_agent.py"
    agent.write_text(
        r"""import json
import sys
from pathlib import Path

prompt = Path(sys.argv[1]).read_text(encoding="utf-8")
if "Task decomposition" in prompt:
    print(json.dumps({"atomic": True}))
    raise SystemExit(0)
import re
task_id = (re.search(r"T001-C0[12]", prompt) or re.search(r"T001", prompt)).group()
test = Path("tests/acceptance") / f"{task_id}.py"
second = task_id == "T001-C02"
if "Test-first phase" in prompt or "Diagnose why the acceptance test could not run" in prompt:
    if test.exists():
        assert "ModuleNotFoundError" in prompt and "T001.py" in prompt
        if "fora de tests/" not in prompt and "outside tests/" not in prompt:
            Path("labels.py").write_text("def normalize_label(value):\n    return ' '.join(value.lower().split())\n")
            print(json.dumps(dict(status_proposto="alteracao_aplicada", arquivos_alterados=["labels.py"], hipotese_ou_duvida=None)))
            raise SystemExit(0)
    if second:
        assert "return ' '.join(value.lower().split())" in Path("labels.py").read_text()
        assert Path("tests/acceptance/T001-C01.py").is_file()
    test.parent.mkdir(parents=True, exist_ok=True)
    function, expected = ("count_words", "2") if second else ("normalize_label", "'a b'")
    test.write_text(
        "from runpy import run_path\n"
        f"check = run_path('labels.py')['{function}']\n"
        f"assert check(' A   B ') == {expected}\n"
    )
    changed = test.as_posix()
else:
    source = Path("labels.py")
    old, new = ("return -1", "return len(value.split())") if second else (
        "return value", "return ' '.join(value.lower().split())",
    )
    source.write_text(source.read_text().replace(old, new))
    changed = "labels.py"
print(json.dumps(dict(status_proposto="alteracao_aplicada", arquivos_alterados=[changed], hipotese_ou_duvida=None)))
""",
        encoding="utf-8",
    )
    output = tmp_path / "results.jsonl"
    artifacts = tmp_path / "artifacts"
    env = {**os.environ, "PYTHONPATH": str(root)}
    invocation = f'"{sys.executable}" "{agent}" "{{prompt_file}}"'
    subprocess.run(
        [
            sys.executable, str(script), "run", "--variant", "test", sys.executable,
            "--agent", "simulated", invocation, "--output", str(output),
            "--artifacts", str(artifacts), "--timeout", "20",
        ],
        cwd=tmp_path, env=env, check=True, timeout=120,
    )
    rows = {row["scenario"]: row for row in map(json.loads, output.read_text(encoding="utf-8").splitlines())}
    assert {key: row["attempts_by_phase"] for key, row in rows.items()} == {
        "acceptance-ready": {"planning": 1, "implementation": 1},
        "repair-import": {"planning": 1, "diagnostic": 2, "implementation": 1},
        "author-acceptance": {"planning": 1, "test_first": 1, "implementation": 1},
        "guided-criteria": {"planning": 1, "test_first": 2, "implementation": 2},
    }
    assert [(step["id"], step["phase"]) for step in rows["guided-criteria"]["steps"]] == [
        ("T001", "planning"),
        ("T001-C01", "test_first"), ("T001-C01", "implementation"),
        ("T001-C02", "test_first"), ("T001-C02", "implementation"),
    ]
    assert rows["repair-import"]["steps"][1]["failure"] == "agent_scope"
    assert all(row["approved"] and row["first_edit_sec"] is not None for row in rows.values())
    assert len(list(artifacts.rglob("*.log"))) >= 4
    summary = subprocess.check_output([sys.executable, str(script), "compare", str(output)], text=True)
    assert summary.count('"approved": 1') == 4
