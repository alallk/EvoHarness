"""Mutações de campos explícitos em interfaces TypeScript exportadas."""
import re

# Mascarar comentários e strings mantém os offsets do código original.
_LITERAL = re.compile(r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`""", re.S)
_INTERFACE = re.compile(r"\bexport\s+interface\s+([\w$]+)\s*\{")
_MEMBER = re.compile(r"""^[ \t]*(?:readonly\s+)?(["']?)([\w$]+)\1\??\s*:(?:[^;{}]|\{[^{}]*\})+;[ \t]*$""")


def _mask(match):
    literal = match[0]
    if literal.startswith("/"):
        return re.sub(r"[^\r\n]", " ", literal)
    # Uma chave simples entre aspas não contém delimitadores estruturais.
    if re.fullmatch(r"""["'][\w$]+["']""", literal):
        return literal
    return re.sub(r"[^\r\n]", "~", literal)


def field_mutations(name: str, source: bytes, description: str):
    """Retira uma propriedade por vez. None indica campo exigido sem controle seguro."""
    if not name.endswith(".ts") or "." not in description:
        return
    try:
        text = source.decode("utf8")
    except UnicodeError:
        return
    masked = _LITERAL.sub(_mask, text)
    # O caminho src/Item.ts pode conter o próprio nome da interface.
    filename = name.replace("\\", "/").rsplit("/", 1)[-1]
    description = re.sub(r"(?<![\w$])" + re.escape(filename) + r"(?![\w$])", " ", description)
    for interface in _INTERFACE.finditer(masked):
        owner = interface[1]
        required = set(re.findall(r"(?<![\w$])" + re.escape(owner) + r"\.([\w$]+)", description))
        if not required:
            continue
        depth = 1
        offset = interface.end()
        lines = iter(masked[offset:].splitlines(keepends=True))
        line = next(lines, "")
        while line:
            following = next(lines, "")
            if depth == 1 and line.rstrip().endswith(":"):
                while following.lstrip().startswith("|"):
                    line += following
                    following = next(lines, "")
            end = offset + len(line)
            code = line.rstrip("\r\n")
            field = _MEMBER.fullmatch(code) if depth == 1 else None
            if field and field[2] in required:
                # Preserva inclusive comentários adjacentes à declaração.
                start = offset + len(code) - len(code.lstrip())
                stop = offset + len(code.rstrip())
                required.remove(field[2])
                yield f"{owner}.{field[2]}", (text[:start] + text[stop:]).encode("utf8")
            depth += line.count("{") - line.count("}")
            if depth <= 0:
                break
            offset = end
            line = following
        for missing in sorted(required):
            yield f"{owner}.{missing}", None
