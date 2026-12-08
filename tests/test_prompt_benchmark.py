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
test = Path("tests/acceptance/T001.py")
if "Test-first phase" in prompt or "Diagnose why the acceptance test could not run" in prompt:
    if test.exists():
        assert "ModuleNotFoundError" in prompt and "T001.py" in prompt
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text(
        "from runpy import run_path\n"
        "normalize = run_path('labels.py')['normalize_label']\n"
        "assert normalize(' A   B ') == 'a b'\n"
    )
    changed = test.as_posix()
else:
    Path("labels.py").write_text("def normalize_label(value):\n    return ' '.join(value.lower().split())\n")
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
        "acceptance-ready": {"implementation": 1},
        "repair-import": {"diagnostic": 1, "implementation": 1},
        "author-acceptance": {"test_first": 1, "implementation": 1},
    }
    assert all(row["approved"] and row["first_edit_sec"] is not None for row in rows.values())
    assert len(list(artifacts.rglob("*.log"))) >= 3
    summary = subprocess.check_output([sys.executable, str(script), "compare", str(output)], text=True)
    assert summary.count('"approved": 1') == 3
