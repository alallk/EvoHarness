"""Janelas de linhas estáveis para o contexto opcional do agente."""
from hashlib import sha256
from pathlib import Path
import re

from core.redaction import redact


def allowed_file(name):
    path = Path(name)
    return (not path.is_absolute() and not path.drive and ".." not in path.parts
            and not any(part.lower().startswith((".env", ".git", ".ssh", ".harness", ".aws", ".npmrc", ".netrc"))
                        or re.search(r"(?i)secret|password|credential|private.key|id_(rsa|ed25519)|token", part)
                        for part in path.parts)
            and path.suffix.lower() not in {".pem", ".key", ".p12", ".pfx", ".jks"}
            and not re.search(r"[\x00-\x1f:]", name))


def windows(root, files, hint, budget):
    root = root.resolve()
    hint = hint.replace("\\", "/")
    targets = []
    for name in sorted(set(Path(f).as_posix() for f in files)):
        if not allowed_file(name):
            continue
        refs = re.findall(re.escape(name) + r"(?::|#L)([1-9][0-9]{0,7})", hint)
        for number in sorted(set(map(int, refs))) or [0]:
            targets.append((not number, name, number))
    parts = []
    for _, name, number in sorted(targets):
        if budget < 30:
            break
        file = root / name
        try:
            if not file.resolve().is_relative_to(root) or file.is_symlink():
                continue
            if not file.exists():
                part = f"### {name} [new file]\n"
            elif file.is_file():
                center = number or 1
                lines = []
                with file.open(encoding="utf8", errors="replace") as source:
                    for i, line in enumerate(source,1):
                        if i > center+4:
                            break
                        if i >= center-4:
                            text = redact(line.rstrip("\r\n")).replace("```", "` ` `")
                            digest = sha256(text.encode()).hexdigest()[:8]
                            lines.append((i, f"{i}:{digest} {text[:320]}\n"))
                if not lines:
                    continue
                prefix = f"### {name} [data]\n```\n"
                selected = []
                left = budget - len(prefix) - 4
                for i,text in sorted(lines,key=lambda row:abs(row[0]-center)):
                    if len(text)>left:
                        break
                    selected.append((i,text))
                    left -= len(text)
                if not selected:
                    continue
                part = prefix + "".join(text for _,text in sorted(selected)) + "```\n"
            else:
                continue
        except (OSError, RuntimeError):
            continue
        if len(part)<=budget:
            parts.append(part)
            budget -= len(part)
    return "".join(parts)
