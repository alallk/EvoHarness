"""Decisões observáveis de revisão do aceite e publicação isolada."""
import json
import shutil
import subprocess
import sys

import pytest

from harness import main


@pytest.mark.skipif(not shutil.which("node"), reason="Node indisponível")
@pytest.mark.parametrize("mode", ["alias", "weak", "limited", "second_review", "repair", "sidecars", "product_tmp", "strong", "wrong_key"])
def test_isolated_control_and_scope(tmp_path, mode):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "package.json").write_text('{"type":"module"}')
    (tmp_path / "tasks.md").write_text(
        "- [ ] T001 Criar " + chr(96) + "item.ts" + chr(96) + " com interface Item e Item.código\n",
        encoding="utf8",
    )
    (tmp_path / "agent.py").write_text(f"mode={mode!r}\n" + r'''
import json, sys
from pathlib import Path
prompt = Path(sys.argv[2]).read_text(encoding="utf8")
files = {}
if sys.argv[1] == "qa":
    name = "tests/T001.test.js"
    review = Path(name).exists()
    if review:
        assert not Path("item.ts").exists()
        assert "Item.código" in prompt
    field = "código:" if mode == "strong" or (review and mode == "repair") else "código"
    if mode == "second_review" and review and "// first review" in Path(name).read_text(encoding="utf8"):
        assert "Change the assertion strategy" in prompt and "Item.código" in prompt
        field = "código:"
    if mode == "wrong_key":
        field = "codigo"
    if mode == "alias":
        field = "código:" if review else "código: Detail;"
    files[name] = """import { test } from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, existsSync} from 'node:fs';
test('T001: field', () => {
    assert.ok(existsSync("item.ts"));
    assert.ok(readFileSync("item.ts","utf8").includes("%s"));
});
""" % field
    if review and mode == "second_review" and field == "código":
        files[name] += "// first review"
    if review and mode == "limited":
        files[name] += "//" + "!" * (Path(name).read_text(encoding="utf8").count("!") + 1)
    if review and mode == "weak":
        files[name] += "// still weak"
    if mode == "sidecars":
        files.update({"tests/.write-test.tmp":"scratch", "tests/write_test.txt":"", "tests/.item-content.ts":"scratch"})
else:
    files["item.ts"] = "export interface Item {\n  // código\n  código: string;\n}\n"
    if mode == "wrong_key":
        files["item.ts"] = 'export interface Item {\n  // código\n  "codigo": string;\n}\n'
    if mode == "alias":
        files["item.ts"] = "interface Detail { value: number; }\n" + files["item.ts"].replace("string;", "Detail;")
    if mode == "product_tmp":
        files["scratch.tmp"] = "temporary"
for name, content in files.items():
    p = Path(name)
    p.parent.mkdir(exist_ok=True)
    p.write_text(content, encoding="utf8")
print(json.dumps(dict(status_proposto="alteracao_aplicada", arquivos_alterados=list(files), hipotese_ou_duvida=None)))
''', encoding="utf8")
    cfg = tmp_path / ".harness/config.yaml"
    cfg.parent.mkdir()
    cfg.write_text(f"""test_agent_cmd: '"{sys.executable}" agent.py qa "{{prompt_file}}"'
agent_cmd: '"{sys.executable}" agent.py dev "{{prompt_file}}"'
""")
    git("add", ".")
    git("commit", "-qm", "base")
    code = main(["run", "--repo", str(tmp_path), "--isolated", "--non-interactive",
                 "--no-decompose", "--speckit", "tasks.md", "--max-retries", {"second_review": "3", "limited": "20"}.get(mode, "2")])
    journal = next((tmp_path / ".harness/state").glob("*.json"))
    attempts = json.loads(journal.read_text(encoding="utf8"))["attempts"]
    success = mode in {"repair", "strong", "alias", "second_review"}
    if mode == "limited":
        assert sum(a["phase"] == "implementation" for a in attempts) == 1
        assert sum(a["phase"] == "test_first" and a["acceptance_review"] for a in attempts) == 3
        assert attempts[-1]["stage_failed"] == "weak_acceptance"
    if mode == "second_review":
        assert [a["phase"] for a in attempts] == [
            "test_first","implementation","test_first","revalidation","test_first","revalidation"
        ]
        assert attempts[3]["stage_failed"] == "weak_acceptance"
        assert attempts[3]["weak_controls"] == attempts[1]["weak_controls"] == [
            {"criterion": "objetivo", "target": "Item.código", "kind": "missing"}
        ]
        assert not attempts[5]["agent_called"] and attempts[5]["passed"]
    assert code == int(not success)
    assert ("[x]" in (tmp_path / "tasks.md").read_text(encoding="utf8")) == success
    assert (tmp_path / "item.ts").exists() == success
    if mode in {"sidecars", "product_tmp"}:
        rejection = next(a for a in attempts if a["stage_failed"] == "agent_scope")
        assert ".tmp" in rejection["error_output"]
        if mode == "sidecars":
            assert "write_test.txt" in rejection["error_output"]
            assert ".item-content.ts" in rejection["error_output"]
        return
    impl = next(a for a in attempts if a["phase"] == "implementation")
    if mode == "wrong_key":
        assert impl["stage_failed"] == "control_error"
        assert "Item.código" in impl["error_output"]
        assert impl["criteria_results"][0]["status"] == "INCONCLUSIVE"
        assert "[ ]" in (tmp_path / "tasks.md").read_text(encoding="utf8")
        return
    assert "mutation:objetivo:Item.código" in impl["validation_durations_sec"]
    if mode != "strong":
        assert impl["stage_failed"] == "weak_acceptance"
        assert impl["criteria_results"][0]["status"] == "INCONCLUSIVE"
        assert attempts[2]["acceptance_review"]
        assert attempts[-1]["phase"] == "revalidation"
        assert attempts[-1]["passed"] == success
    if mode == "alias":
        assert "equivalent:objetivo:Item.código" in impl["validation_durations_sec"]
        assert "código: Detail;" in (tmp_path / "item.ts").read_text(encoding="utf8")
    elif success:
        assert "código: string;" in (tmp_path / "item.ts").read_text(encoding="utf8")

def test_typescript_field_control_respects_boundaries_and_encoding():
    from adapters.typescript_mutations import field_mutations
    source = ("\ufeff// export interface Fake {\r\nexport interface Item {\r\n"
              "  /** código */\r\n  código: { id: number; value: string }[]; // código\r\n"
              "  nested: {\r\n    código: string;\r\n  };\r\n}\r\n"
              "export interface Other {\r\n  código: string;\r\n}\r\n").encode()
    expected = source.replace("código: { id: number; value: string }[];".encode(), b"")
    assert list(field_mutations("item.ts", source, "Item.código")) == [("Item.código", expected)]
    assert not list(field_mutations("item.ts", source, "OtherItem.código"))


def test_new_temporary_paths_preserve_existing_and_explicit_files(tmp_path):
    from types import SimpleNamespace
    from core.models import Task
    from core.candidate_controls import unexpected_artifacts

    task = Task("T01", "example", "Criar `tests/.expected` e `cache.tmp.txt`")
    verifier = SimpleNamespace(repo_path=tmp_path, git_output=lambda *args: "tracked.bak\0")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/empty.txt").touch()
    paths = ["tests/.expected", "cache.tmp", "tracked.bak", "tests/empty.txt", "tests/data/sample.txt"]
    assert unexpected_artifacts(task, verifier, "base", paths) == ["cache.tmp", "tests/empty.txt"]


def test_control_errors_are_inconclusive_not_a_killed_mutation(tmp_path):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from adapters.verifier import CheckResult
    from core.candidate_controls import check_sensitivity
    from core.loop import _Validation
    from core.models import Task, CriterionEvidence

    task = Task("T01", "Item", "Item.id", acceptance_cmd="check")
    (tmp_path / "item.ts").write_text("export interface Item {\n  id: number;\n}")
    evidence = _Validation(criteria=[CriterionEvidence("objetivo", "PASSED", "check")])
    results = iter([CheckResult(True, 0, "", 0), CheckResult(False, 2, "setup", 1)])
    runner = SimpleNamespace(run_command_in_tree=lambda *a, **kw: next(results))
    check_sensitivity(tmp_path, runner, nullcontext, task, "tree", ["item.ts"], evidence)
    assert evidence.failed_stage == "control_error" and "setup" in evidence.error
    assert evidence.criteria[0].status == "INCONCLUSIVE"


def test_registered_mutator_runs_each_criterion_in_its_own_copy(tmp_path):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from adapters.task_acceptance import register_adapter
    from adapters.verifier import CheckResult
    from core.acceptance_adapter import AcceptanceAdapter
    from core.candidate_controls import check_sensitivity
    from core.loop import _Validation
    from core.models import AcceptanceCriterion, CriterionEvidence, Task

    (tmp_path / "sample").write_bytes(b"AB")
    calls = []

    def run(command, tree, *, control=None):
        calls.append((command, control))
        code = int(command == "check A" and control is not None)
        return CheckResult(code == 0, code, "", 0.1)

    task = Task("T01", "Sample", "Sample", criteria=[
        AcceptanceCriterion(key, key, f"check {key}") for key in "AB"
    ])
    validation = _Validation(criteria=[CriterionEvidence(k, "PASSED", f"check {k}") for k in "AB"])
    adapter = AcceptanceAdapter(
        "sample", lambda request: None,
        mutations=lambda name, data, key: [(key, data.replace(key.encode(), b""))],
    )
    with register_adapter(adapter):
        check_sensitivity(tmp_path, SimpleNamespace(run_command_in_tree=run), nullcontext, task,
                          "tree", ["sample"], validation)
    assert calls == [("check A", None), ("check A", ("sample", b"B")),
                     ("check B", None), ("check B", ("sample", b"A"))]
    assert [item.status for item in validation.criteria] == ["PASSED", "INCONCLUSIVE"]
    assert validation.failed_stage == "weak_acceptance"
    assert (tmp_path / "sample").read_bytes() == b"AB"


@pytest.mark.parametrize("key", ['"código"', "'código'", "código"])
def test_exact_field_and_multiline_union(key):
    from adapters.typescript_mutations import field_mutations
    first = f'  readonly {key}?: "A" | "B";'
    second = '  tipo:\n    | "A"\n    | "B";'
    source = f'export interface Item {{\n{first} // código\n{second}\n}}\n'
    assert list(field_mutations("item.ts", source.encode(), "Item.código e Item.tipo")) == [
        ("Item.código", source.replace(first.strip(), "").encode()),
        ("Item.tipo", source.replace(second.strip(), "").encode()),
    ]


def test_missing_member_cannot_borrow_evidence_from_another_field():
    from adapters.typescript_mutations import field_mutations
    source = 'export interface Item {\n  id: number;\n  // "código": string;\n  codigo: string;\n}\n'
    result = dict(field_mutations("item.ts", source.encode(), "Item.id, Item.código"))
    assert result["Item.id"] == source.replace("id: number;", "").encode()
    assert result["Item.código"] is None


def test_interface_filename_is_not_a_required_property():
    from adapters.typescript_mutations import field_mutations
    source = b"export interface Item {\n  id: number;\n}\n"
    assert list(field_mutations("src/Item.ts", source, "Criar src/Item.ts com Item.id")) == [
        ("Item.id", source.replace(b"id: number;", b""))
    ]

@pytest.mark.parametrize("restrictive", [True, False])
def test_equivalent_and_missing_fields_use_independent_copies(tmp_path, restrictive):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from adapters.verifier import CheckResult
    from core.candidate_controls import check_sensitivity
    from core.loop import _Validation
    from core.models import Task, CriterionEvidence

    original = b"interface Detail { value: number; }\nexport interface Item {\n  part: Detail;\n}\n"
    path = tmp_path / "item.ts"
    path.write_bytes(original)
    copies = []

    def run(command, tree, *, control=None):
        body = control[1] if control else original
        copies.append(body)
        ok = b"part:" in body and (not restrictive or b"part: Detail;" in body)
        return CheckResult(ok, int(not ok), "failure", 0.1)

    task = Task("T01", "Item", "Item.part", acceptance_cmd="check")
    result = _Validation(criteria=[CriterionEvidence("objetivo", "PASSED", "check")])
    check_sensitivity(tmp_path, SimpleNamespace(run_command_in_tree=run), nullcontext,
                      task, "tree", ["item.ts"], result, generated=True)
    assert result.failed_stage == ("weak_acceptance" if restrictive else "")
    assert result.criteria[0].status == ("INCONCLUSIVE" if restrictive else "PASSED")
    assert original in copies and any(b"part:" not in c for c in copies)
    assert any(b"part:" in c and b"Detail" not in c for c in copies)
    assert path.read_bytes() == original


def test_equivalence_requires_a_free_private_name():
    from adapters.typescript_mutations import equivalent_names
    source = b"interface Detail { id: number; }\nexport interface Item {\n  part: Detail;\n}\n"
    for body, contract in [(source, "Item.part: Detail"), (b"export " + source, "Item.part"),
                           (source, "Item.other"), (source + b"type X = Detail;", "Item.part"),
                           (source, "Item.part and EvoEquivalent"), (b"\xff", "Item.part")]:
        assert not list(equivalent_names("item.ts", body, contract))
    assert not list(equivalent_names("item.txt", source, "Item.part"))


def test_nested_field_is_checked_independently():
    from adapters.typescript_mutations import field_mutations
    body = b"interface Detail {\n  id: number;\n}\nexport interface Item {\n  part: Detail;\n}\n"
    controls = dict(field_mutations("item.ts", body, "Item.part.id"))
    assert b"part:" not in controls["Item.part"]
    assert b"part:" in controls["Item.part.id"] and b"id:" not in controls["Item.part.id"]


def test_nested_control_rejects_irrelevant_aliases():
    from adapters.typescript_mutations import field_mutations, equivalent_names
    body = b"interface Detail {\n  id: number;\n  key: number;\n}\nexport interface Item {\n  part: Detail;\n}\n"
    assert dict(field_mutations("item.ts", body, "Item.part.key"))["Item.part.key"].count(b"id:") == 1
    assert not list(equivalent_names("item.ts", body, "Item.missing"))
    assert not list(equivalent_names("item.ts", body, "Item.part", "Keep Detail"))
