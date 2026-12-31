"""Regressões da MEL-36."""
from adapters.task_acceptance import runner_diagnostics


def test_suite_identity_ignores_elapsed_time():
    def failure(ms):
        return f"✖ failing tests:\ntest at tests/x.js:7:1\n✖ starts service ({ms}ms)\n  Error: unavailable"
    assert runner_diagnostics(failure(10)) == runner_diagnostics(failure(34.5)) == ("starts service",)
    assert not runner_diagnostics("✔ starts service (10ms)")

def test_control_distinguishes_base_regression_and_environment():
    from adapters.verifier import CheckResult
    from core.suite_recovery import classify_suite

    failure = CheckResult(False, 1, "failure", .1)
    broken = CheckResult(False, 2, "failure", .1, environment_failure=True)
    assert classify_suite(broken, None) == "ENVIRONMENT_FAILURE"
    assert classify_suite(failure, broken) == "INCONCLUSIVE"
    assert classify_suite(failure, CheckResult(True, 0, "", .1)) == "CANDIDATE_ONLY"
    assert classify_suite(failure, failure) == "BASELINE_FAILURE"
    assert classify_suite(failure, CheckResult(False, 1, "other", .1)) == "INCONCLUSIVE"
    assert classify_suite(failure, CheckResult(False, 124, "failure", .1)) == "INCONCLUSIVE"
    assert classify_suite(CheckResult(False, 1, "", .1), CheckResult(False, 1, "", .1)) == "INCONCLUSIVE"

def exercise(repo, mode="persistent"):
    import json
    import subprocess
    import sys
    from harness import main

    calls = repo.parent / "calls"
    unavailable = repo.parent / "unavailable"
    unavailable.touch()
    repo.mkdir()
    (repo / ".gitignore").write_text(".harness/\n")
    if mode == "preflight":
        (repo / "value").write_text("existing")
    (repo / "accept.py").write_text("from pathlib import Path\nassert Path('value').exists()\n")
    (repo / "suite.py").write_text(
        "from pathlib import Path\n"
        f"flag = Path({str(unavailable)!r})\n"
        f"mode = {mode!r}\n"
        "if mode == 'regression' and not Path('value').exists(): exit(0)\n"
        "if flag.exists():\n"
        "    if mode == 'transient' and not Path('value').exists(): flag.unlink()\n"
        "    print('TAP version 13\\nnot ok 1 - existing service')\n"
        "    exit(1)\n"
    )
    (repo / "agent.py").write_text(
        "from pathlib import Path\nimport json\n"
        f"with Path({str(calls)!r}).open('a') as f: f.write('call\\n')\n"
        "Path('value').write_text('new')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=['value'], "
        "resumo_alteracao='ok', hipotese_ou_duvida=None)))\n"
    )
    for args in (["init", "-q"], ["config", "user.name", "Test"], ["config", "user.email", "test@example.org"],
                 ["add", "."], ["commit", "-qm", "base"]):
        subprocess.run(["git", *args], cwd=repo, check=True)
    cmd = f'"{sys.executable}" '
    code = main(["run", "--repo", str(repo), "--task", "Create value", "--isolated", "--non-interactive",
                 "--agent-cmd", cmd+'agent.py "{prompt_file}"', "--verify", cmd+"accept.py",
                 "--verify-suite", cmd+"suite.py", "--max-retries", "4"])
    journal = next((repo / ".harness/state").glob("*.json"))
    return code, journal, json.loads(journal.read_text(encoding="utf8")), calls, unavailable


def test_base_failure_retains_accepted_candidate(tmp_path):
    from pathlib import Path
    code, _, state, calls, _ = exercise(tmp_path / "project")
    assert code == 1 and state["transition"] == "partial"
    assert calls.read_text().splitlines() == ["call"]
    assert state["result"]["diagnosis"] == "BASELINE_FAILURE"
    assert state["attempts"][0]["criteria_results"][0]["status"] == "PASSED"
    assert state["attempts"][0]["tree"] == state["checkpoint"]
    assert (Path(state["worktree"]) / "value").read_text() == "new"
    assert not (tmp_path / "project/value").exists()

def test_resume_runs_checks_only_until_service_recovers(tmp_path):
    import json
    from harness import main

    repo = tmp_path / "project"
    _, journal, state, calls, unavailable = exercise(repo)
    assert state["validation_pending"]
    args = ["run", "--repo", str(repo), "--resume", journal.stem]
    assert main(args) == 1
    pending = json.loads(journal.read_text(encoding="utf8"))
    assert pending["validation_pending"] and pending["checkpoint"] == state["checkpoint"]
    assert pending["attempts"][-1]["phase"] == "revalidation"
    assert not pending["attempts"][-1]["agent_called"]
    unavailable.unlink()
    assert main(args) == 0
    assert calls.read_text().splitlines() == ["call"]
    assert (repo / "value").read_text() == "new"

def test_transient_failure_recovers_without_user_or_agent_retry(tmp_path):
    repo = tmp_path / "project"
    code, _, state, calls, _ = exercise(repo, "transient")
    assert code == 0
    assert [a["phase"] for a in state["attempts"]] == ["implementation", "revalidation"]
    assert not state["attempts"][-1]["agent_called"]
    assert calls.read_text().splitlines() == ["call"]
    assert (repo / "value").read_text() == "new"


def test_unchanged_candidate_stops_without_exhausting_budget(tmp_path):
    code, _, state, calls, _ = exercise(tmp_path / "project", "regression")
    assert code == 1
    assert state["attempts"][0]["suite_origin"] == "CANDIDATE_ONLY"
    assert len(calls.read_text().splitlines()) == 3
    assert state["result"]["diagnosis"] == "SUITE_NO_PROGRESS"

def test_preflight_failure_on_unchanged_base_never_requests_edit(tmp_path):
    code, _, state, calls, _ = exercise(tmp_path / "project", "preflight")
    assert code == 1
    assert not calls.exists()
    assert state["transition"] == "blocked"
    assert state["reason"] == "BASELINE_FAILURE"
