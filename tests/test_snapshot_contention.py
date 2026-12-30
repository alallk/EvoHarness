"""A publicação do diário tolera um leitor temporário sem perder o estado anterior."""

from pathlib import Path

import pytest

from core.harness_files import write_snapshot


@pytest.mark.parametrize("blocked", [1, 100])
def test_snapshot_retries_transient_reader_and_preserves_previous_on_failure(
    tmp_path, monkeypatch, blocked
):
    journal = tmp_path / "state.json"
    journal.write_text("before")
    replace = Path.replace
    calls = []

    def publish(path, target):
        calls.append(path)
        assert journal.read_text() == "before"
        if len(calls) <= blocked:
            raise PermissionError("reader active")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", publish)
    if blocked == 1:
        write_snapshot(journal, "after")
        assert journal.read_text() == "after"
        assert len(calls) == 2
    else:
        with pytest.raises(PermissionError, match="reader active"):
            write_snapshot(journal, "after")
        assert journal.read_text() == "before"
        assert 1 < len(calls) <= 6
    assert list(tmp_path.iterdir()) == [journal]
