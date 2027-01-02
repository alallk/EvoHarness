import json

import pytest

import harness


def test_catalog_matches_parser(capsys):
    assert harness.main(["capabilities", "--json", "--run-options"]) == 0
    catalog = json.loads(capsys.readouterr().out)["run_options"]
    assert catalog["version"] == 1
    opts = catalog["options"]
    parser = harness.build_parser()._subparsers._group_actions[0].choices["run"]
    assert set(opts) == {s for s in parser._option_string_actions if s not in ("-h", "--help")}
    assert all(o["effect"] and o["policy"] and "default" in o for o in opts.values())
    assert opts["--agent-cmd"]["policy"] == "local"
    assert opts["--timeout"]["default"] == 180
    assert opts["--extend-timeout"]["minimum"] == 0
    assert opts["--batch-size"]["sources"] == ["speckit"]
    assert "resume" not in opts["--related-context"]["sources"]
    assert opts["--isolated"]["policy"] == "fixed"


def test_resolve_sources_and_inactive():
    from core.run_options import catalog, resolve
    contract = catalog(harness.build_parser())
    args, rows = resolve(contract, "task", {"timeout_sec": 300, "extend_timeout_sec": 90},
                         {"batch": 4}, {"extend": 0})
    assert args == ["--extend-timeout", "0"]
    by_key = {r["key"]: r for r in rows}
    assert by_key["timeout"]["origin"] == "project"
    assert by_key["validation"]["value"] == 300
    assert by_key["extend"]["origin"] == "explicit"
    assert by_key["batch"]["inactive"] and not by_key["batch"]["sent"]
    for invalid in ({"batch": 1}, {"timeout": False}, {"extend": -1}, {"validation": 0}, {"cmd": "x"}):
        with pytest.raises(ValueError):
            resolve(contract, "task", {}, {}, invalid)
    with pytest.raises(ValueError):
        resolve(contract, "resume", {}, {}, {"compact": True})
    del contract["options"]["--timeout"]
    with pytest.raises(ValueError):
        resolve(contract, "task", {}, {}, {"timeout": 3})


def test_cli_preview(tmp_path, monkeypatch, capsys):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO('{"timeout":30,"extend":0}'))
    assert harness.main(["capabilities", "--json", "--preview-options", "task", "--repo", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["preview"]["flags"] == ["--timeout","30","--extend-timeout","0"]
    assert not list(tmp_path.iterdir())


def test_advice_requires_consistent_evidence():
    from core.run_options import recommend
    event = dict(task="T01", phase="implementation", kind="agent", status="timeout", timeout=180)
    ok = dict(event, status="ok")
    assert recommend([], "T01", 180)["reason"] == "insufficient"
    assert recommend([[event, event]], "T01", 180)["reason"] == "insufficient"
    assert recommend([[event], [ok]], "T01", 180)["reason"] == "mixed"
    assert recommend([[event], [event]], "T02", 180)["reason"] == "insufficient"
    assert recommend([[event], [event]], "T01", 200)["reason"] == "insufficient"
    advice = recommend([[event], [event]], "T01", 180)
    assert advice["extra"] == 45 and advice["phase"] == "implementation"


def test_machine_lock_blocks_other_process_and_releases(tmp_path):
    import subprocess
    import sys
    from core.harness_files import machine_run_lock
    script = "from core.harness_files import machine_run_lock; lock=machine_run_lock(); lock.__enter__()"
    with machine_run_lock():
        other = subprocess.run([sys.executable, "-c", script], capture_output=True)
        assert other.returncode != 0 and b"MachineBusy" in other.stderr
        assert harness.main(["run", "--repo", str(tmp_path), "--task", "T"]) != 0
    with machine_run_lock():
        pass


def test_slice_flag_all_new_task_sources():
    from core.run_options import catalog,resolve
    contract=catalog(harness.build_parser())
    for source in ("task","tasks-file","speckit"):
        flags,rows=resolve(contract,source,{}, {}, {"slice":True})
        assert "--slice-context" in flags
        assert not "--slice-context" in resolve(contract,source,{}, {}, {})[0]


def test_calibration_requires_both_switches():
    from core.run_options import catalog, resolve
    contract = catalog(harness.build_parser())
    contract["options"].pop("--no-auto-calibration")
    flags, rows = resolve(contract, "task", {}, {}, {})
    assert not any(r["key"] == "calibrate" for r in rows)
