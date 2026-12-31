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
    process = subprocess.Popen(
        command, cwd=cwd, shell=isinstance(command, str), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, start_new_session=os.name != "nt", env=env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
    output = SimpleQueue()
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    chunks: list[str] = []
    pending = ""

    def read_pipe() -> None:
        with process.stdout as pipe:
            while chunk := pipe.read1(65536):
                output.put(chunk)

    def collect(final: bool = False) -> None:
        nonlocal pending
        data = []
        for _ in range(1024):
            try:
                data.append(output.get_nowait())
            except Empty:
                break
        chunk = decoder.decode(b"".join(data), final=final)
        chunks.append(chunk)
        if on_line is not None:
            *lines, pending = (pending + chunk).split("\n")
            for line in lines:
                on_line(line.rstrip("\r"))
            if final and pending:
                on_line(pending.rstrip("\r"))

    reader = Thread(target=read_pipe, daemon=True)
    deadline = time.monotonic() + timeout
    next_scope_check = time.monotonic() + 1
    job = process_job(process) if os.name == "nt" else nullcontext()
    expired = None
    with job as terminate:
        try:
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
    reader.join(timeout=0.5)
    collect(final=True)
    result = "".join(chunks)
    if expired:
        expired.output = result
        raise expired
    return subprocess.CompletedProcess(command, process.returncode, result, "")
