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
    yield from _fields(text, masked, description, _INTERFACE, nested=True)


def _fields(text, masked, description, pattern, *, nested):
    for interface in pattern.finditer(masked):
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
                if nested:
                    label = f"{owner}.{field[2]}"
                    children = sorted(set(re.findall(r"(?<![\w$])" + re.escape(label) + r"\.([\w$]+)", description)))
                    direct = re.search(r":\s*([A-Z]\w*)(?:\[\])?\s*;", code)
                    if children and direct:
                        target = direct[1]
                        pattern = re.compile(r"(?m)^(?:export\s+)?interface\s+(" + target + r")\s*\{")
                        child_contract = " ".join(f"{target}.{key}" for key in children)
                        for key, data in _fields(text, masked, child_contract, pattern, nested=False):
                            yield label + "." + key.split(".")[1], data
            depth += line.count("{") - line.count("}")
            if depth <= 0:
                break
            offset = end
            line = following
        for missing in sorted(required):
            yield f"{owner}.{missing}", None


def equivalent_names(name: str, source: bytes, description: str, contract: str = ""):
    """Renomeia uma interface privada com um único uso direto no campo exigido."""
    if not name.endswith(".ts"):
        return
    text = source.decode("utf8", errors="replace")
    reserved = description + " " + contract
    if "\ufffd" in text or "EvoEquivalent" in text + reserved:
        return
    masked = _LITERAL.sub(_mask, text)
    for match in re.finditer(r"(?m)^interface[ \t]+([A-Z]\w*)[ \t]*\{", masked):
        alias = match[1]
        token = re.compile(r"(?<![\w$])" + alias + r"(?![\w$])")
        if token.search(reserved) or len(token.findall(text)) != 2:
            continue
        for label, without in field_mutations(name, source, description):
            if without is not None and len(token.findall(without.decode())) == 1 and re.search(
                r"(?m)^\s*(?:readonly\s+)?" + re.escape(label.split(".")[1]) +
                r"\??\s*:\s*" + alias + r"(?:\[\])?\s*;", masked
            ):
                yield label, token.sub("EvoEquivalent", text).encode()
