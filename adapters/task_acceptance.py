"""Descoberta de aceites por convenção, separada da orquestração."""

import re
import sys
from pathlib import Path

from core.validation_defaults import _quote


def detect_task_acceptance(repo: Path, task_id: str) -> str:
    if not re.fullmatch(r"T-?\d+(?:-[A-Za-z0-9_-]+)?", task_id):
        return ""

    tests = repo / "tests"
    independent = tests / "acceptance" / f"{task_id}.py"
    if independent.is_file():
        return f"{_quote(sys.executable)} {_quote(independent.relative_to(repo).as_posix())}"

    label = re.compile(r"['\"`]" + re.escape(task_id) + r":")
    node_tests = [
        path for path in sorted(tests.rglob("*.test.js"))
        if path.is_file() and label.search(path.read_text(encoding="utf-8", errors="replace"))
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
    if test_file.is_file():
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
