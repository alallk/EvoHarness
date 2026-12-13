"""Controles de sensibilidade para contratos textuais com entradas explícitas."""
import re
from pathlib import Path, PureWindowsPath

from adapters.protected_paths import PROTECTED_DIRECTORIES


def entry_controls(repo: Path, description: str) -> list[tuple[str, bytes]]:
    """Retira uma entrada por cópia, preservando as demais linhas e a codificação."""
    terms = list(dict.fromkeys(re.findall(r"`([^`\r\n]+)`", description)))
    if not 2 <= len(terms) <= 9:
        return []
    name, *entries = terms
    path = repo / name
    if (PureWindowsPath(name).drive or PureWindowsPath(name).root or "\\" in name
            or any(p.casefold() in (*PROTECTED_DIRECTORIES, ".git", ".harness", "tests", "..")
                   for p in Path(name).parts)
            or not (path.name.endswith("ignore") or path.suffix.lower() in {".txt", ".md", ".list", ".conf", ".ini"})
            or path.resolve() != path or not path.is_file() or path.stat().st_size > 1048576):
        return []
    try:
        content = path.read_bytes()
        lines = content.decode("utf-8-sig").splitlines(keepends=True)
    except (UnicodeError, OSError):
        return []
    encoding = "utf-8-sig" if content.startswith(b"\xef\xbb\xbf") else "utf-8"
    # A primeira cópia conserva as entradas e detecta comparações literais do arquivo inteiro.
    newline = b"\r\n" if b"\r\n" in content else b"\n"
    controls = [(name, content + (newline if content.endswith(b"\n") else newline * 2))]
    for entry in entries:
        remaining = [line for line in lines if line.strip() != entry]
        if not entry.strip() or len(lines) == len(remaining):
            return []
        controls.append((name, "".join(remaining).encode(encoding)))
    return controls
