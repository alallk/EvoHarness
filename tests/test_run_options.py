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
