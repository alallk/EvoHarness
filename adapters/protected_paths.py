"""Preserva documentos de especificação durante comandos externos."""

import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from stat import S_IMODE


PROTECTED_DIRECTORIES = ("specs", ".specs", ".specify")
WRITABLE_PATHSPEC = (
    ".",
    *(f":(exclude,glob,icase)**/{name}{suffix}" for name in PROTECTED_DIRECTORIES for suffix in ("", "/**")),
)


class ProtectedPathError(RuntimeError):
    pass


@dataclass(frozen=True)
class _Entry:
    kind: str
    contents: bytes | str | None = None
    mode: int | None = None
    modified_ns: int | None = None


def _snapshot(repo: Path) -> dict[Path, _Entry]:
    entries = {}
    rules_path = Path(".harness/learned-rules.json")
    ignored = {".git", ".venv", "node_modules", "vendor", "dist", "build", "target"}
    protected_names = set(PROTECTED_DIRECTORIES)
    for root, dirs, files in os.walk(repo):
        base = Path(root)
        relative = base.relative_to(repo)
        protected = rules_path in (relative, *relative.parents) or any(
            part.casefold() in protected_names for part in relative.parts
        )
        if protected:
            entries[relative] = _Entry("directory", mode=S_IMODE(base.stat().st_mode))
        elif relative == rules_path.parent:
            dirs[:] = [name for name in dirs if name == rules_path.name]
            files = [name for name in files if name == rules_path.name]
        else:
            dirs[:] = [name for name in dirs if name.casefold() not in ignored]
        for name in (*dirs, *files):
            path = base / name
            if not protected and relative / name != rules_path and name.casefold() not in protected_names:
                continue
            if path.is_symlink():
                entries[path.relative_to(repo)] = _Entry("link", os.readlink(path))
            elif path.is_file():
                metadata = path.stat()
                entries[path.relative_to(repo)] = _Entry(
                    "file", path.read_bytes(), S_IMODE(metadata.st_mode), metadata.st_mtime_ns,
                )
    return entries


@contextmanager
def preserve_specifications(repo: Path):
    """Rejeita alterações detectadas após um comando e restaura os documentos."""
    before = _snapshot(repo)
    interrupted = False
    try:
        yield
    except KeyboardInterrupt:
        interrupted = True
        raise
    finally:
        after = _snapshot(repo)
        changed = [path for path in before.keys() | after.keys() if before.get(path) != after.get(path)]
        if changed:
            for path in sorted(changed, key=lambda item: len(item.parts), reverse=True):
                current = after.get(path)
                original = before.get(path)
                if current is None or original is not None and current.kind == original.kind == "directory":
                    continue
                target = repo / path
                if current.kind == "directory":
                    target.rmdir()
                else:
                    target.unlink()
            for path in sorted(changed, key=lambda item: len(item.parts)):
                original = before.get(path)
                if original is None:
                    continue
                target = repo / path
                if original.kind == "directory":
                    target.mkdir(parents=True, exist_ok=True)
                elif original.kind == "link":
                    target.symlink_to(original.contents)
                else:
                    target.write_bytes(original.contents)
                    # A captura de arquivo regular inclui sempre o horário original.
                    os.utime(target, ns=(target.stat().st_atime_ns, original.modified_ns))
            for path in sorted(changed, key=lambda item: len(item.parts), reverse=True):
                original = before.get(path)
                if original is not None and original.mode is not None:
                    (repo / path).chmod(original.mode)
        if changed and not interrupted:
            names = ", ".join(sorted(path.as_posix() for path in changed))
            raise ProtectedPathError(f"Alteração em pasta de especificação protegida ou estado reservado foi desfeita: {names}.")
