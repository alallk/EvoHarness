"""Descoberta de aceites por convenção, separada da orquestração."""

import ast
import re
import sys
from pathlib import Path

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


def detect_task_acceptance(repo: Path, task_id: str, *, paths: set[str] | None = None) -> str:
    if not re.fullmatch(r"T-?\d+(?:-[A-Za-z0-9_-]+)?", task_id):
        return ""

    tests = repo / "tests"
    independent = tests / "acceptance" / f"{task_id}.py"
    if independent.is_file() and (paths is None or independent.relative_to(repo).as_posix() in paths):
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
        return (
            f"Use node:test em tests/{task_id}.test.js e inicie o título do cenário com "
            f'\"{task_id}: \". Se testar uma CLI, rode-a com process.execPath e caminhos '
            "relativos à raiz do projeto. Verifique o código de saída e a saída esperada."
        )
    if any((repo / manifest).is_file() for manifest in ("pyproject.toml", "pytest.ini", "setup.cfg")):
        name = task_id.lower().replace("-", "_")
        return f"Adicione um cenário pytest em tests/test_{name}.py."
    return (
        f"Crie tests/acceptance/{task_id}.py como adaptador fino que chama o runner ou a interface "
        "nativa do projeto. Retorne 0 se o cenário passar, 1 se a expectativa funcional falhar "
        "e 2 em caso de dependência ou configuração ausente."
    )


def new_test_has_assertion(repo: Path, paths: set[str]) -> bool:
    """Reconhece asserções estruturais nos formatos usados pela descoberta nativa."""
    for name in sorted(paths):
        path = repo / name
        if not path.is_file() or not name.startswith("tests/"):
            continue
        content = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".py":
            try:
                nodes = ast.walk(ast.parse(content))
                for node in nodes:
                    if isinstance(node, ast.Assert):
                        test = node.test
                        if isinstance(test, ast.Compare) and all(
                            ast.dump(test.left) == ast.dump(operand) for operand in test.comparators
                        ):
                            continue
                        if any(isinstance(value, (ast.Name, ast.Call, ast.Attribute)) for value in ast.walk(test)):
                            return True
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                        if (
                            node.func.attr.startswith("assert")
                            and any(not isinstance(argument, ast.Constant) for argument in node.args)
                            and (len(node.args) < 2 or ast.dump(node.args[0]) != ast.dump(node.args[1]))
                        ):
                            return True
            except SyntaxError:
                pass
        elif path.suffix == ".js":
            for match in re.finditer(r"^\s*assert(?:\.[A-Za-z]+)?\s*\(([^\n]+)\)", content, re.MULTILINE):
                operands = [operand.strip() for operand in match[1].split(",", 2)]
                if (len(operands) < 2 or operands[0] != operands[1]) and not all(
                    re.fullmatch(r"""true|false|null|undefined|\d+(?:\.\d+)?|(['"]).*\1""", operand)
                    for operand in operands[:2]
                ):
                    return True
    return False
