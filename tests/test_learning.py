import json
import sys

from adapters.verifier import Verifier
from core.learning import RULES, compare_runs
from core.models import AttemptRecord, RunConfig, TaskResult
from core.telemetry import TelemetryStore
from harness import main


def test_learning_requires_distinct_runs_and_applies_approved_guidance_only_to_test_phase(tmp_path, capsys):
    store = TelemetryStore(tmp_path)
    failure = TaskResult(
        "T01", "Resultado", "FAILED",
        attempts=[AttemptRecord(
            1, False, phase="test_first", learning_signals=["test-first-scope"],
        )],
    )
    args = ["learn", "--repo", str(tmp_path)]
    approved = tmp_path / ".harness/learned-rules.json"
    store.save_run(RunConfig(), [failure])
    assert main([*args, "--approve", "test-first-scope"]) == 1
    assert not approved.exists()

    store.save_run(RunConfig(), [failure])
    assert main(args) == 0
    assert "test-first-scope (proposta)" in capsys.readouterr().out
    assert not approved.exists()
    assert main([*args, "--approve", "test-first-scope"]) == 0
    assert len(json.loads(approved.read_text(encoding="utf-8"))["test-first-scope"]["evidence"]) == 2

    script = tmp_path / "agent.py"
    guidance = RULES["test-first-scope"].english_instruction
    script.write_text(
        "from pathlib import Path\nimport sys\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "if 'Test-first phase' in prompt:\n"
        f"    assert {guidance!r} in prompt\n"
        "    path = Path('tests/acceptance/T01.py')\n"
        "    path.parent.mkdir(parents=True)\n"
        "    path.write_text('from pathlib import Path\\nassert Path(\"answer.txt\").exists()\\n')\n"
        "else:\n"
        f"    assert {guidance!r} not in prompt\n"
        "    Path('answer.txt').touch()\n",
        encoding="utf-8",
    )
    assert main([
        "run", "--repo", str(tmp_path), "--task", "Produzir resultado", "--tdd",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--max-retries", "1", "--no-commit", "--no-rollback",
    ]) == 0
    attempts = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))["results"][0]["attempts"]
    assert [attempt["applied_rules"] for attempt in attempts] == [["test-first-scope"], []]
    assert main([*args, "--revoke", "test-first-scope"]) == 0
    assert json.loads(approved.read_text(encoding="utf-8")) == {}


def test_comparison_matches_task_model_and_acceptance():
    def run(timestamp, model, command, applied=()):
        return {
            "timestamp_utc": timestamp,
            "results": [{
                "task_id": "T01", "status": "PASSED", "contract": {"objective": "Resultado"},
                "acceptance_cmd": command,
                "attempts": [{"reported_model": model, "applied_rules": applied}],
            }],
        }

    rule = "test-first-scope"
    baseline = run("2026-12-01", "small", "test")
    candidate = run("2026-12-03", "small", "test", [rule])
    other_model = run("2026-12-03", "large", "test", [rule])
    other_check = run("2026-12-03", "small", "test-alternative", [rule])
    assert compare_runs([baseline, candidate, other_model, other_check], rule, "2026-12-02") == (
        baseline["results"], candidate["results"],
    )


def test_verifier_cannot_approve_a_rule(tmp_path):
    script = tmp_path / "verify.py"
    script.write_text(
        "from pathlib import Path\n"
        "path = Path('.harness/learned-rules.json')\n"
        "path.parent.mkdir()\n"
        "path.write_text('{}')\n",
        encoding="utf-8",
    )
    result = Verifier(tmp_path).run_command(f'"{sys.executable}" verify.py')
    assert not result.passed
    assert "learned-rules.json" in result.output
    assert not (tmp_path / ".harness/learned-rules.json").exists()
