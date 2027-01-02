"""MEL-13: falhas de ambiente, limites de leitores e evidência nativa."""
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from adapters import acceptance_terminal_failure as terminal
from adapters import node_runner, python_acceptance, python_runner, sandbox, task_acceptance
from adapters import validation_defaults as defaults
from adapters.document_context import _raise_walk_error
from adapters.entry_controls import entry_controls
from adapters.typescript_evidence import missing_type
from adapters.typescript_mutations import field_mutations
from core.acceptance_adapter import AcceptanceAdapter


@pytest.mark.parametrize("source,expected", [
    ("x = 1\nassert x == 1", True), ("assert broken =", False),
    ("import item\nassert item.value", False),
])
def test_disconnected_python_test_detection(tmp_path, source, expected):
    path = tmp_path / "item.py"
    path.write_text(source)
    assert terminal.disconnected_test(tmp_path, {path.name}) is expected


def test_disconnection_requires_one_supported_local_test(tmp_path):
    (tmp_path / "item.txt").write_text("assert value")
    for paths in ({"a", "b"}, {"missing.py"}, {"item.txt"}):
        assert not terminal.disconnected_test(tmp_path, paths)
    js = "}\ntest('T01: x', () => {\n if (bad)\n assert.fail('bad');\n});"
    assert terminal._js_terminal_failure_lines(js) == []


def test_invalid_entry_controls_are_not_used_as_evidence(tmp_path):
    path = tmp_path / "value.txt"
    for source in (b"\xff", b"absent"):
        path.write_bytes(source)
        assert entry_controls(tmp_path, "\x60value.txt\x60 \x60required\x60") == []
    assert entry_controls(tmp_path, "\x60../value.txt\x60 \x60required\x60") == []


def test_adapter_fallback_and_registration(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="inválido"):
        with task_acceptance.register_adapter(AcceptanceAdapter(" bad ", lambda request: None)):
            pytest.fail("invalid adapter")
    monkeypatch.setattr(task_acceptance, "registered_adapters", lambda: ())
    assert task_acceptance.discovery_hint(tmp_path, "T01", {"item"}) == "Git: item"
    assert task_acceptance.test_authoring_instructions(tmp_path, "T01") == ""
    with pytest.raises(PermissionError, match="denied"):
        _raise_walk_error(PermissionError("denied"))


def test_node_test_must_reference_project_and_task(tmp_path):
    name = "tests/ref.test.js"
    assert node_runner.node_reference_locations(tmp_path, name, {}) == []
    files = {name: ["import thing from '../../outside.js'", "thing.calculate()"]}
    assert node_runner.node_reference_locations(tmp_path, name, files) == []
    assert not node_runner.assertion(name, "test('T02: y', () => {});", "T01")


def test_python_native_assertion_and_syntax_classification(tmp_path, monkeypatch):
    assert python_runner.python_test_execution_failed("python test.py", "SyntaxError: bad")
    assert "tests/test_t01_c01.py" in python_runner.pytest_instructions(tmp_path, "T01-C01")
    assert python_acceptance.python_assertion_lines("case.assertEqual(value, 3)") == {1}
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(sys, "argv", sys.argv.copy())
    path = tmp_path / "check.py"
    trace = sys.gettrace()
    try:
        path.write_text("value=1\nassert value == 2")
        assert python_acceptance.main(path) == 1
        path.write_text("raise SystemExit(0)")
        with pytest.raises(SystemExit) as captured:
            python_acceptance.main(path)
        assert captured.value.code == 0
    finally:
        sys.settrace(trace)


@pytest.mark.parametrize("content", [None, b"", b"not an import", b"\xff"])
def test_tsc_error_without_corresponding_import_is_not_proof(tmp_path, content):
    if content is not None:
        (tmp_path / "test.ts").write_bytes(content)
    assert missing_type(tmp_path, "test.ts(1,2): error TS2305: missing", [], {"test.ts"}) is None


def test_field_control_with_unsupported_or_unfinished_source():
    assert not list(field_mutations("x.ts", b"\xff", "Item.id"))
    incomplete = b'export interface Item {\n  id: "two words";\n'
    controls = dict(field_mutations("x.ts", incomplete, "Item.id, Item.value"))
    assert controls == {"Item.id": b"export interface Item {\n  \n", "Item.value": None}


def test_command_defaults_are_platform_specific(tmp_path, monkeypatch):
    monkeypatch.setattr(defaults, "os", SimpleNamespace(name="nt"))
    with pytest.raises(ValueError, match="verify-suite"):
        defaults._quote("unsafe%folder")
    assert defaults._node_script(tmp_path / "missing") is None
    assert defaults._java_wrapper(set(), "mvnw", "mvn") == "mvn"
    monkeypatch.setattr(defaults, "os", SimpleNamespace(name="posix"))
    assert defaults._with_directory("run", Path("a b")) == "cd 'a b' && run"


def test_sandbox_acceptance_does_not_mount_agent_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(sandbox.shutil, "which", lambda _: "/bin/bwrap")
    args = sandbox.sandbox_command(sandbox.sandbox_launcher(), tmp_path, "check")
    assert args[0] == "/bin/bwrap" and "--ro-bind" not in args
    assert "--clearenv" in args and "--unshare-all" in args


@pytest.mark.parametrize("headers", [
    "    # Subtest: deeper\n", "# Subtest: earlier\n# Subtest: replacement\n",
    "# Subtest: unrelated\n",
])
def test_tap_replaces_incomplete_subtest_headers(headers):
    from adapters.tap_acceptance import classify_tap
    assert classify_tap(headers + "ok 1 - T01: result\n", 0, "T01:", "ERR") == 0


def test_tap_parent_execution_error_overrides_child_assertion():
    from adapters.tap_acceptance import classify_tap, preserves_cases
    text = ("# Subtest: group\n    not ok 1 - T01: result\n      ---\n"
            "      code: ERR\n      ...\nnot ok 1 - group\n")
    assert classify_tap(text, 1, "T01:", "ERR") == 2
    assert preserves_cases("plain text", "different output")


def test_tap_requires_executable(monkeypatch, tmp_path):
    from adapters import tap_acceptance
    cli = ["tap", "--prefix", "T01:", "--assertion-code", "ERR"]
    monkeypatch.setattr(sys, "argv", cli)
    with pytest.raises(SystemExit) as error:
        tap_acceptance.main()
    assert error.value.code == 2
    monkeypatch.setattr(sys, "argv", [*cli, "--", str(tmp_path / "missing-runner")])
    assert tap_acceptance.main() == 2


def test_trace_only_counts_assertion_events_from_selected_source(tmp_path, monkeypatch):
    target = tmp_path / "check.py"
    target.write_text("assert answer == 1")
    callbacks = []
    runtime = SimpleNamespace(path=[], argv=[], settrace=callbacks.append)
    monkeypatch.setattr(python_acceptance, "sys", runtime)

    def execute(filename, run_name):
        trace, = callbacks
        frame = SimpleNamespace(f_code=SimpleNamespace(co_filename="another.py"), f_lineno=1)
        data = (AssertionError, AssertionError("failure"), None)
        assert trace(frame, "exception", data) is None
        frame.f_code.co_filename = filename
        assert trace(frame, "line", None) is trace
        assert trace(frame, "exception", data) is trace
        raise data[1]

    monkeypatch.setattr(python_acceptance.runpy, "run_path", execute)
    assert python_acceptance.main(target) == 1
    assert callbacks[-1] is None


@pytest.mark.parametrize("body", [
    "assert.ok(true);", "assert.equal(1, 1);", "assert.equal(actual, actual);",
    "// assert.ok(value);", "const s = 'assert.ok(value)';",
])
def test_compact_test_ignores_fake_assertions(body):
    source = "test('T01: sample', () => { " + body + " });"
    assert not node_runner.assertion("tests/T01.test.js", source, "T01")


def test_compact_assertion_stays_in_the_selected_case():
    source = "test('T01: one', () => {}); test('T02: two', () => { assert.ok(value); });"
    assert not node_runner.assertion("tests/T01.test.js", source, "T01")


@pytest.mark.parametrize("text", ['{"a":1,"a":2}', '{"a":NaN}', '{"nested":{"a":1}}', '["a"]', '{"a":1,}'])
def test_json_controls_reject_ambiguous_inputs(tmp_path, text):
    (tmp_path / "values.json").write_text(text)
    assert not entry_controls(tmp_path, "Chaves JSON de `values.json`: `a`")


def test_json_controls_require_explicit_contract_and_preserve_other_values(tmp_path):
    import json
    content = b'{"a":1, "b":null, "remaining":1.0000000000000000001}'
    (tmp_path / "values.json").write_bytes(content)
    assert not entry_controls(tmp_path, "Change `values.json` to enable `a`")
    controls = entry_controls(tmp_path, "JSON keys in `values.json`: `a`, `b`")
    assert [set(json.loads(raw)) for _, raw in controls] == [
        {"a", "b", "remaining"}, {"b", "remaining"}, {"a", "remaining"}]
    assert all(b"1.0000000000000000001" in raw for _, raw in controls)
    assert controls[0][1].replace(b'"a":1,', b"") == controls[1][1]
