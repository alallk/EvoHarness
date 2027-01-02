"""MEL-13: contratos das fontes e integridade do checklist."""
import json
from pathlib import Path
import subprocess

import pytest

from adapters.source import from_yaml, resolve_speckit_tasks
from adapters.speckit_batch import SpecKitProgress, plan_speckit_batch


@pytest.mark.parametrize("data,message", [
    (["T"], "mapa"), ({"tasks": [], "unexpected": 1}, "apenas"),
    ({"tasks": "text"}, "lista"), ({"tasks": [{}]}, "objective"),
    ({"tasks": [{"objective": " "}]}, "objetivo textual"),
    ({"tasks": [{"objective": "item", "new_field": 1}]}, "não interpretados"),
    ({"tasks": [{"objective": "item", "title": 1}]}, "textuais"),
    ({"tasks": [{"objective": "item", "dependencies": [1]}]}, "lista de textos"),
    ({"tasks": [{"objective": "item", "criteria": "one"}]}, "lista"),
    ({"tasks": [{"objective": "item", "criteria": [1]}]}, "description"),
    ({"tasks": [{"objective": "item", "criteria": [{"other": 1}]}]}, "não interpretados"),
    ({"tasks": [{"objective": "item", "criteria": [{}]}]}, "válidos"),
    ({"tasks": [{"objective": "item", "criteria": [
        {"id": "C01", "description": "a"}, {"id": "c01", "description": "b"}]}]}, "duplicado"),
    ({"tasks": [{"id": "T01", "objective": "item"}] * 2}, "duplicados"),
    ({"tasks": [{"objective": "item", "dependencies": ["T99"]}]}, "desconhecidas"),
    ({"tasks": [{"id": "T01", "objective": "item", "dependencies": ["T01"]}]}, "circulares"),
])
def test_strict_yaml_rejects_ambiguous_backlog(tmp_path, data, message):
    path = tmp_path / "tasks.yaml"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=message):
        from_yaml(path, strict=True)


def test_strict_yaml_retains_criterion_source(tmp_path):
    path = tmp_path / "tasks.yaml"
    with pytest.raises(FileNotFoundError):
        from_yaml(path, strict=True)
    path.write_text("tasks:\n- objective: item\n  criteria:\n  - id: C01\n    description: check\n")
    task, = from_yaml(path, strict=True)
    criterion, = task.criteria
    assert criterion.id == "C01" and criterion.origin.path == str(path)
    assert criterion.origin.excerpt == "check"


@pytest.mark.parametrize("scenario,match", [
    ("missing", "indisponível"), ("timeout", "30 segundos"), ("failure", "unavailable"),
    ("bad_json", "JSON"), ("missing_tasks", "TASKS"), ("missing_feature", "FEATURE_DIR"),
    ("root", "fora"), ("missing_file", "não encontrado"), ("powershell", ""),
])
def test_spec_discovery_respects_script_contract(tmp_path, monkeypatch, scenario, match):
    folder = tmp_path / ".specify/scripts"
    script = "powershell/check-prerequisites.ps1"
    if scenario != "missing":
        (folder / script).parent.mkdir(parents=True)
        (folder / script).write_text("placeholder")
    monkeypatch.setattr("adapters.source.shutil.which", lambda name: "pwsh")
    target = tmp_path / "specs/feature/tasks.md"
    target.parent.mkdir(parents=True)
    if scenario != "missing_file":
        target.write_text("- [ ] T01 item")

    def execute(command, **options):
        assert command == ["pwsh", "-NoProfile", "-File", str(folder / script), "-Json", "-PathsOnly"]
        assert options["cwd"] == tmp_path and options["timeout"] == 30
        if scenario == "timeout":
            raise subprocess.TimeoutExpired(command, 30)
        data = {"TASKS": str(target), "FEATURE_DIR": str(target.parent)}
        if scenario == "missing_tasks":
            del data["TASKS"]
        if scenario == "missing_feature":
            del data["FEATURE_DIR"]
        if scenario == "root":
            data.update(FEATURE_DIR="specs", TASKS="specs/tasks.md")
        return subprocess.CompletedProcess(command, int(scenario == "failure"),
                                           "invalid" if scenario == "bad_json" else json.dumps(data), "unavailable")

    monkeypatch.setattr("adapters.source.subprocess.run", execute)
    if match:
        with pytest.raises((ValueError, FileNotFoundError), match=match):
            resolve_speckit_tasks(tmp_path)
    else:
        assert resolve_speckit_tasks(tmp_path) == target.resolve()


@pytest.mark.parametrize("text,error", [
    ("- Interface [C01]: API", "prontidão sem tarefa"),
    ("- [ ] T01 item\n- Interface [C01]: API\n- Interface [c01]: CLI", "prontidão duplicada"),
    ("- [ ] orphan\n## T01: item", "checkbox sem tarefa"),
    ("- [ ] T01 item\n- [ ] T01 another", "Tarefa duplicada"),
    ("- [ ] T01 item\nT01 -> T99", "desconhecida"),
    ("- Aceite [C01]: missing", "aceite sem tarefa"),
    ("- [ ] T01 item\n- Aceite [C01]: one\n- Aceite [c01]: two", "aceite duplicado"),
    ("## T01: item\n## T01: another", "duplicada"),
])
def test_unambiguous_checklist_required(tmp_path, text, error):
    path = tmp_path / "tasks.md"
    path.write_text(text, encoding="utf8")
    with pytest.raises(ValueError, match=error):
        plan_speckit_batch(path, 1, strict=True)
    assert path.read_text(encoding="utf8") == text


def test_checklist_location_and_batch_size(tmp_path):
    path = tmp_path / "tasks.md"
    from adapters.source import speckit_tasks_file
    with pytest.raises(FileNotFoundError, match="tasks.md"):
        speckit_tasks_file(tmp_path)
    path.write_text("- [ ] item")
    with pytest.raises(ValueError, match="batch-size"):
        plan_speckit_batch(path, 0)
    with pytest.raises(ValueError, match="dentro"):
        SpecKitProgress(tmp_path / "nested", path)
    task, = plan_speckit_batch(path, 1)
    assert task.id == "T01"


@pytest.mark.parametrize("event,message", [
    ("missing", "rastreado"), ("different", "divergiu"), ("after_prepare", "fonte mudou"),
    ("expected", "durante a recuperação"), ("concurrent", "documentos mudaram"),
    ("strict", "documentos mudaram"), ("plan", "plano mudaram"), ("task", "linha da tarefa"),
    ("recover", ""),
])
def test_checklist_keeps_concurrent_changes(tmp_path, monkeypatch, event, message):
    path = tmp_path / "tasks.md"
    original = b"- [ ] T01 item\n- [ ] T02 other\n"
    path.write_bytes(original)
    progress = SpecKitProgress(tmp_path, path)
    publication = progress.publication("T01")
    if event == "recover":
        progress.recover_publication("T01", publication)
        assert path.read_bytes() == original.replace(b"[ ]", b"[x]", 1)
        assert progress.completed == {"T01"}
        return
    if event == "plan":
        (tmp_path / "plan.md").write_text("new")
    elif event == "missing":
        path.unlink()
    elif event == "concurrent":
        check = progress.validate

        def edit_after_check(*args, **kwargs):
            check(*args, **kwargs)
            path.write_bytes(original + b"local\n")

        monkeypatch.setattr(progress, "validate", edit_after_check)
    else:
        path.write_bytes(original.replace(b"item", b"local"))
    with pytest.raises(ValueError, match=message):
        if event in {"missing", "different"}:
            progress.prepare_commit(path, "T01", original, publication)
        elif event == "after_prepare":
            progress.recover_publication("T01", publication)
        else:
            progress.complete({"T01"}, allow_other_edits=event != "strict",
                              expected=original if event == "expected" else None)
    assert not progress.completed
    if path.exists():
        assert b"[x]" not in path.read_bytes()
        if event != "plan":
            assert b"local" in path.read_bytes()


def test_plan_issue_is_structured_and_omits_checklist_text(tmp_path):
    from adapters.speckit_batch import PlanIssue, plan_speckit_batch
    import pytest
    source = tmp_path / "tasks.md"
    source.write_text("- [ ] T001 private\n- [ ] T001 secret\n", encoding="utf8")
    with pytest.raises(PlanIssue) as error:
        plan_speckit_batch(source, 1, strict=True)
    assert error.value.issue == {"kind": "duplicate_task", "line": 2, "tasks": ["T001"]}


@pytest.mark.parametrize("grouped", [True, False])
def test_auxiliary_checklist_is_never_published(tmp_path, grouped):
    from harness import main
    path = tmp_path / "tasks.md"
    prefix = "## Checklist de conformidade constitucional\r\n- [ ] Revisar\r\n- [x] Verificar\r\n## Tarefas\r\n"
    task = "#### T-032: Primeiro\r\n- [ ] Entregar" if grouped else "- [ ] T-032 Entregar"
    path.write_bytes((prefix + task).encode("utf-8-sig"))
    assert main(["run", "--repo", str(tmp_path), "--speckit", "tasks.md", "--batch-size", "1",
                 "--non-interactive", "--plan-only"]) == 0
    chosen = plan_speckit_batch(path, 1, strict=True)
    assert [t.id for t in chosen] == ["T-032"]
    progress = SpecKitProgress(tmp_path, path)
    progress.recover_publication("T-032", progress.publication("T-032"))
    assert progress.completed == {"T-032"}
    assert path.read_bytes() == (prefix + task.replace("[ ]", "[x]")).encode("utf-8-sig")


def test_auxiliary_section_ends_before_orphan(tmp_path):
    path = tmp_path / "tasks.md"
    path.write_text("## Checklist auxiliar\n- [ ] Optional\n## Tasks\n- [ ] orphan\n## T01: Next\n- [ ] go")
    with pytest.raises(ValueError, match="Linha 4: checkbox sem tarefa"):
        plan_speckit_batch(path, 1, strict=True)
