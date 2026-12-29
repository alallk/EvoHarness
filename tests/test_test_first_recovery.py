"""A recuperação do teste precisa produzir evidência antes de implementar."""
import json
import subprocess
import sys

import pytest

from harness import main


@pytest.mark.parametrize("delay", [0, 1])
def test_repeated_test_error_recovers_and_finishes(tmp_path, delay):
    def git(*args):
        subprocess.check_call(["git", *args], cwd=tmp_path)

    git("init", "-q")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "Test")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "tasks.md").write_text("- [ ] T001 Publish result\n")
    if delay:
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests/reference.py").write_text("# Publish result: reference_fixture_example\n")
    (tmp_path / "agent.py").write_text(f"delay={delay}\n" + r"""
import json, sys
from pathlib import Path
prompt = Path(sys.argv[1]).read_text(encoding="utf8")
history = Path.cwd().parents[1] / "prompts"
history.mkdir(exist_ok=True)
n = len(list(history.iterdir()))
(history / str(n)).write_text(prompt, encoding="utf8")
if "Test-first phase" in prompt:
    path = Path("tests/acceptance/T001.py")
    path.parent.mkdir(exist_ok=True, parents=True)
    if "Rebuild the failing setup" in prompt and n >= 4 + delay:
        assert not delay or ("Compare registration" in prompt and "reference_fixture_example" in prompt)
        assert path.exists()
        path.write_text("from pathlib import Path\nassert Path('result').exists(), 'missing result'\n")
    else:
        issue = "old" if n == 0 else "setup"
        path.write_text(f"from pathlib import Path\nPath('{issue}').read_text()\nassert Path('result').exists()\n# edit {n}\n")
else:
    path = Path("result")
    path.touch()
print(json.dumps(dict(status_proposto="alteracao_aplicada",arquivos_alterados=[path.as_posix()],hipotese_ou_duvida=None)))
""")
    git("add", ".")
    git("commit", "-qm", "base")
    code = main(["run", "--repo", str(tmp_path), "--isolated", "--non-interactive",
                 "--no-decompose", "--speckit", "tasks.md", "--max-retries", str(5 + delay),
                 "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"'])
    run = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf8"))["results"][0]
    attempts = run["attempts"]
    assert [a["failure_occurrence"] for a in attempts[:4]] == [1, 1, 2, 3]
    assert code == 0 and run["status"] == "PASSED"
    assert [a["phase"] for a in attempts] == ["test_first"] * (5 + delay) + ["implementation"]
    assert attempts[4 + delay]["red_check_outcome"] == "BEHAVIOR_FAILURE"
    assert "Trace the failing call" in (tmp_path / ".harness/prompts/3").read_text(encoding="utf8")
    assert (tmp_path / "result").exists()
    assert "[x]" in (tmp_path / "tasks.md").read_text()


def test_normalized_execution_failure_preserves_cause():
    from adapters.task_acceptance import execution_failure_key

    def log(folder, timing, reason="missing field"):
        return (f"2026-12-29T03:12:{timing}Z Error: {reason}\n"
                f"file:///C:/Temp/evoharness-acceptance-{folder}/checkout/tests/check.js:12:5\n"
                f"location: 'C:\\Temp\\evoharness-acceptance-{folder}\\checkout\\tests\\check.js:1:1'\n"
                f"  duration_ms: {timing}.5\n# duration_ms {timing}.8")

    original = execution_failure_key(log("one", 11))
    assert original == execution_failure_key(log("two", 22))
    assert original != execution_failure_key(log("two", 22, "missing value"))
    assert original != execution_failure_key(log("two", 22).replace("check.js", "other.js"))

    escaped = [log(folder, 11).replace("\\", "\\\\") for folder in ("one", "two")]
    assert execution_failure_key(escaped[0]) == execution_failure_key(escaped[1])


def test_repair_context_reads_only_reported_test_lines(tmp_path):
    from adapters.task_acceptance import failing_test_lines

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/case.js").write_text("hidden\nhelper(title)\n")
    (tmp_path / "product").write_text("not a test")
    trace = "tests/case.js:2:10 tests/case.js:2:1 product:1 tests/case.js:999"
    assert failing_test_lines(tmp_path, {"tests/case.js", "product"}, trace) == "tests/case.js:2: helper(title)"


def test_execution_error_outside_checkout():
    from adapters.task_acceptance import execution_failure_key
    a = r"ENOENT 'C:\\Temp\\evoharness-acceptance-fehysnbd\\src\\item.ts'"
    b = a.replace("fehysnbd", "ktqwwoyd")
    assert execution_failure_key(a) == execution_failure_key(b)
    assert execution_failure_key(a) != execution_failure_key(b.replace("item", "other"))


def test_terminal_run_time(capsys, tmp_path):
    import re
    main(["run", "--repo", str(tmp_path / "missing"), "--task", "check"])
    log = capsys.readouterr().err
    assert re.search(r"\[\d\d/\d\d/\d{4} \d\d:\d\d:\d\d\] \[EvoHarness\]", log)


def test_terminal_multiline_and_heartbeat(capsys):
    from core.terminal import run_log
    run_log("[EvoHarness] Agente | first\nsecond")
    run_log("[EvoHarness] Atividade [T01] | Criando aceite | 29/12/2026 01:02:03 | Executando agente")
    first, second, beat = capsys.readouterr().out.splitlines()
    assert first[:21] == second[:21] and first.endswith("first") and second.endswith("second")
    assert beat.startswith("[29/12/2026 01:02:03] [EvoHarness]") and beat.count("01:02:03") == 1
