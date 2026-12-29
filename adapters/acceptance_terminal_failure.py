"""Recognize explicit failures at the unguarded end of a test."""

import ast
import re

from pathlib import Path

from adapters.tap_acceptance import case_pattern


_JS_NON_CODE = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|'(?:\\[\s\S]|[^'\\])*'|"(?:\\[\s\S]|[^"\\])*"|\x60(?:\\[\s\S]|[^\x60\\])*\x60"""
)
_JS_TEST_BODY = re.compile(
    r"^[ \t]*(?:test|it)\s*\([^\n{}]*?(?:=>|function\s*\([^{}]*\))\s*(\{)", re.MULTILINE,
)
_JS_FINAL_FAIL = re.compile(r"^[ \t]*(?:t\.)?assert\.fail\s*\([^;{}]*\)\s*;?\s*\Z", re.MULTILINE)


def _js_terminal_failure_lines(source: str) -> list[int]:
    # Ignore comments and strings while retaining offsets and test block structure.
    code = _JS_NON_CODE.sub(lambda match: re.sub(r"[^\n]", " ", match[0]), source)
    starts = {match.start(1) for match in _JS_TEST_BODY.finditer(code)}
    stack = []
    # Uma função vazia não lança exceção, mesmo que o produto mude.
    empty = re.compile(r"\bassert\.(?:throws|rejects)\s*\(\s*(?:async\s+)?(?:\(\s*\)\s*=>|function\s*\(\s*\))\s*\{\s*\}")
    findings = [code.count("\n", 0, m.start()) + 1 for m in empty.finditer(code)]
    for brace in re.finditer(r"[{}]", code):
        if brace[0] == "{":
            stack.append(brace.start())
        elif stack:
            start = stack.pop()
            if start not in starts:
                continue
            body = code[start + 1:brace.start()]
            failure = _JS_FINAL_FAIL.search(body)
            if not failure or re.search(r"\breturn\b", body):
                continue
            prefix = body[:failure.start()].rstrip()
            # A bare control statement can guard the next line without braces.
            if prefix and prefix[-1] not in ";}":
                continue
            findings.append(code.count("\n", 0, start + 1 + failure.start()) + 1)
    return sorted(findings)


def _python_terminal_failure_lines(source: str) -> list[int]:
    try:
        module = ast.parse(source)
    except SyntaxError:
        return []
    bodies = [module.body]
    for node in ast.walk(module):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            if not any(isinstance(child, ast.Return) for child in ast.walk(node)):
                bodies.append(node.body)
    return [
        body[-1].lineno for body in bodies
        if body and isinstance(body[-1], ast.Assert)
        and isinstance(body[-1].test, ast.Constant) and body[-1].test.value is False
    ]


def terminal_acceptance_failures(repo: Path, paths: set[str], task_id: str) -> list[str]:
    findings = []
    label = re.compile(r"""['"\x60]""" + case_pattern(task_id))
    python_paths = {f"tests/acceptance/{task_id}.py", f"tests/test_{task_id.lower().replace('-', '_')}.py"}
    for name in sorted(paths):
        path = repo / name
        if not name.startswith("tests/") or not path.is_file():
            continue
        if name.endswith(".test.js"):
            content = path.read_text(encoding="utf-8-sig", errors="replace")
            lines = _js_terminal_failure_lines(content) if label.search(content) else []
        elif name in python_paths:
            lines = _python_terminal_failure_lines(path.read_text(encoding="utf-8-sig", errors="replace"))
        else:
            continue
        findings.extend(f"{name}:{line}" for line in lines)
    return findings


def disconnected_test(repo: Path, paths: set[str]) -> bool:
    """Indício para revisão do QA. Nunca aprova nem altera um aceite por si só."""
    if len(paths) != 1:
        return False
    path = repo / next(iter(paths))
    if not path.is_file() or path.is_symlink():
        return False
    source = path.read_text(encoding="utf8", errors="replace")
    if path.name.endswith(".test.js"):
        # Apenas módulos do runner e de asserções, sem I/O ou carga dinâmica.
        body = re.sub(
            r"""(?m)^\s*import\s+[^;\n]+?\s+from\s+['"](?:node:)?(?:assert(?:/strict)?|test)['"]\s*;?""",
            "", source,
        )
        code = _JS_NON_CODE.sub(" ", body)
        return bool(re.search(r"\bassert\b", code)) and not re.search(
            r"\b(import|require|process|fetch|eval|globalThis|WebSocket|Bun|Deno)\b", code
        )
    if path.suffix == ".py":
        try:
            nodes = list(ast.walk(ast.parse(source)))
        except SyntaxError:
            return False
        return (any(isinstance(n, ast.Assert) for n in nodes)
                and not any(isinstance(n, (ast.Import, ast.ImportFrom, ast.Call, ast.Attribute)) for n in nodes))
    return False
