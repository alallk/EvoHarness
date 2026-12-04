"""Perfil Linux offline para os processos do agente e de aceite."""

import shutil
import sys
from pathlib import Path


def sandbox_launcher() -> str:
    executable = shutil.which("bwrap") if sys.platform.startswith("linux") else None
    if executable is None:
        raise ValueError("O perfil sandbox requer Linux com Bubblewrap disponível no PATH.")
    return executable


def sandbox_command(executable: str, workspace: Path, command: str, prompt: Path | None = None) -> list[str]:
    root = str(workspace.resolve())
    arguments = [executable, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
    for path in ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc/ld.so.cache"):
        arguments.extend(("--ro-bind-try", path, path))
    arguments.extend((
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
        "--bind", root, root, "--chdir", root,
        "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
        "--setenv", "HOME", "/tmp",
    ))
    if prompt is not None:
        arguments.extend(("--ro-bind", str(prompt), str(prompt)))
    return [*arguments, "--", "/bin/sh", "-c", command]
