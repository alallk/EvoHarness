"""Descoberta de aceites por convenção, separada da orquestração."""

import re
import sys
from collections import Counter
from pathlib import Path

from adapters.tap_acceptance import case_pattern
from adapters.python_acceptance import python_assertion_lines
from core.validation_defaults import _quote


def node_test_target_is_missing(command: str, output: str) -> bool:
    """Recognize Node's missing test target diagnostic before any tests run."""
    return bool(
        re.search(r"\bnode(?:\.exe)?\b", command, re.IGNORECASE)
        and re.search(r"(?:^|\s)--test(?:\s|$)", command)
        and re.search(r"^Could not find ['\"][^\r\n]+['\"]\s*$", output, re.MULTILINE)
    )


def python_test_execution_failed(command: str, output: str) -> bool:
    if re.search(r"\bpytest(?:\.exe)?(?=[\"'\s]|$)", command, re.IGNORECASE):
        return bool(re.search(r"^=*[ \t]*(?:.*?, )?\d+ errors? in \d", output, re.MULTILINE))
    if not re.search(r"\bpython[\d.]*(?:\.exe)?(?=[\"'\s]|$)", command, re.IGNORECASE):
        return False
    runner = Path(__file__).with_name("python_acceptance.py")
    if command.lstrip().startswith(f"{_quote(sys.executable)} {_quote(str(runner))} "):
        # The tracing runner reserves exit code 1 for observed assertions.
        return False
    lines = output.rstrip().splitlines()
    if not lines:
        return False
    if lines[-1].startswith(("SyntaxError:", "IndentationError:", "TabError:")):
        return True
    return "Traceback (most recent call last):" in output and not re.match(r"^AssertionError(?:[:]|$)", lines[-1])


def detect_task_acceptance(
    repo: Path, task_id: str, *, paths: set[str] | None = None, trace_assertions: bool = False,
) -> str:
    if not re.fullmatch(r"T-?\d+(?:-[A-Za-z0-9_-]+)?", task_id):
        return ""

    tests = repo / "tests"
    independent = tests / "acceptance" / f"{task_id}.py"
    if independent.is_file() and (paths is None or independent.relative_to(repo).as_posix() in paths):
        if trace_assertions:
            runner = Path(__file__).with_name("python_acceptance.py")
            return f"{_quote(sys.executable)} {_quote(str(runner))} {_quote(independent.relative_to(repo).as_posix())}"
        return f"{_quote(sys.executable)} {_quote(independent.relative_to(repo).as_posix())}"

    label = re.compile(r"['\"`]" + case_pattern(task_id))
    node_tests = [
        path for path in sorted(tests.rglob("*.test.js"))
        if (paths is None or path.relative_to(repo).as_posix() in paths)
        and path.is_file() and label.search(path.read_text(encoding="utf-8", errors="replace"))
    ]
    if node_tests:
        runner = Path(__file__).with_name("tap_acceptance.py")
        files = " ".join(_quote(path.relative_to(repo).as_posix()) for path in node_tests)
        numbered = re.compile(r"""['"`]""" + re.escape(task_id) + r"-[0-9]+:")
        has_numbers = any(numbered.search(p.read_text(encoding="utf8", errors="replace")) for p in node_tests)
        selector = case_pattern(task_id) if has_numbers else task_id + ":"
        pattern = _quote(f"--test-name-pattern=^{selector}")
        return (
            f"{_quote(sys.executable)} {_quote(str(runner))} --prefix {task_id}: --assertion-code ERR_ASSERTION "
            f"-- node --test --test-reporter=tap {pattern} {files}"
        )

    normalized_id = task_id.lower().replace("-", "_")
    test_file = tests / f"test_{normalized_id}.py"
    if test_file.is_file() and (paths is None or test_file.relative_to(repo).as_posix() in paths):
        return f"{_quote(sys.executable)} -m pytest -q {_quote(test_file.relative_to(repo).as_posix())}"
    return ""


def discovery_hint(repo: Path, task_id: str, paths: set[str]) -> str:
    actual = ", ".join(sorted(paths)[:10])
    key = task_id.lower().replace("-", "_")
    if (repo / "package.json").is_file() or any(p.endswith(".js") for p in paths):
        expected = (f'tests/{task_id}.test.js — node:test, "{task_id}: ..." / "{task_id}-01: ...", '
                    'node:assert/strict (ERR_ASSERTION)')
    else:
        expected = f"tests/acceptance/{task_id}.py / tests/test_{key}.py"
    return f"Git: {actual} | {expected}"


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


def test_authoring_instructions(repo: Path, task_id: str) -> str:
    if (repo / "package.json").is_file():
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
    if any((repo / manifest).is_file() for manifest in ("pyproject.toml", "pytest.ini", "setup.cfg")):
        name = task_id.lower().replace("-", "_")
        return (
            f"Write tests/test_{name}.py. EvoHarness will run python -m pytest -q tests/test_{name}.py. "
            "Follow an existing pytest test and use a native assertion."
        )
    return (
        f"Create tests/acceptance/{task_id}.py as a standalone Python script. EvoHarness runs it "
        f"as python tests/acceptance/{task_id}.py with assertion tracing. Execute the assertion at module level. "
        "Use the real project interface. "
        "Leave the assertion uncaught. Use exit code 2 for a missing dependency or setup error."
    )


def sibling_acceptance_paths(task_id: str, paths: set[str]) -> list[str]:
    """Identify conventional test entry points reserved for sibling criteria."""
    parent = re.match(r"(T-?\d+)-", task_id)
    if not parent:
        return []
    prefix = parent[1]
    py_prefix = f"tests/test_{prefix.lower().replace('-', '_')}_"
    expected = {
        f"tests/acceptance/{task_id}.py",
        f"tests/test_{task_id.lower().replace('-', '_')}.py",
        f"tests/{task_id}.test.js",
    }
    return sorted(
        name for name in paths - expected if (
            name.startswith((f"tests/acceptance/{prefix}-", py_prefix)) and name.endswith(".py")
            or name.startswith(f"tests/{prefix}-") and name.endswith(".test.js")
        )
    )


def new_test_has_assertion(repo: Path, paths: set[str], task_id: str = "") -> bool:
    """Reconhece asserções estruturais nos formatos usados pela descoberta nativa."""
    for name in sorted(paths):
        path = repo / name
        if not path.is_file() or not name.startswith("tests/"):
            continue
        content = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".py":
            conventional = f"tests/test_{task_id.lower().replace('-', '_')}.py"
            if (not task_id or name in {f"tests/acceptance/{task_id}.py", conventional}) and python_assertion_lines(content):
                return True
        elif path.suffix == ".js":
            if task_id and (not name.endswith(".test.js") or not re.search(r"['\"`]" + case_pattern(task_id), content)):
                continue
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
