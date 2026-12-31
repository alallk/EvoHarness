from pathlib import Path

import pytest

from harness import build_parser


def test_serve_arguments():
    parser = build_parser()
    args = parser.parse_args(
        ["serve", "--bind", "127.0.0.1", "--port", "9001", "--home", "data"]
    )
    assert (args.bind, args.port, args.home) == ("127.0.0.1", 9001, Path("data"))
    assert parser.parse_args(["serve"]).cmd == "serve"
    with pytest.raises(SystemExit):
        parser.parse_args(["web"])


@pytest.mark.parametrize(
    "op", ["user", "reset-password", "grant", "revoke", "backup", "reconcile"]
)
def test_web_operations(op):
    values = {
        "grant": ["ana", "demo", ".", "sources.json"],
        "revoke": ["ana", "demo"],
        "backup": ["out.db"],
        "reconcile": ["id", "--confirmed-inactive"],
    }
    args = build_parser().parse_args(
        ["web", "--home", "private", op, *values.get(op, ["ana"])]
    )
    assert args.cmd == op and args.home == Path("private")


def test_retention_review_and_apply(tmp_path, capsys):
    from harness import main
    import json
    args = ["web", "--home", str(tmp_path), "retention"]
    assert main(args + ["--days", "90", "--backups", "0"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["current"]["backups"] == 10 and plan["proposed"]["days"] == 90
    assert not list(tmp_path.iterdir())
    assert main(args + ["--days","90","--backups","0","--apply",plan["revision"]]) == 0
    capsys.readouterr()
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["current"] == plan["proposed"]
    with pytest.raises(SystemExit):
        main(args + ["--days","2","--apply",plan["revision"]])
