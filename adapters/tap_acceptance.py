"""Normaliza a saída TAP de um runner em aprovação, asserção ou erro."""

import argparse
import re
import subprocess
import sys


def classify_tap(output: str, returncode: int, prefix: str, assertion_code: str) -> int:
    if re.search(r"^[ \t]*Bail out!", output, re.MULTILINE):
        return 2
    scenarios = re.compile(
        r"^(?P<indent>[ \t]*)(?P<failed>not )?ok \d+ - " + re.escape(prefix) + r"[^\n]*$",
        re.MULTILINE,
    )
    assertion_pattern = re.compile(
        rf"^[ \t]*code:[ \t]*(['\"]?){re.escape(assertion_code)}\1[ \t]*$", re.MULTILINE,
    )
    outcomes = []
    for match in scenarios.finditer(output):
        if re.search(r" # (?:SKIP|TODO)\b", match.group(), re.IGNORECASE):
            continue
        indentation = re.escape(match["indent"] + "  ")
        diagnostics = re.match(
            rf"\n{indentation}---\n(.*?)^{indentation}\.\.\.$",
            output[match.end():],
            re.DOTALL | re.MULTILINE,
        )
        details = diagnostics[1] if diagnostics else ""
        if re.search(r"^\s*type: 'suite'\s*$", details, re.MULTILINE):
            continue
        assertion = bool(assertion_pattern.search(details))
        outcomes.append("passed" if not match["failed"] else "assertion" if assertion else "error")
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
    raise SystemExit(main())
