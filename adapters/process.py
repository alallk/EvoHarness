"""Execução de comandos shell com saída incremental e encerramento da árvore."""

import codecs
import os
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path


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


def run_shell(
    command: str, cwd: Path, timeout: float, on_line: Callable[[str], None] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Captura a saída em arquivo para que pipes herdados não prolonguem o timeout."""
    with tempfile.TemporaryDirectory(prefix="evoharness-output-", ignore_cleanup_errors=True) as directory:
        output_path = Path(directory) / "output.log"
        with output_path.open("wb", buffering=0) as writer, output_path.open("rb") as reader:
            process = subprocess.Popen(
                command, cwd=cwd, shell=True, stdin=subprocess.DEVNULL,
                stdout=writer, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
            )
            deadline = time.monotonic() + timeout
            decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
            chunks: list[str] = []
            pending = ""

            def read_output(final: bool = False) -> None:
                nonlocal pending
                chunk = decoder.decode(reader.read(), final=final)
                chunks.append(chunk)
                if on_line is not None:
                    *lines, pending = (pending + chunk).split("\n")
                    for line in lines:
                        on_line(line.rstrip("\r"))
                    if final and pending:
                        on_line(pending.rstrip("\r"))

            try:
                if on_line is None:
                    process.wait(timeout=timeout)
                else:
                    while process.poll() is None:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise subprocess.TimeoutExpired(command, timeout)
                        read_output()
                        time.sleep(min(0.1, remaining))
            except BaseException as exc:
                _terminate_tree(process)
                if isinstance(exc, subprocess.TimeoutExpired):
                    read_output(final=True)
                    exc.output = "".join(chunks)
                raise

            read_output(final=True)
            return subprocess.CompletedProcess(command, process.returncode, "".join(chunks), "")
