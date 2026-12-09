"""Descoberta de aceites por convenção, separada da orquestração."""

import re
import sys
from pathlib import Path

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

    label = re.compile(r"['\"`]" + re.escape(task_id) + r":")
    node_tests = [
        path for path in sorted(tests.rglob("*.test.js"))
        if (paths is None or path.relative_to(repo).as_posix() in paths)
        and path.is_file() and label.search(path.read_text(encoding="utf-8", errors="replace"))
    ]
    if node_tests:
        runner = Path(__file__).with_name("tap_acceptance.py")
        files = " ".join(_quote(path.relative_to(repo).as_posix()) for path in node_tests)
        pattern = _quote(f"--test-name-pattern=^{task_id}:")
        return (
            f"{_quote(sys.executable)} {_quote(str(runner))} --prefix {task_id}: --assertion-code ERR_ASSERTION "
            f"-- node --test --test-reporter=tap {pattern} {files}"
        )

    normalized_id = task_id.lower().replace("-", "_")
    test_file = tests / f"test_{normalized_id}.py"
    if test_file.is_file() and (paths is None or test_file.relative_to(repo).as_posix() in paths):
        return f"{_quote(sys.executable)} -m pytest -q {_quote(test_file.relative_to(repo).as_posix())}"
    return ""


def test_authoring_instructions(repo: Path, task_id: str) -> str:
    if (repo / "package.json").is_file():
        tests = repo / "tests"
        parent = re.match(r"T-?\d+", task_id)
        reference = tests / f"{parent[0]}.test.js" if parent else None
        if reference is None or not reference.is_file():
            reference = next(iter(sorted(tests.glob("*.test.js"))), None)
        local_style = (
            f" Read {reference.relative_to(repo).as_posix()} for runner conventions only."
            if reference else ""
        )
        return (
            f'Use node:test in tests/{task_id}.test.js and start the title with "{task_id}: ". '
            f'EvoHarness will run node --test --test-reporter=tap --test-name-pattern "^{task_id}:" '
            f"tests/{task_id}.test.js. "
            "Use relative paths inside the project and a native assertion inside the named test."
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
            if task_id and (not name.endswith(".test.js") or not re.search(r"['\"`]" + re.escape(task_id) + r":", content)):
                continue
            for match in re.finditer(r"^\s*assert(?:\.[A-Za-z]+)?\s*\(([^\n]+)\)", content, re.MULTILINE):
                operands = [operand.strip() for operand in match[1].split(",", 2)]
                if (len(operands) < 2 or operands[0] != operands[1]) and not all(
                    re.fullmatch(r"""true|false|null|undefined|\d+(?:\.\d+)?|(['"]).*\1""", operand)
                    for operand in operands[:2]
                ):
                    return True
    return False
