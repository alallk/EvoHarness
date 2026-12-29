import json
import subprocess
import sys

import pytest

from core.context import ContextBuilder
from core.models import RunConfig, Task
from harness import main


def test_portability_guidance_only_for_tests(tmp_path):
    builder = ContextBuilder(tmp_path)
    task = Task("T001", "Read text", "Read text")
    for test_first in (True, False):
        prompt = builder.build(task, RunConfig(isolated=True), test_first=test_first)
        assert ("LF and CRLF" in prompt and "exact bytes" in prompt) == test_first


@pytest.mark.parametrize("mode", ["repair", "explicit", "budget", "weaken"])
def test_checkout_review(tmp_path, mode):
    def git(*args):
        subprocess.check_call(["git", *args], cwd=tmp_path)

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / ".gitattributes").write_text("product.txt text eol=crlf\n")
    (tmp_path / "product.txt").write_bytes(b"old\r\n")
    (tmp_path / "package.json").write_text('{"type":"module"}')
    criterion = "Publish new" + (" with LF" if mode == "explicit" else "")
    (tmp_path / "tasks.md").write_text(
        f"#### T01: Result\n- [ ] Publish result\n- Aceite [C01]: {criterion}\n")
    (tmp_path / "agent.py").write_text(f"mode={mode!r}\n" + r"""
import json, sys
from pathlib import Path
product = Path("product.txt")
if sys.argv[1] == "qa":
    path = Path("tests/T01-C01.test.js")
    path.parent.mkdir(exist_ok=True)
    expr = "data"
    if path.exists():
        assert "LF and CRLF" in Path(sys.argv[2]).read_text(encoding="utf8")
        assert product.read_text() == "old\n"
        expr = "data.replaceAll('\\r\\n','\\n')" if mode != "weaken" else "'new\\n'"
    path.write_text("import {test} from 'node:test';\nimport assert from 'node:assert/strict';\n"
                    "import {readFileSync} from 'node:fs';\n"
                    "test('T01-C01: value',()=>{\n"
                    "const data=readFileSync('product.txt','utf8');\n"
                    "assert.equal(" + expr + ",'new\\n');\n});\n")
else:
    path = product
    product.write_bytes(b"new\n")
print(json.dumps(dict(status_proposto="alteracao_aplicada", arquivos_alterados=[path.as_posix()], hipotese_ou_duvida=None)))
""")
    config = tmp_path / ".harness/config.yaml"
    config.parent.mkdir()
    config.write_text(f"""test_agent_cmd: '"{sys.executable}" agent.py qa "{{prompt_file}}"'
agent_cmd: '"{sys.executable}" agent.py dev "{{prompt_file}}"'
""")
    git("add", ".")
    git("commit", "-qm", "base")
    result = main(["run", "--repo", str(tmp_path), "--isolated", "--non-interactive",
                   "--no-decompose", "--speckit", "tasks.md", "--max-retries",
                   "1" if mode == "budget" else "2"])
    state = json.loads(next((tmp_path / ".harness/state").glob("*.json")).read_text(encoding="utf8"))
    attempts = state["attempts"]
    assert attempts[1]["stage_failed"] == "line_endings"
    assert "LF" in attempts[1]["error_output"] and "CRLF" in attempts[1]["error_output"]
    if mode == "repair":
        assert result == 0
        assert [a["phase"] for a in attempts] == ["test_first", "implementation", "test_first", "revalidation"]
        assert (tmp_path / "product.txt").read_bytes() == b"new\r\n"
    else:
        assert result != 0
        assert (tmp_path / "product.txt").read_text() == "old\n"
        assert len(attempts) == (3 if mode == "weaken" else 2)


def test_ambiguous_checkout_is_not_reviewed(tmp_path):
    from adapters.verifier import Verifier

    v = Verifier(tmp_path)
    def git(*args):
        subprocess.check_call(["git", *args], cwd=tmp_path)
    git("init", "-q")
    (tmp_path / ".gitattributes").write_text("* text eol=crlf\n")
    for name in ("one", "two"):
        (tmp_path / name).write_bytes(b"a\nb\n")
    tree = v.snapshot_tree()
    assert v.checkout_line_endings(tree, {"missing"}) is None
    assert v.checkout_line_endings(tree, {"one", "two"}) is None
    (tmp_path / "two").write_bytes(b"other\n")
    assert v.checkout_line_endings(tree, {"two"}) is None
    (tmp_path / "two").write_bytes(b"a\r\nb\r\n")
    assert v.checkout_line_endings(tree, {"one", "two"}) == ("one", b"a\nb\n", "LF")


@pytest.mark.parametrize("statuses", [(1, 0, 0), (2, 0), (1, 1), (1, 0, 1, 1), (0,)])
def test_unconfirmed_conversion(statuses):
    from contextlib import nullcontext
    from unittest.mock import Mock
    from adapters.verifier import CheckResult
    from core.candidate_controls import check_line_endings
    from core.loop import _Validation
    from core.models import AcceptanceCriterion, CriterionEvidence

    task = Task("T", "read", "read", criteria=[
        AcceptanceCriterion("manual", "other", human_review=True),
        AcceptanceCriterion("auto", "read", "check")])
    verifier = Mock()
    verifier.checkout_line_endings.return_value = ("file", b"line\r\n", "CRLF")
    verifier.run_command_in_tree.side_effect = [CheckResult(n == 0, n, "", 1) for n in statuses]
    other = CriterionEvidence("manual", "PASSED")
    validation = _Validation(criteria=[other, CriterionEvidence("auto", "PASSED")])
    assert check_line_endings(verifier, nullcontext, task, "tree", set(), validation) is None
    assert check_line_endings(verifier, nullcontext, task, "tree", {"file"}, validation) is None
    assert validation.criteria[0] == other
    assert validation.failed_stage == ("" if statuses == (0,) else "control_error")
    assert verifier.run_command_in_tree.call_count == len(statuses)


def test_incomplete_checkout_cannot_authorize_review(tmp_path, monkeypatch):
    from adapters.verifier import Verifier

    verifier = Verifier(tmp_path)
    (tmp_path / "data").write_bytes(b"value\n")
    monkeypatch.setattr(verifier, "git_output", lambda *args, **kwargs: "")
    assert verifier.checkout_line_endings("tree", {"data"}) is None


def test_review_must_preserve_scenarios_in_both_formats():
    from contextlib import nullcontext
    from unittest.mock import Mock
    from adapters.verifier import CheckResult
    from core.candidate_controls import check_line_endings
    from core.loop import _Validation
    from core.models import CriterionEvidence

    task = Task("T", "read", "read", acceptance_cmd="check")
    criterion = task.acceptance_criteria()[0]
    full = "TAP version 13\nok 1 - original\n"
    validation = _Validation(criteria=[CriterionEvidence(criterion.id, "PASSED", output=full)])
    verifier = Mock()
    verifier.run_command_in_tree.side_effect = [
        CheckResult(True, 0, full, 1), CheckResult(True, 0, "TAP version 13\nok 1 - changed\n", 1)]
    assert check_line_endings(verifier, nullcontext, task, "tree", {"file"}, validation,
                              reviewed=("file", b"line\n", "LF")) is None
    assert validation.failed_stage == "control_error"
    assert validation.criteria[0].status == "INCONCLUSIVE"
