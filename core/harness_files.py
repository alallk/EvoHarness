"""Arquivos temporários e retenção do histórico do EvoHarness."""

import errno
import os
import re
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


_ARCHIVE = re.compile(r"\d{8}T\d{12}Z-[0-9a-f]{32}\.json")
_TEMP_PREFIX = ".evoharness-"
_TEMP_MAX_AGE_SEC = 24 * 60 * 60


@contextmanager
def project_run_lock(repo: Path):
    """Mantém uma única execução de tarefas ativa no projeto."""
    path = repo.resolve() / ".harness/run.lock"
    if path.resolve() != path or path.is_symlink():
        raise ValueError(f"O arquivo de controle deve ficar dentro do projeto: {path}.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN):
                raise
            raise RuntimeError(f"Já existe uma execução do EvoHarness ativa em {repo}.") from exc
        yield


def write_snapshot(path: Path, contents: str | bytes) -> None:
    temporary = NamedTemporaryFile(
        mode="wb", dir=path.parent, prefix=_TEMP_PREFIX, suffix=".tmp", delete=False,
    )
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(contents.encode("utf-8") if isinstance(contents, str) else contents)
            temporary.flush()
            os.fsync(temporary.fileno())
        # No Windows, um leitor do diário pode impedir a troca por alguns milissegundos.
        for delay in (0.01, 0.02, 0.04, 0.08):
            try:
                temporary_path.replace(path)
                return
            except PermissionError:
                time.sleep(delay)
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def cleanup_candidates(directory: Path, keep_runs: int) -> list[Path]:
    if keep_runs < 0:
        raise ValueError("keep_runs deve ser zero ou maior.")
    directory = directory.parent.resolve() / directory.name
    runs = directory / "runs"
    for path in (directory, runs):
        if path.resolve() != path or path.is_symlink():
            raise ValueError(f"A limpeza requer uma pasta local do repositório: {path}.")

    archives = sorted(
        (path for path in runs.glob("*.json") if not path.is_symlink() and path.is_file() and _ARCHIVE.fullmatch(path.name)),
        reverse=True,
    )
    cutoff = time.time() - _TEMP_MAX_AGE_SEC
    temporaries = []
    for folder in (directory, runs):
        for path in folder.glob(f"{_TEMP_PREFIX}*.tmp"):
            if not path.is_symlink() and path.is_file():
                try:
                    if path.stat().st_mtime <= cutoff:
                        temporaries.append(path)
                except FileNotFoundError:
                    pass
    return archives[keep_runs:] + sorted(temporaries)
