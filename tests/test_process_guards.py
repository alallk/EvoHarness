"""MEL-13: falhas externas simuladas sem abrir servidor ou encerrar processos reais."""
from contextlib import nullcontext
import ctypes
import io
from queue import Empty
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from adapters import opencode, process, runner, windows_job


@pytest.mark.parametrize("scenario", ["invalid", "active", "gone"])
def test_session_cancellation_needs_confirmation(monkeypatch, scenario):
    with pytest.raises(ValueError, match="loopback"):
        opencode.OpenCodeSession("http://example.org:1234", "unused")
    session = opencode.OpenCodeSession("http://127.0.0.1:1234", "unused")
    session.id = "one"
    clock = iter([0, 1, 5])
    monkeypatch.setattr(opencode, "monotonic", lambda: next(clock))
    monkeypatch.setattr(opencode, "sleep", lambda _: None)
    active = {"invalid": [], "active": {"one": {}}, "gone": {}}[scenario]
    session.request = Mock(side_effect=[{}, {"data": active}])
    assert session.cancel() == ("confirmed" if scenario == "gone" else "unconfirmed")
    assert session.request.call_args_list[0].args[0] == "/api/session/one/interrupt"


@pytest.mark.parametrize("failure", ["missing", "bad_id"])
def test_session_start_failure_falls_back_without_environment(tmp_path, monkeypatch, failure):
    server = Mock(stdout=io.BytesIO(b'{"url":"http://127.0.0.1:1234"}\n'))
    create = Mock(return_value=server)
    if failure == "missing":
        create.side_effect = FileNotFoundError
    monkeypatch.setattr(opencode, "process_job", lambda _: nullcontext())
    monkeypatch.setattr(opencode.subprocess, "Popen", create)
    monkeypatch.setattr(opencode.OpenCodeSession, "request", lambda *args: {"data": {"id": "invalid id"}})
    command = "opencode run --standalone"
    with opencode.managed_opencode(command, command, tmp_path, 2) as invocation:
        assert invocation == (command, None, None)
    if failure == "bad_id":
        assert server.stdout.closed
        server.stdin.close.assert_called_once()


def test_server_shutdown_does_not_close_busy_reader(monkeypatch):
    server, reader = Mock(), Mock()
    server.wait.side_effect = subprocess.TimeoutExpired("serve", 1)
    reader.is_alive.return_value = True
    stop = Mock()
    monkeypatch.setattr(opencode, "_terminate_tree", stop)
    opencode._close_server(server, reader)
    stop.assert_called_once_with(server)
    server.stdout.close.assert_not_called()


def test_version_and_missing_session_database_are_optional(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: "opencode")
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=OSError("unavailable")))
    assert opencode.capabilities()["profiles"] is None
    path = tmp_path / "missing.db"
    assert opencode.session_rejections("session", path) == [] and not path.exists()


@pytest.mark.parametrize("platform,alive", [("nt", True), ("nt", False), ("posix", False)])
def test_terminate_waits_for_child_even_after_external_failure(monkeypatch, platform, alive):
    target = Mock(pid=42)
    target.poll.return_value = None if alive else 0
    kill_group = Mock(side_effect=ProcessLookupError)
    monkeypatch.setattr(process, "os", SimpleNamespace(name=platform, killpg=kill_group))
    monkeypatch.setattr(process, "signal", SimpleNamespace(SIGKILL=9))
    monkeypatch.setattr(process.subprocess, "run", Mock(side_effect=FileNotFoundError))
    process._terminate_tree(target)
    assert target.kill.call_count == int(alive)
    assert kill_group.call_count == int(platform == "posix")
    target.wait.assert_called_once_with(timeout=5)


@pytest.mark.parametrize("timeout", [False, True])
def test_shell_preserves_final_incomplete_line_without_job(tmp_path, monkeypatch, timeout):
    child = Mock(pid=42, stdout=io.BytesIO(b"first\nlast"), returncode=0)
    child.poll.return_value = None if timeout else 0
    monkeypatch.setattr(process, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(process.subprocess, "Popen", Mock(return_value=child))
    stop = Mock()
    monkeypatch.setattr(process, "_terminate_tree", stop)
    lines = []
    if timeout:
        with pytest.raises(subprocess.TimeoutExpired) as error:
            process.run_shell("demo", tmp_path, 0, lines.append)
        assert error.value.output == "first\nlast"
    else:
        result = process.run_shell("demo", tmp_path, 30, lines.append)
        assert result.stdout == "first\nlast"
    assert lines == ["first", "last"]
    stop.assert_called_once_with(child)


def test_shell_drains_multiple_batches(tmp_path, monkeypatch):
    child = Mock(stdout=io.BytesIO(), returncode=0)
    child.poll.side_effect = [None, 0]
    buffer = Mock()
    buffer.get_nowait.side_effect = [b"a"] * 1024 + [b"end", Empty()]
    monkeypatch.setattr(process, "SimpleQueue", lambda: buffer)
    monkeypatch.setattr(process, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(process.subprocess, "Popen", Mock(return_value=child))
    monkeypatch.setattr(process, "_terminate_tree", Mock())
    assert process.run_shell("demo", tmp_path, 30).stdout == "a" * 1024 + "end"


def test_windows_job_creation_failure_does_not_close_invalid_handle(monkeypatch):
    kernel = Mock()
    kernel.CreateJobObjectW.return_value = None
    monkeypatch.setattr(ctypes, "WinDLL", Mock(return_value=kernel), raising=False)
    with windows_job.process_job(Mock()) as terminate:
        assert terminate is None
    kernel.CloseHandle.assert_not_called()


def test_agent_cancellation_and_reserved_document_restore(tmp_path, monkeypatch):
    path = tmp_path / "specs/feature/spec.md"
    path.parent.mkdir(parents=True)
    path.write_text("original")
    session = Mock(id="id")
    monkeypatch.setattr(runner, "managed_opencode", lambda *args: nullcontext(("demo", None, session)))

    def run(*args, **kwargs):
        kwargs["before_cancel"]()
        path.unlink()
        path.parent.rmdir()
        return subprocess.CompletedProcess("demo", 0, "successful")

    monkeypatch.setattr(runner, "run_shell", run)
    result = runner.AgentRunner(tmp_path, "opencode run --standalone {prompt_file}").run("inspect")
    assert not result.success and result.exit_code == 2
    assert path.read_text() == "original"
    session.cancel.assert_called_once()


def test_verifier_rejects_sandbox_failure_and_invalid_mutation(tmp_path, monkeypatch):
    from adapters import verifier
    worker = verifier.Verifier(tmp_path, sandbox="bwrap")
    assert worker.run_command("  ").passed
    monkeypatch.setattr(verifier, "run_shell", Mock(return_value=subprocess.CompletedProcess(
        "check", 1, "bwrap: unavailable")))
    result = worker.run_command("check")
    assert result.environment_failure and result.exit_code == 2 and not result.functional_failure
    worker.git_output = Mock(return_value="")
    control = worker.run_command_in_tree("check", "tree", control=("../outside", b"edit"))
    assert control.test_execution_error and not control.passed
    worker.git_output.reset_mock()
    worker._stage_writable(tmp_path / "index")
    worker.git_output.assert_called_once()


def test_git_failures_do_not_report_checkpoint_success(tmp_path, monkeypatch):
    from adapters.verifier import Verifier
    worker = Verifier(tmp_path)
    monkeypatch.setattr(subprocess, "run", Mock(return_value=subprocess.CompletedProcess("git", 1, "", "failed")))
    with pytest.raises(RuntimeError, match="failed"):
        worker.git_output("status")
    assert not worker.rollback(("index", "work"))
    worker.git_output = Mock(return_value=" M file")
    assert not worker.checkpoint("checkpoint")
    worker.git_output = Mock(return_value="-\t-\timage.bin\0")
    with pytest.raises(ValueError, match="binária"):
        worker.changed_lines("a", "b")


def test_implementation_snapshot_handles_missing_and_linked_paths(tmp_path, monkeypatch):
    from adapters.verifier import Verifier
    from pathlib import Path
    import os

    monkeypatch.setattr(subprocess, "run", Mock(return_value=subprocess.CompletedProcess(
        "git", 0, "missing\0linked\0gone\0")))
    monkeypatch.setattr(Path, "is_symlink", lambda path: path.name == "linked")
    monkeypatch.setattr(Path, "is_file", lambda path: path.name == "gone")
    monkeypatch.setattr(os, "readlink", lambda path: "target")
    assert Verifier(tmp_path).implementation_snapshot() == {"linked": "link:target"}


def test_interrupt_restores_link_without_following_it(tmp_path, monkeypatch):
    from adapters import protected_paths as protected
    from pathlib import Path

    folder = tmp_path / "specs"
    folder.mkdir()
    path = folder / "document"
    path.touch()
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda p: p == path or original(p))
    monkeypatch.setattr(protected, "os", SimpleNamespace(walk=protected.os.walk, readlink=lambda _: "target"))
    restored = []
    monkeypatch.setattr(Path, "symlink_to", lambda p, dest: restored.append((p, dest)))
    with pytest.raises(KeyboardInterrupt):
        with protected.preserve_specifications(tmp_path):
            path.unlink()
            raise KeyboardInterrupt
    assert restored == [(path, "target")]
