"""Descoberta, instruções e diagnósticos de Python."""
import ast
from hashlib import sha256
from pathlib import Path
import re
import sys

from adapters.python_acceptance import python_assertion_lines
from adapters.validation_defaults import _quote
from core.acceptance_adapter import AcceptanceAdapter, AcceptanceRequest


def failure_sites(output: str) -> tuple[str, ...]:
    """Só usa a expressão-fonte isolada ou destacada pelo pytest, nunca os valores de E."""
    text = output.strip()
    if not text.startswith("assert "):
        if "AssertionError" not in text or "TAP version " in text:
            return ()
        expressions = re.findall(r"(?m)^>[ \t]+(assert [^\r\n]+)", text)
        if len(expressions) != 1:
            return ()
        text = expressions[0]
    if len(text) > 2048 or "\n" in text:
        return ()
    try:
        statements = ast.parse(text).body
    except (SyntaxError, ValueError, RecursionError):
        return ()
    if len(statements) != 1 or not isinstance(statements[0], ast.Assert):
        return ()
    expr = statements[0].test
    if not any(isinstance(node, ast.Name) for node in ast.walk(expr)):
        return ()
    try:
        return (sha256(ast.dump(expr).encode("utf8")).hexdigest(),)
    except RecursionError:
        return ()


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


def _python_script(request: AcceptanceRequest) -> str | None:
    relative = f"tests/acceptance/{request.task_id}.py"
    if request.includes(relative) and (request.repo / relative).is_file():
        command = _quote(sys.executable)
        if request.trace_assertions:
            command += " " + _quote(str(Path(__file__).with_name("python_acceptance.py")))
        return f"{command} {_quote(relative)}"
    return None


def _pytest(request: AcceptanceRequest) -> str | None:
    normalized = request.task_id.lower().replace("-", "_")
    relative = f"tests/test_{normalized}.py"
    if request.includes(relative) and (request.repo / relative).is_file():
        return f"{_quote(sys.executable)} -m pytest -q {_quote(relative)}"
    return None


def supports_pytest(repo: Path) -> bool:
    return any((repo / manifest).is_file() for manifest in ("pyproject.toml", "pytest.ini", "setup.cfg"))


def pytest_instructions(repo: Path, task_id: str) -> str:
    name = task_id.lower().replace("-", "_")
    return (
        f"Write tests/test_{name}.py. EvoHarness will run python -m pytest -q tests/test_{name}.py. "
        "Follow an existing pytest test and use a native assertion."
    )


def script_instructions(repo: Path, task_id: str) -> str:
    return (
        f"Create tests/acceptance/{task_id}.py as a standalone Python script. EvoHarness runs it "
        f"as python tests/acceptance/{task_id}.py with assertion tracing. Execute the assertion at module level. "
        "Use the real project interface. "
        "Leave the assertion uncaught. Use exit code 2 for a missing dependency or setup error."
    )


def hint(repo: Path, task_id: str, paths: set[str]) -> str:
    key = task_id.lower().replace("-", "_")
    return f"tests/acceptance/{task_id}.py / tests/test_{key}.py"


def sibling(prefix: str, task_id: str, name: str) -> bool:
    py_prefix = f"tests/test_{prefix.lower().replace('-', '_')}_"
    return (name.startswith((f"tests/acceptance/{prefix}-", py_prefix)) and name.endswith(".py")
            and name not in {f"tests/acceptance/{task_id}.py", f"tests/test_{task_id.lower().replace('-', '_')}.py"})


def assertion(name: str, content: str, task_id: str) -> bool:
    conventional = f"tests/test_{task_id.lower().replace('-', '_')}.py"
    return (name.endswith(".py") and (not task_id or name in {f"tests/acceptance/{task_id}.py", conventional})
            and bool(python_assertion_lines(content)))


SCRIPT = AcceptanceAdapter(
    "python-script", _python_script, instructions=script_instructions, hint=hint,
    assertion=assertion, sibling=sibling, execution_error=python_test_execution_failed,
)
PYTEST = AcceptanceAdapter(
    "pytest", _pytest, failure_sites=failure_sites, supports=supports_pytest, instructions=pytest_instructions,
    execution_error=python_test_execution_failed,
)
