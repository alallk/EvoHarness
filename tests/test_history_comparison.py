import json

from core.auditor import HarnessAuditor


def test_history_compares_equivalent_attempts_and_preserves_missing_values(tmp_path):
    runs = tmp_path / ".harness/runs"
    runs.mkdir(parents=True)
    for i in range(6):
        ok = i >= 3
        a = {
            "phase": "implementation",
            "stage_failed": "" if ok else "acceptance",
            "duration_sec": 2,
            "agent_called": True,
            "passed": ok,
            "tokens": 10,
            "agent_profile": "dev",
            "reported_model": "another" if i == 5 else "local",
            "retry_memory": {"prompt_chars": 100},
        }
        if i == 4:
            a.update(
                tokens=None,
                agent_exit_code=124,
                passed=False,
                stage_failed="agent_timeout",
            )
        run = {
            "run_id": f"run-{i}",
            "timestamp_utc": str(i),
            "config": {
                "prompt_format": "compact" if ok else "standard",
                "agent_cmd": "SECRET_VALUE",
            },
            "results": [
                {
                    "task_id": "T01",
                    "contract": {"objective": "Private data"},
                    "status": "PASSED" if ok and i != 4 else "BLOCKED",
                    "attempts": [a],
                }
            ],
        }
        (runs / f"{i}.json").write_text(json.dumps(run))
    report = (
        HarnessAuditor(tmp_path).generate_history_report().read_text(encoding="utf8")
    )
    for term in (
        "run-0",
        "run-2",
        "compact",
        "standard",
        "local",
        "another",
        "amostra pequena",
        "Hipótese",
        "1/2",
        "indisponível",
        "tempo limite",
    ):
        assert term in report
    assert "SECRET_VALUE" not in report and "Private data" not in report


def test_context_pairs_ignore_sample_ids_but_require_same_limits_and_model():
    from core.history_comparison import comparison

    def sample(name, sliced, size, timeout=120, model="local"):
        attempt = dict(task_id="A", phase="implementation", agent_called=True,
                       context_chars=size, reported_model=model, passed=True)
        config = dict(slice_context=sliced, calibration=dict(
            implementation=dict(effective=timeout, runs=[name])))
        return dict(run_id=name, config=config, results=[
            dict(task_id="A", contract={"objective": "same"}, status="PASSED", attempts=[attempt])])

    rows = [sample("original", False, 1200), sample("changed", True, 900),
            sample("other", True, 800, 130), sample("different", False, 1600, model="second")]
    pairs = [line for line in comparison(rows) if line.startswith("- Par ")]
    assert len(pairs) == 1
    assert "original" in pairs[0] and "changed" in pairs[0] and "-300" in pairs[0]
    assert not any(line.startswith("- Par ") for line in comparison(rows[1:]))
