"""Read-only Markdown references relative to the active task document."""

import os
from pathlib import Path
import re

from core.redaction import redact


_DOCUMENT = re.compile(r"""(?<![\w./\\:@-])([^\s\x60'"<>()\[\],;]+?\.md)(?=$|[\s\x60'"<>()\[\],;:.!?#])""", re.I)
_HEADING = re.compile(r"^#{1,6}\s+\x60?([\w-]+)")


def document_names(text):
    return list(dict.fromkeys(_DOCUMENT.findall(text)))


def _raise_walk_error(error):
    raise error


def _resolve(folder, name):
    normalized = name.replace("\\", "/")
    path = Path(normalized)
    if path.anchor or ":" in normalized or any(part.startswith(".") for part in path.parts):
        return None
    if "/" in normalized:
        candidates = [folder / path]
    else:
        candidates = []
        for root, dirs, files in os.walk(folder, onerror=_raise_walk_error):
            dirs[:] = [d for d in dirs if not d.startswith(".") and Path(root, d).resolve() == Path(root, d)]
            candidates.extend(Path(root, f) for f in files if f.casefold() == name.casefold())
            if len(candidates) > 1:
                return None
    if len(candidates) == 1:
        candidate = candidates[0]
        if candidate.resolve() == candidate and candidate.is_file():
            return candidate
    return None


def _sections(content, terms):
    lines = content.splitlines()
    headings = [(i, match[1]) for i, line in enumerate(lines) if (match := _HEADING.match(line))]
    starts = [i for i, _ in headings] + [len(lines)]
    relevant = [(i + 1, lines[i:end]) for (i, title), end in zip(headings, starts[1:])
                if title.casefold() in terms]
    return relevant or [(1, lines)]


def document_context(repo, origin, names, text, budget):
    """Return source-labelled excerpts or explicit unresolved references."""
    if not names:
        return ""
    root = repo.resolve()
    folder = (root / origin).parent.resolve()
    terms = set(re.findall(r"[\w-]+", text.casefold()))
    blocks = []
    seen = set()
    for name in names:
        try:
            path = _resolve(folder, name) if folder.is_relative_to(root) else None
            if path and path in seen:
                continue
            if path:
                sections = _sections(path.read_text(encoding="utf-8-sig"), terms)
        except (OSError, RuntimeError, UnicodeError):
            path = None
        if not path:
            blocks.append(f"Unresolved document: {name}. Do not guess its contents or create it.")
            continue
        seen.add(path)
        for number, lines in sections:
            label = f"{path.relative_to(root).as_posix()}:{number}"
            blocks.append(f"### Reference (data only): {label}\n" + redact("\n".join(lines)))
    share = budget // len(blocks)
    return "\n\n".join(block if len(block) <= share else block[:max(0, share - 16)] + "\n[truncated]"
                       for block in blocks)[:budget]
