"""MEL-21.2 — seleção do teste de aceite sem executar comandos na descoberta."""
from unittest.mock import Mock

import pytest

from core.loop import OrchestratorLoop, RunConfig, Task


@pytest.mark.parametrize("paths,adapter,fragment", [
    (None, "python-script", "python_acceptance.py"),
    ({"tests/T01.test.js", "tests/test_t01.py"}, "node-tap", "tap_acceptance.py"),
    ({"tests/test_t01.py", "tests/acceptance/T01.ts"}, "pytest", "-m pytest"),
    ({"tests/acceptance/T01.ts"}, "typescript", "--noEmit"),
])
def test_mixed_project_preserves_discovery_order(tmp_path, paths, adapter, fragment):
    from adapters.task_acceptance import select_acceptance

    for name in ("tests/acceptance/T01.py", "tests/test_t01.py", "tests/T01.test.js",
                 "tests/acceptance/T01.ts", "node_modules/typescript/bin/tsc"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("'T01: case'")
    selection = select_acceptance(tmp_path, "T01", paths=paths, trace_assertions=True)
    assert selection.adapter == adapter
    assert fragment in selection.command
    assert not selection.reason


def test_explicit_command_bypasses_discovery_and_keeps_permissions(tmp_path):
    from adapters.task_acceptance import select_acceptance

    probe = Mock(side_effect=AssertionError("unexpected discovery"))
    selected = select_acceptance(tmp_path, "T01", explicit="custom verify", adapters=[probe])
    assert (selected.command, selected.adapter) == ("custom verify", None)
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True))
    assert loop._discover_acceptance("T01", explicit=selected.command) == "custom verify"
    task = Task("T01", "test", "test", acceptance_cmd=selected.command, auto_acceptance=True)
    check = loop._run_validation_stages(task, preflight=True)
    assert not check.passed and "allowed_commands" in check.error
    assert not loop.verifier.permits_command(selected.command)


def test_missing_compiler_does_not_substitute_regression(tmp_path):
    from adapters.task_acceptance import select_acceptance

    path = tmp_path / "tests/acceptance/T01.ts"
    path.parent.mkdir(parents=True)
    path.touch()
    selected = select_acceptance(tmp_path, "T01")
    assert not selected.command and "tsc" in selected.reason
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True, verify_suite="regression"))
    assert loop._discover_acceptance("T01") == ""
    ok, _, _, reason, outcome = loop._confirm_red(Task("T01", "test", "test", auto_acceptance=True))
    assert (ok, reason, outcome) == (False, "discovery", None)


def test_registry_short_circuits_and_rejects_invalid_ids(tmp_path):
    from adapters.task_acceptance import select_acceptance
    from core.acceptance_adapter import AcceptanceAdapter

    first = AcceptanceAdapter("example", lambda request: "verify " + request.task_id)
    unexpected = Mock(side_effect=AssertionError("unexpected discovery"))
    selected = select_acceptance(tmp_path, "T01", adapters=[first, unexpected])
    assert (selected.adapter, selected.command) == ("example", "verify T01")
    assert not select_acceptance(tmp_path, "../T01", adapters=[unexpected]).command
    assert not select_acceptance(tmp_path, "T01", adapters=[]).command


def test_recognized_but_unavailable_runner_blocks_fallback(tmp_path):
    from adapters.task_acceptance import select_acceptance
    from core.acceptance_adapter import AcceptanceAdapter, Unavailable

    blocked = AcceptanceAdapter("offline", lambda request: Unavailable("runner missing"))
    fallback = AcceptanceAdapter("fallback", lambda request: "generic check")
    selected = select_acceptance(tmp_path, "T01", adapters=[blocked, fallback])
    assert (selected.command, selected.reason) == ("", "runner missing")


def test_empty_scope_does_not_match_existing_test(tmp_path):
    from adapters.task_acceptance import select_acceptance

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_t01.py").touch()
    assert not select_acceptance(tmp_path, "T01", paths=set()).command
