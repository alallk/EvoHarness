"""Mutações de campos explícitos em interfaces TypeScript exportadas."""
import re

# Mascarar comentários e strings mantém os offsets do código original.
_LITERAL = re.compile(r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`""", re.S)
_INTERFACE = re.compile(r"\bexport\s+interface\s+([\w$]+)\s*\{")
_MEMBER = re.compile(r"^[ \t]*(?:readonly\s+)?([\w$]+)\??\s*:\s*(?:[^;{}]|\{[^{}]*\})+;[ \t]*$")


def field_mutations(name: str, source: bytes, description: str):
    """Retira apenas uma propriedade completa de primeiro nível por vez."""
    if not name.endswith(".ts") or "." not in description:
        return
    try:
        text = source.decode("utf8")
    except UnicodeError:
        return
    masked = _LITERAL.sub(lambda m: re.sub(r"[^\r\n]", " ", m[0]), text)
    for interface in _INTERFACE.finditer(masked):
        owner = interface[1]
        required = set(re.findall(r"(?<![\w$])" + re.escape(owner) + r"\.([\w$]+)", description))
        if not required:
            continue
        depth = 1
        offset = interface.end()
        for line in masked[offset:].splitlines(keepends=True):
            end = offset + len(line)
            code = line.rstrip("\r\n")
            field = _MEMBER.fullmatch(code) if depth == 1 else None
            if field and field[1] in required:
                # Preserva inclusive comentários adjacentes à declaração.
                start = offset + len(code) - len(code.lstrip())
                stop = offset + len(code.rstrip())
                yield f"{owner}.{field[1]}", (text[:start] + text[stop:]).encode("utf8")
            depth += line.count("{") - line.count("}")
            if depth <= 0:
                break
            offset = end
