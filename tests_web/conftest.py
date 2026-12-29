import pytest

from apps.web.server import add_user, create_app, grant

ORIGIN = "https://localhost:7443"


@pytest.fixture
def app(tmp_path):
    a = create_app(tmp_path / "test.db", ORIGIN)
    for user in ("ana", "leo"):
        add_user(a, user, "example password 123")
        project = tmp_path / user
        project.mkdir()
        grant(a, user, user, project, {"demo": ["task", "Teste"]})
    return a
