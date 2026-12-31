"""Normaliza a saída TAP de um runner em aprovação, asserção ou erro."""

from collections import Counter
from hashlib import sha256
from urllib.parse import unquote
import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field


@dataclass
class _Subtest:
    indent: int
    name: str
    leaves: list[str] = field(default_factory=list)
    selected: list[str] = field(default_factory=list)


def case_pattern(task_id: str) -> str:
    """Aceita somente o ID exato ou um número de cenário após o ID."""
    return re.escape(task_id) + r"(-[0-9]+)?:"


def classify_tap(output: str, returncode: int, prefix: str, assertion_code: str) -> int:
    if re.search(r"^[ \t]*Bail out!", output, re.MULTILINE):
        return 2
    records = re.compile(
        r"^(?P<indent>[ \t]*)(?:# Subtest: (?P<header>[^\r\n]+)|"
        r"(?P<failed>not )?ok \d+ - (?P<name>[^\r\n]+))\r?$", re.MULTILINE,
    )
    assertion_pattern = re.compile(
        rf"^[ \t]*code:[ \t]*(['\"]?){re.escape(assertion_code)}\1[ \t]*$", re.MULTILINE,
    )
    title = re.compile(case_pattern(prefix[:-1]) if prefix.endswith(":") else re.escape(prefix))
    outcomes = []
    pending: list[_Subtest] = []
    for match in records.finditer(output):
        depth = len(match["indent"].expandtabs())
        while pending and pending[-1].indent > depth:
            pending.pop()
        if match["header"] is not None:
            if pending and pending[-1].indent == depth:
                pending.pop()
            pending.append(_Subtest(depth, match["header"]))
            continue
        name, *directive = re.split(r" # (?:SKIP|TODO)\b", match["name"], maxsplit=1, flags=re.IGNORECASE)
        frame = pending.pop() if pending and pending[-1].indent == depth else None
        if directive:
            continue
        if frame is not None and frame.name != name:
            frame = None
        indentation = re.escape(match["indent"] + "  ")
        diagnostics = re.match(
            rf"\n{indentation}---\r?\n(.*?)^{indentation}\.\.\.\r?$",
            output[match.end():],
            re.DOTALL | re.MULTILINE,
        )
        details = diagnostics[1] if diagnostics else ""
        suite = re.search(r"^[ \t]*type: 'suite'[ \t]*\r?$", details, re.MULTILINE)
        leaves = frame.leaves if frame else []
        selected = frame.selected if frame else []
        if match["failed"]:
            if not (leaves and re.search(r"^[ \t]*failureType: 'subtestsFailed'[ \t]*\r?$", details, re.MULTILINE)):
                leaf = "assertion" if not suite and assertion_pattern.search(details) else "error"
                leaves.append(leaf)
                if selected and leaf == "error":
                    selected.append(leaf)
        elif not suite and not leaves:
            leaves.append("passed")
        if title.match(name):
            selected = leaves
        if pending:
            pending[-1].leaves.extend(leaves)
            pending[-1].selected.extend(selected)
        else:
            outcomes.extend(selected)
    if returncode == 0 and outcomes and all(outcome == "passed" for outcome in outcomes):
        return 0
    if returncode == 1 and "assertion" in outcomes and "error" not in outcomes:
        return 1
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--assertion-code", required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("Informe o comando do runner após --.")
    try:
        result = subprocess.run(
            command, stdout=subprocess.PIPE, encoding="utf-8", errors="replace",
        )
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(result.stdout, end="")
    status = classify_tap(result.stdout, result.returncode, args.prefix, args.assertion_code)
    if status == 2:
        print(f"O cenário de aceite com prefixo {args.prefix} não executou corretamente.", file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())


def failure_identity(output: str) -> tuple[str, ...]:
    """Identifica cenários TAP independentemente da duração e da ordem."""
    if not re.search(r"(?m)^\s*TAP version \d+", output):
        return ()
    return tuple(sorted(re.findall(r"(?m)^[ \t]*not ok \d+ - ([^\r\n]+)", output)))


def _normalized_path(path: str) -> str:
    if path.startswith("file://"):
        path = unquote(path[7:])
    return re.sub(r"[\\/]+", "/", path).lstrip("/")


def failure_sites(output: str) -> tuple[str, ...]:
    """Use a pilha da asserção no arquivo do teste, sem valores, tempos ou caminhos locais."""
    if not re.search(r"(?m)^\s*TAP version \d+", output):
        return ()
    records = list(re.finditer(r"(?m)^[ \t]*(not )?ok \d+ - ([^\r\n]+)", output))
    sites = []
    for i, record in enumerate(records):
        if not record[1]:
            continue
        block = output[record.end():records[i + 1].start() if i + 1 < len(records) else len(output)]
        location = re.search(r"""(?m)^[ \t]*location: ['"]?(.+):\d+:\d+['"]?\s*$""", block)
        if not location or not re.search(r"""(?m)^[ \t]*code: ['"]?ERR_ASSERTION['"]?\s*$""", block):
            continue
        path = _normalized_path(location[1])
        stack = re.search(r"(?m)^[ \t]*stack: \|[-+]?\s*$", block)
        if not stack:
            continue
        for frame in block[stack.end():].splitlines():
            match = re.search(r"(?:\(|^\s*)([^()]+):(\d+):(\d+)\)?\s*$", frame)
            if match and _normalized_path(match[1].strip()) == path:
                key = (record[2], path.rsplit("/", 1)[-1], match[2], match[3])
                sites.append(sha256(repr(key).encode("utf8")).hexdigest())
                break
    return tuple(sorted(sites))


def preserves_cases(original: str, reviewed: str) -> bool:
    """Exige os mesmos nomes e multiplicidades, sem trocar um caso ativo por SKIP ou TODO."""
    if not re.search(r"(?m)^TAP version \d+", original):
        return True

    def cases(output):
        names = re.findall(r"(?m)^[ \t]*(?:not )?ok \d+ - ([^\r\n]+)", output)
        return Counter(name for name in names if not re.search(r"\s+#\s*(?:skip|todo)\b", name, re.I))

    return cases(original) <= cases(reviewed)
