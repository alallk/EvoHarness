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
