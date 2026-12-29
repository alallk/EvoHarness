"""MEL-21.5 — extensão temporária do processo que chama a CLI."""
from pathlib import Path
import json
import subprocess
import sys

import pytest


def test_extension_is_scoped_and_cannot_replace_an_adapter(tmp_path):
    from adapters.task_acceptance import register_adapter, select_acceptance
    from core.acceptance_adapter import AcceptanceAdapter

    first = AcceptanceAdapter("first", lambda req: "first")
    second = AcceptanceAdapter("second", lambda req: "second")
    with pytest.raises(ValueError, match="pytest"):
        with register_adapter(AcceptanceAdapter("pytest", lambda req: "replaced")):
            pytest.fail("duplicate allowed")
    with pytest.raises(RuntimeError):
        with register_adapter(first):
            with register_adapter(second):
                assert select_acceptance(tmp_path, "T01").command == "first"
                assert select_acceptance(tmp_path, "T01", explicit="manual").adapter is None
                with pytest.raises(ValueError, match="first"):
                    with register_adapter(first):
                        pytest.fail("duplicate extension allowed")
            assert select_acceptance(tmp_path, "T01").adapter == "first"
            raise RuntimeError("end of run")
    assert not select_acceptance(tmp_path, "T01").command


def test_cli_with_independent_adapter(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "value.txt").write_text("0")
    (tmp_path / "tasks.md").write_text("- [ ] T01 Entregar o valor 1 em value.txt\n")
    (tmp_path / "equal.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "case = Path(sys.argv[1])\n"
        "ok = case.read_text() == 'expect ' + Path('value.txt').read_text()\n"
        "print('TAP version 13')\n"
        "print(('ok' if ok else 'not ok') + ' 1 - ' + case.stem + ': value')\n"
        "if not ok: print('  ---\\n  code: DIFFERENT\\n  ...')\n"
        "print('1..1')\nraise SystemExit(int(not ok))\n"
    )
    (tmp_path / "agent.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf8')\n"
        "if 'Test-first phase' in prompt:\n"
        "    assert 'Write the equality case in tests/T01.equal.' in prompt\n"
        "    path = Path('tests/T01.equal')\n"
        "    path.parent.mkdir(exist_ok=True)\n"
        "    path.write_text('expect 1')\n"
        "else:\n"
        "    path = Path('value.txt')\n"
        "    path.write_text('1')\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', "
        "arquivos_alterados=[path.as_posix()], hipotese_ou_duvida=None)))\n"
    )
    git("add", ".")
    git("commit", "-qm", "base")
    entry = (
        "import sys\nfrom harness import main\n"
        "from adapters.task_acceptance import register_adapter\n"
        "sys.path.insert(0, 'tests')\nfrom mel21_example import ADAPTER\n"
        "with register_adapter(ADAPTER):\n    raise SystemExit(main())"
    )
    proc = subprocess.run([
        sys.executable, "-c", entry, "run", "--repo", str(tmp_path), "--isolated",
        "--speckit", "tasks.md", "--tdd", "--non-interactive", "--no-decompose",
        "--max-retries", "1", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ], cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace", timeout=120)
    assert proc.returncode == 0, proc.stdout
    journal, = (tmp_path / ".harness/state").glob("*.json")
    attempts = json.loads(journal.read_text(encoding="utf8"))["attempts"]
    assert [(a["phase"], a["passed"]) for a in attempts] == [("test_first", True), ("implementation", True)]
    assert attempts[0]["red_check_outcome"] == "BEHAVIOR_FAILURE"
    assert (tmp_path / "value.txt").read_text() == "1"
    assert (tmp_path / "tests/T01.equal").read_text() == "expect 1"
    assert "[x] T01" in (tmp_path / "tasks.md").read_text()
    assert git("status", "--porcelain") == ""
