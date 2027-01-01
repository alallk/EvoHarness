from test_recovery_policy import failed


def test_simulate_without_execution(tmp_path, capsys):
    import json
    from harness import main
    folder = tmp_path / ".harness/runs"
    folder.mkdir(parents=True)
    key = "20270101T120430369920Z-" + "a"*32
    attempts = [dict(failed(), attempt=n, duration_sec=900, agent_duration_sec=8,
                     validation_durations_sec={"A":1}, error_output="never_print") for n in range(1,6)]
    data = dict(run_id=key, results=[dict(task_id="T", status="BLOCKED", attempts=attempts)])
    target = folder / (key + ".json")
    target.write_text(json.dumps(data))
    args = ["commands","--repo",str(tmp_path),"--simulate",key]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "never_print" not in out
    result, = json.loads(out)["tasks"]
    assert result["after_attempt"] == 3 and result["observed_later_seconds"] == 18
    assert main(args + ["--active-limit", "10"]) == 0
    assert json.loads(capsys.readouterr().out)["tasks"][0]["after_attempt"] == 2
    assert main(["commands","--repo",str(tmp_path),"--simulate","../bad"]) != 0
    assert list(folder.iterdir()) == [target]
