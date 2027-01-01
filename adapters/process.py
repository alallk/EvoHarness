"""Execução de comandos shell com saída incremental e encerramento da árvore."""

from core import command_log
import codecs
import os
import signal
import subprocess
import time
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread

from adapters.windows_job import process_job


class ProcessScopeChanged(Exception):
    def __init__(self, paths: tuple[str, ...]):
        super().__init__(", ".join(paths))
        self.paths = paths
        self.output = ""


def _terminate_tree(process: subprocess.Popen) -> None:
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=5, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        if process.poll() is None:
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=5)


def run_shell(command, cwd, timeout, *args, **kwargs):
    return command_log.invoke(command, cwd, timeout, lambda: _run_shell(command, cwd, timeout, *args, **kwargs))


def _run_shell(
    command: str | list[str], cwd: Path, timeout: float, on_line: Callable[[str], None] | None = None,
    *, env: dict[str, str] | None = None, before_cancel: Callable[[], None] | None = None,
    check_scope: Callable[[], tuple[str, ...]] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Lê a saída em memória e mantém o timeout independente de pipes herdados."""
    split = command_log.current.get() is not None
    process = subprocess.Popen(
        command, cwd=cwd, shell=isinstance(command, str), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if split else subprocess.STDOUT, start_new_session=os.name != "nt", env=env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
    output = SimpleQueue()
    decoders = [codecs.getincrementaldecoder("utf-8")(errors="replace") for _ in range(2)]
    streams = [[], []]
    chunks: list[str] = []
    pending = ""

    def read_pipe(pipe, channel) -> None:
        with pipe:
            while chunk := pipe.read1(65536):
                output.put((channel, chunk) if split else chunk)

    def collect(final: bool = False) -> None:
        nonlocal pending
        data = []
        for _ in range(1024):
            try:
                channel, raw = output.get_nowait() if split else (0, output.get_nowait())
                text = decoders[channel].decode(raw)
                data.append(text)
                if split:
                    streams[channel].append(text)
                    command_log.capture(channel, text)
            except Empty:
                break
        if final:
            for decoder in decoders:
                data.append(decoder.decode(b"", final=True))
        chunk = "".join(data)
        chunks.append(chunk)
        if on_line is not None:
            *lines, pending = (pending + chunk).split("\n")
            for line in lines:
                on_line(line.rstrip("\r"))
            if final and pending:
                on_line(pending.rstrip("\r"))

    readers = [Thread(target=read_pipe, args=(pipe, i), daemon=True)
               for i, pipe in enumerate([process.stdout, process.stderr] if split else [process.stdout])]
    deadline = time.monotonic() + timeout
    next_scope_check = time.monotonic() + 1
    job = process_job(process) if os.name == "nt" else nullcontext()
    expired = None
    with job as terminate:
        try:
            for reader in readers:
                reader.start()
            while process.poll() is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                collect()
                if check_scope and time.monotonic() >= next_scope_check:
                    paths = check_scope()
                    if paths:
                        raise ProcessScopeChanged(paths)
                    next_scope_check = time.monotonic() + 1
                time.sleep(min(0.05, remaining))
        except BaseException as error:
            try:
                if before_cancel and isinstance(error, (KeyboardInterrupt, subprocess.TimeoutExpired, ProcessScopeChanged)):
                    before_cancel()
            finally:
                if terminate and terminate():
                    process.wait(timeout=5)
                else:
                    _terminate_tree(process)
            if not isinstance(error, (subprocess.TimeoutExpired, ProcessScopeChanged)):
                raise
            expired = error
        else:
            if os.name != "nt":
                _terminate_tree(process)
    for reader in readers:
        reader.join(timeout=0.5)
    collect(final=True)
    result = "".join(chunks)
    completed = subprocess.CompletedProcess(command, process.returncode, result, "")
    if split:
        (expired or completed).journal_streams = tuple("".join(parts) for parts in streams)
    if expired:
        expired.output = result
        raise expired
    return completed


class EnvironmentUnavailable(RuntimeError):
    """Dependência local ausente antes da criação do processo."""


def program_issue(command, cwd):
    """Verifica programas simples sem interpretar expansões, pipelines ou scripts."""
    import shlex
    import shutil

    if not command or any(ch in command for ch in "|&;<>$%~`"):
        return False
    try:
        tokens = shlex.split(command, posix=os.name != "nt")
    except ValueError:
        return False
    if not tokens:
        return False
    program = tokens[0].strip('"')
    if not program or "=" in program or "{" in program:
        return False
    if program.lower() in {
        "echo", "cd", "dir", "set", "exit", "call", "if", "for", "start", "type", "copy",
        "pushd", "popd", "ver", "rem", "command", "test", ":", ".", "exec", "export",
        "printf", "true", "false", "read", "shift", "return", "alias", "unset", "source",
    }:
        return False
    if Path(program).parent != Path(".") or program.startswith("."):
        return shutil.which(str(Path(cwd) / program)) is None
    path = os.environ.get("PATH", os.defpath)
    if os.name == "nt":
        path = str(cwd) + os.pathsep + path
    return shutil.which(program, path=path) is None
