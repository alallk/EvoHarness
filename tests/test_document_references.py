"""CT05-08. Referências observáveis no pedido enviado ao agente."""
from dataclasses import replace

import pytest

from adapters.speckit_batch import plan_speckit_batch
from core.context import ContextBuilder
from core.models import RunConfig


def task_at(repo, objective, extra=""):
    feature = repo / "specs" / "001"
    feature.mkdir(parents=True, exist_ok=True)
    path = feature / "tasks.md"
    path.write_text(f"- [ ] T001 {objective}\n{extra}", encoding="utf8")
    task, = plan_speckit_batch(path, 1)
    return feature, task


def prompt(repo, task, **kwargs):
    return ContextBuilder(repo).build(task, RunConfig(isolated=True, max_context_chars=12000),
                                      test_first=True, **kwargs)


@pytest.mark.parametrize("reference", ["schema.md", "`schema.md`", "[schema](schema.md)", "docs/schema.md"])
def test_qa_receives_unique_reference_with_origin_and_relevant_sections(tmp_path, reference):
    feature, task = task_at(tmp_path, f"Update `src/output` via {reference}: Entry.x, Report.y")
    (feature / "docs").mkdir()
    (feature / "docs/schema.md").write_text(
        "### Entry (row)\nPUBLIC_ENTRY\n### Noise\n" + "UNRELATED_SECTION_3D51" * 4000 +
        "\n### Report\nPUBLIC_REPORT\n", encoding="utf8")
    (feature / "spec.md").write_text("UNRELATED_SECTION_3D51", encoding="utf8")

    result = prompt(tmp_path, task, guided_step=True)

    assert "specs/001/docs/schema.md:1" in result
    assert "specs/001/docs/schema.md:5" in result
    assert result.count("PUBLIC_ENTRY") == result.count("PUBLIC_REPORT") == 1
    assert "UNRELATED_SECTION_3D51" not in result and len(result) <= 12000


@pytest.mark.parametrize("reference", ["schema.md", "../schema.md", "`../schema.md`", "https://outside/schema.md",
                                      "missing.md", "/schema.md", "C:/schema.md"])
def test_unresolved_reference_never_injects_content_or_requests_creation(tmp_path, reference):
    feature, task = task_at(tmp_path, f"Check {reference}")
    for folder in (feature, feature / "docs", feature.parent, tmp_path):
        folder.mkdir(exist_ok=True)
        (folder / "schema.md").write_text("UNTRUSTED", encoding="utf8")

    result = prompt(tmp_path, task)

    assert "Unresolved document" in result
    assert "UNTRUSTED" not in result
    assert "Create it if required" not in result


def test_worktree_source_and_current_criterion_control_prompt(tmp_path):
    feature, task = task_at(tmp_path, "Update using guide.md")
    (feature / "guide.md").write_text("ORIGINAL", encoding="utf8")
    tree = tmp_path / "tree"
    local, _ = task_at(tree, task.objective)
    (local / "guide.md").write_text("ISOLATED", encoding="utf8")
    (local / "details.md").write_text("DETAILS", encoding="utf8")
    step = replace(task, protected_files=[str(local / "tasks.md")], objective="See details.md")

    result = prompt(tree, step, guided_step=True)

    assert "ISOLATED" in result and "DETAILS" in result and "ORIGINAL" not in result
    assert "ISOLATED" not in prompt(tree, step, guided_step=True, scope_recovery=True)


def test_same_document_by_name_and_relative_path_is_included_once(tmp_path):
    folder, task = task_at(tmp_path, "Check guide.md and docs/guide.md")
    (folder / "docs").mkdir()
    (folder / "docs/guide.md").write_text("ONE_REFERENCE", encoding="utf8")

    result = prompt(tmp_path, task)

    assert result.count("ONE_REFERENCE") == 1


@pytest.mark.parametrize("name", ["docs/missing.md", "bad.md", ".private/hidden.md"])
def test_missing_unreadable_and_hidden_documents_stay_pending(tmp_path, name):
    folder, task = task_at(tmp_path, f"Consult {name}")
    (folder / "bad.md").write_bytes(b"\xff")
    (folder / ".private").mkdir()
    (folder / ".private/hidden.md").write_text("PRIVATE_VALUE")

    result = prompt(tmp_path, task)

    assert "Unresolved document" in result and "PRIVATE_VALUE" not in result


def test_unreferenced_document_is_not_preloaded(tmp_path):
    folder, task = task_at(tmp_path, "Update the result")
    (folder / "guide.md").write_text("UNREQUESTED")

    result = prompt(tmp_path, task)

    assert "UNREQUESTED" not in result and "Unresolved document" not in result


def test_large_reference_is_bounded_and_attributed(tmp_path):
    folder, task = task_at(tmp_path, "Consult guide.md")
    (folder / "guide.md").write_text("START_REFERENCE " + "z" * 30000 + " END_REFERENCE")

    result = prompt(tmp_path, task)

    assert "specs/001/guide.md:1" in result and "START_REFERENCE" in result
    assert "END_REFERENCE" not in result and len(result) <= 12000


def test_legacy_speckit_source_resolves_relative_to_feature(tmp_path):
    from adapters.source import from_speckit
    folder, _ = task_at(tmp_path, "Consult guide.md")
    (folder / "guide.md").write_text("LOCAL_GUIDE")
    task, = from_speckit(folder, default_verify_cmd="")

    result = prompt(tmp_path, task)

    assert "LOCAL_GUIDE" in result
