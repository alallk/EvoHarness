"""Decisões observáveis de revisão do aceite e publicação isolada."""
import json
import shutil
import subprocess
import sys

import pytest

from harness import main


@pytest.mark.skipif(not shutil.which("node"), reason="Node indisponível")
@pytest.mark.parametrize("mode", ["weak", "repair", "sidecars", "product_tmp", "strong", "wrong_key"])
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
    if mode == "wrong_key":
        field = "codigo"
    files[name] = """import { test } from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, existsSync} from 'node:fs';
test('T001: field', () => {
    assert.ok(existsSync("item.ts"));
    assert.ok(readFileSync("item.ts","utf8").includes("%s"));
});
""" % field
    if review and mode == "weak":
        files[name] += "// still weak"
    if mode == "sidecars":
        files.update({"tests/.write-test.tmp":"scratch", "tests/write_test.txt":"", "tests/.item-content.ts":"scratch"})
else:
    files["item.ts"] = "export interface Item {\n  // código\n  código: string;\n}\n"
    if mode == "wrong_key":
        files["item.ts"] = 'export interface Item {\n  // código\n  "codigo": string;\n}\n'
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
                 "--no-decompose", "--speckit", "tasks.md", "--max-retries", "2"])
    journal = next((tmp_path / ".harness/state").glob("*.json"))
    attempts = json.loads(journal.read_text(encoding="utf8"))["attempts"]
    success = mode in {"repair", "strong"}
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
    if success:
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
