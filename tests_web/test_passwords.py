import pytest
from test_service import login, post, state

from apps.web import __main__ as cli


def test_confirm(monkeypatch):
    replies = iter(
        ["first password", "other password", "first password", "first password"]
    )
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: next(replies))
    with pytest.raises(ValueError):
        cli.read_password()
    assert cli.read_password() == "first password"


def test_reset(app):
    a, b = login(app), login(app, "leo")
    cli.reset_password(app, "ana", "new password 123")
    assert state(a).status_code == 401 and state(b).status_code == 200
    assert (
        post(a, "login", user="ana", password="example password 123").status_code == 401
    )
    assert post(a, "login", user="ana", password="new password 123").status_code == 200


def test_invalid_reset_keeps_session(app):
    c = login(app)
    with pytest.raises(ValueError):
        cli.reset_password(app, "ana", "short")
    with pytest.raises(ValueError):
        cli.reset_password(app, "missing", "new password 123")
    assert state(c).status_code == 200
