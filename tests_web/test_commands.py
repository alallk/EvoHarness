from unittest.mock import Mock

from apps.web import __main__ as cli
from harness import main


def test_commands_share_database(tmp_path, monkeypatch):
    home = tmp_path / "data"
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: "test secret 123")
    assert main(["web", "--home", str(home), "user", "ana"]) == 0
    monkeypatch.setattr(cli, "Server", Mock())
    assert main(["serve", "--home", str(home)]) == 0
    assert cli.Server.call_args.args[0] == ("0.0.0.0", 7443)
    assert main(["web", "--home", str(home), "reset-password", "ana"]) == 0
    assert main(["web", "--home", str(home), "backup", str(tmp_path / "out.db")]) == 0
    assert (tmp_path / "out.db").stat().st_size > 0
