"""Verify that a standalone acceptance script reaches its own assertion."""

import ast
import runpy
import sys
import traceback
from pathlib import Path


def python_assertion_lines(content: str) -> set[int]:
    lines = set()
    try:
        nodes = ast.walk(ast.parse(content))
    except SyntaxError:
        return lines
    for node in nodes:
        if isinstance(node, ast.Assert):
            test = node.test
            if isinstance(test, ast.Compare) and all(
                ast.dump(test.left) == ast.dump(operand) for operand in test.comparators
            ):
                continue
            if any(isinstance(value, (ast.Name, ast.Call, ast.Attribute)) for value in ast.walk(test)):
                lines.add(node.lineno)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if (
                node.func.attr.startswith("assert")
                and any(not isinstance(argument, ast.Constant) for argument in node.args)
                and (len(node.args) < 2 or ast.dump(node.args[0]) != ast.dump(node.args[1]))
            ):
                lines.add(node.lineno)
    return lines


def main(target: Path) -> int:
    filename = str(target.resolve())
    assertion_lines = python_assertion_lines(target.read_text(encoding="utf-8-sig"))
    observed = False

    def trace(frame, event, data):
        nonlocal observed
        if frame.f_code.co_filename != filename:
            return None
        if event == "exception" and isinstance(data[1], AssertionError) and frame.f_lineno in assertion_lines:
            observed = True
        return trace

    sys.argv[:] = [filename]
    sys.path[:0] = [str(target.resolve().parent), str(Path.cwd())]
    bad_status = "A native assertion failed, but the test did not report a functional failure. Leave the assertion uncaught."
    sys.settrace(trace)
    try:
        runpy.run_path(filename, run_name="__main__")
    except SystemExit as error:
        if error.code != 1:
            if observed and error.code in (None, 0, 2):
                print(bad_status)
                return 2
            if error.code not in (None, 0):
                print(error.code, file=sys.stderr)
                return 2
            raise
    except AssertionError:
        traceback.print_exc()
    else:
        if observed:
            print(bad_status)
            return 2
        return 0
    finally:
        sys.settrace(None)
    if observed:
        return 1
    print(f"No failing assertion ran in {target.as_posix()}. Use a native assert in this test.")
    return 2


if __name__ == "__main__":
    # Imports from the project must not change the candidate under validation.
    sys.dont_write_bytecode = True
    try:
        raise SystemExit(main(Path(sys.argv[1])))
    except Exception:
        traceback.print_exc()
        raise SystemExit(2)
