"""Referências e instruções para o runner nativo do Node.js."""
from collections import Counter
from pathlib import Path
import re

from adapters.tap_acceptance import case_pattern, failure_identity, failure_sites, preserves_cases
from adapters.tap_runner import tap_command
from adapters.validation_defaults import _quote
from core.acceptance_adapter import AcceptanceAdapter, AcceptanceReference, AcceptanceRequest


def suite_diagnostics(output: str) -> tuple[str, ...]:
    """Nomes da lista final de falhas do repórter spec, sem as durações."""
    summary = output.rpartition("✖ failing tests:")[2]
    if summary == output:
        return ()
    return tuple(sorted(re.findall(r"(?m)^✖ (.+?) \(\d+(?:\.\d+)?ms\)\s*$", summary)))


def supports(repo: Path) -> bool:
    return (repo / "package.json").is_file()


def reference(repo: Path, task_id: str) -> AcceptanceReference | None:
    path = node_reference_test(repo, task_id) if supports(repo) else None
    return AcceptanceReference(path.relative_to(repo).as_posix(), node_reference_locations) if path else None


def node_reference_test(repo: Path, task_id: str) -> Path | None:
    """Return the existing Node test associated with this task identifier."""
    parent = re.match(r"T-?\d+", task_id)
    reference = repo / "tests" / f"{parent[0]}.test.js" if parent else None
    return reference if reference and reference.is_file() else None


def node_reference_locations(repo: Path, reference: str, files: dict[str, list[str]]) -> list[tuple[str, int]]:
    """Find methods exercised by a reference test in its relative imports."""
    lines = files.get(reference, [])
    if not lines:
        return []
    calls = Counter(re.findall(r"\.([A-Za-z_$][\w$]*)\s*\(", "\n".join(lines)))
    ranked = []
    for index, line in enumerate(lines):
        match = re.search(r"(?:\bfrom\s+|\brequire\(\s*)['\"](\.{1,2}/[^'\"]+)['\"]", line)
        if not match:
            continue
        target = (repo / Path(reference).parent / match[1]).resolve()
        if not target.is_relative_to(repo):
            continue
        name = target.relative_to(repo).as_posix()
        for source_index, source in enumerate(files.get(name, [])):
            method = re.match(r"^\s*(?:(?:async|static)\s+)*([A-Za-z_$][\w$]*)\([^)]*\)\s*\{", source)
            if method and calls[method[1]] and method[1] not in {"if", "for", "while", "switch", "catch"}:
                ranked.append((-calls[method[1]], name, source_index, index))
    if not ranked:
        return []
    ordered = sorted(ranked)
    locations = list(dict.fromkeys((name, line) for _, name, line, _ in ordered))
    return [(reference, ordered[0][3]), *locations[:3]]


def instructions(repo: Path, task_id: str) -> str:
    tests = repo / "tests"
    reference = node_reference_test(repo, task_id) or next(iter(sorted(tests.glob("*.test.js"))), None)
    local_style = (
        f" Read {reference.relative_to(repo).as_posix()} for runner conventions only."
        if reference else ""
    )
    return (
        f'Use node:test in tests/{task_id}.test.js and start the title with "{task_id}: ". '
        f'EvoHarness will run node --test --test-reporter=tap --test-name-pattern "^{task_id}:" '
        f"tests/{task_id}.test.js. "
        "Use relative paths and node:assert/strict inside each named test. Do not use throw new Error as an assertion."
        + local_style
    )


def node_test_target_is_missing(command: str, output: str) -> bool:
    """Recognize Node's missing test target diagnostic before any tests run."""
    return bool(
        re.search(r"\bnode(?:\.exe)?\b", command, re.IGNORECASE)
        and re.search(r"(?:^|\s)--test(?:\s|$)", command)
        and re.search(r"^Could not find ['\"][^\r\n]+['\"]\s*$", output, re.MULTILINE)
    )


def _node_tap(request: AcceptanceRequest) -> str | None:
    task_id = request.task_id
    repo = request.repo
    tests = repo / "tests"
    label = re.compile(r"['\"`]" + case_pattern(task_id))
    node_tests = [
        path for path in sorted(tests.rglob("*.test.js"))
        if request.includes(path.relative_to(repo).as_posix())
        and path.is_file() and label.search(path.read_text(encoding="utf-8", errors="replace"))
    ]
    if node_tests:
        files = " ".join(_quote(path.relative_to(repo).as_posix()) for path in node_tests)
        numbered = re.compile(r"""['"`]""" + re.escape(task_id) + r"-[0-9]+:")
        has_numbers = any(numbered.search(p.read_text(encoding="utf8", errors="replace")) for p in node_tests)
        selector = case_pattern(task_id) if has_numbers else task_id + ":"
        pattern = _quote(f"--test-name-pattern=^{selector}")
        return tap_command(task_id, "ERR_ASSERTION", f"node --test --test-reporter=tap {pattern} {files}")
    return None


def hint(repo: Path, task_id: str, paths: set[str]) -> str:
    if supports(repo) or any(p.endswith(".js") for p in paths):
        return (f'tests/{task_id}.test.js — node:test, "{task_id}: ..." / "{task_id}-01: ...", '
                'node:assert/strict (ERR_ASSERTION)')
    return ""


def sibling(prefix: str, task_id: str, name: str) -> bool:
    return (name.startswith(f"tests/{prefix}-") and name.endswith(".test.js")
            and name != f"tests/{task_id}.test.js")


def assertion(name: str, content: str, task_id: str) -> bool:
    if not name.endswith(".js"):
        return False
    if task_id and (not name.endswith(".test.js") or not re.search(r"['\"`]" + case_pattern(task_id), content)):
        return False
    # Isole a asserção do fechamento do cenário antes de comparar os operandos.
    label = case_pattern(task_id) if task_id else ""
    compact = (
        r"""^[ \t]*(?:test|it)[ \t]*\([ \t]*(?P<quote>['"\x60])""" + label
        + r"""(?:(?!(?P=quote))[^\r\n])*(?P=quote)[ \t]*,[ \t]*(?:async[ \t]+)?\([^()\r\n]*\)"""
        r"[ \t]*=>[ \t]*\{[ \t]*(?P<statement>assert(?:\.[A-Za-z]+)?[ \t]*\([^;\r\n]*\))"
        r"[ \t]*;?[ \t]*\}[ \t]*\)[ \t]*;?[ \t]*\r?$"
    )
    content = re.sub(compact, r"\g<statement>", content, flags=re.MULTILINE)
    assertions = re.finditer(
        r"^(?P<indent>[ \t]*)assert(?:\.[A-Za-z]+)?[ \t]*\("
        r"(?:(?P<single>[^\r\n]+)\)|(?P<multi>[^\r\n]*\r?\n(?s:.*?))^(?P=indent)\))",
        content, re.MULTILINE,
    )
    for match in assertions:
        arguments = match["single"] or match["multi"]
        operands = [operand.strip() for operand in arguments.split(",", 2)]
        if (len(operands) < 2 or operands[0] != operands[1]) and not all(
            re.fullmatch(r"""true|false|null|undefined|\d+(?:\.\d+)?|(['"]).*\1""", operand)
            for operand in operands[:2]
        ):
            return True
    return False


ADAPTER = AcceptanceAdapter(
    "node-tap", _node_tap, supports=supports, reference=reference, instructions=instructions,
    hint=hint, sibling=sibling, assertion=assertion, missing_target=node_test_target_is_missing,
    failure_sites=failure_sites,
    diagnostics=suite_diagnostics, failure_identity=failure_identity, preserves_cases=preserves_cases,
)
