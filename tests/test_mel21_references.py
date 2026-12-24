"""MEL-21.3 — referências são fornecidas pelo adaptador."""
from core.acceptance_investigation import select_investigation_excerpts


def test_investigation_accepts_provider_without_manifest(tmp_path):
    from core.acceptance_adapter import AcceptanceReference

    (tmp_path / "sample.case").write_text("operation()")
    (tmp_path / "source.txt").write_text("real operation")
    (tmp_path / "other.txt").write_text("requested operation")
    reference = AcceptanceReference("sample.case", lambda root, name, files: [(name, 0), ("source.txt", 0)])
    result = select_investigation_excerpts(
        tmp_path, ["other.txt", "sample.case", "source.txt"], "requested", reference=reference,
    )
    assert [item["path"] for item in result] == ["sample.case", "source.txt"]


def test_untracked_reference_is_not_included(tmp_path):
    from core.acceptance_adapter import AcceptanceReference

    (tmp_path / "private.case").write_text("secret")
    (tmp_path / "visible.txt").write_text("requested operation")
    reference = AcceptanceReference("private.case", lambda *_: [("private.case", 0)])
    result = select_investigation_excerpts(tmp_path, ["visible.txt"], "requested", reference=reference)
    assert [item["path"] for item in result] == ["visible.txt"]
