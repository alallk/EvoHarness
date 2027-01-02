"""Controles de sensibilidade para contratos textuais com entradas explícitas."""
import json
import re
from pathlib import Path, PureWindowsPath

from adapters.protected_paths import PROTECTED_DIRECTORIES


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Chave JSON duplicada.")
    return obj


def _invalid_number(value):
    raise ValueError(value)


def _json_controls(name, content, description, entries):
    if not re.fullmatch(
        r"(?:Chaves JSON de|JSON keys in)\s+`[^`]+`\s*:\s*`[^`]+`(?:\s*,\s*`[^`]+`)*\s*\.?",
        description.strip(), re.IGNORECASE,
    ):
        return []
    text = content.decode("utf-8-sig").strip(" \t\r\n")
    decoder = json.JSONDecoder(object_pairs_hook=_unique_object, parse_constant=_invalid_number)
    obj = decoder.decode(text)
    if not isinstance(obj, dict) or not set(entries) <= obj.keys():
        return []
    # Conserve a grafia de números e valores aninhados, inclusive decimais longos.
    members = {}
    offset = 1
    for key in obj:
        start = text.index('"', offset)
        _, end = decoder.raw_decode(text, start)
        value = text.index(":", end) + 1
        while text[value] in " \t\r\n":
            value += 1
        _, offset = decoder.raw_decode(text, value)
        members[key] = text[start:offset]
    encoding = "utf-8-sig" if content.startswith(b"\xef\xbb\xbf") else "utf-8"
    controls = []
    for entry in [None, *entries]:
        remaining = ",".join(part for key, part in members.items() if key != entry)
        controls.append((name, ("{" + remaining + "}\n\n").encode(encoding)))
    return controls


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
            or not (path.name.endswith("ignore") or path.suffix.lower() in {".txt", ".md", ".list", ".conf", ".ini", ".json"})
            or path.resolve() != path or not path.is_file() or path.stat().st_size > 1048576):
        return []
    try:
        content = path.read_bytes()
        if path.suffix.lower() == ".json":
            return _json_controls(name, content, description, entries)
        lines = content.decode("utf-8-sig").splitlines(keepends=True)
    except (ValueError, OSError, RecursionError):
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
