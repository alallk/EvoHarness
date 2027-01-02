"""Validação de artefatos declarativos em repositórios temporários."""
import json
import subprocess
import sys

import pytest

from harness import main


@pytest.mark.parametrize("mode", ["present", "guided", "snapshot", "crash", "partial", "constant", "missing", "format", "scope", "regression"])
def test_declarative_acceptance_requires_each_entry_and_regression(tmp_path, mode):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "Test")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "tasks.md").write_text("- [ ] T001 Incluir em `rules.txt` as entradas `alpha` e `beta`\n")
    if mode == "guided":
        (tmp_path / "tasks.md").write_text(
            "#### T001: Atualizar documento\n- [ ] Revisar entradas\n"
            "- Aceite [C01]: Incluir em `rules.txt` as entradas `alpha` e `beta`\n", encoding="utf8",
        )
    original = "alpha\n" if mode == "missing" else "alpha\nbeta\n"
    (tmp_path / "rules.txt").write_text(original)
    calls = tmp_path.parent / (tmp_path.name + "-calls")
    (tmp_path / "agent.py").write_text(f"""import json, sys
from pathlib import Path
mode = {mode!r}
prompt = Path(sys.argv[1]).read_text(encoding='utf8')
test_first = 'Test-first phase' in prompt
with Path({str(calls)!r}).open('a') as f:
    f.write('test ' if test_first else 'implement ')
if test_first:
    path = Path('tests/acceptance/T001-C01.py' if mode == 'guided' else 'tests/acceptance/T001.py')
    path.parent.mkdir(parents=True, exist_ok=True)
    expr = "bool(lines)" if mode == 'constant' else "'alpha' in lines" if mode == 'partial' else "'alpha' in lines and 'beta' in lines"
    if mode == 'snapshot': expr = "lines == ['alpha', 'beta']"
    if mode == 'crash': expr = "lines[1] == 'beta'"
    path.write_text("from pathlib import Path\\nlines = Path('rules.txt').read_text().splitlines()\\nassert " + expr + "\\n")
else:
    path = Path('rules.txt')
    path.write_text('alpha\\nbeta\\n')
data = dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], hipotese_ou_duvida=None)
if mode == 'format': del data['hipotese_ou_duvida']
if mode == 'scope': data['arquivos_alterados'] = []
print(json.dumps(data))
""", encoding="utf8")
    git("add", ".")
    git("commit", "-qm", "base")
    args = ["run", "--repo", str(tmp_path), "--speckit", "tasks.md", "--isolated", "--no-decompose",
            "--non-interactive", "--max-retries", "1", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"']
    if mode == "regression":
        args.extend(["--verify-suite", f'"{sys.executable}" -c "raise SystemExit(1)"'])

    code = main(args)

    success = mode in ("present", "format", "missing", "guided")
    assert code == (0 if success else 1)
    assert calls.read_text().split() == (["test", "implement"] if mode == "missing" else ["test"])
    assert (tmp_path / "rules.txt").read_text() == ("alpha\nbeta\n" if success else original)
    assert ("[x]" in git("show", "HEAD:tasks.md")) == success
    assert bool(list(tmp_path.glob("tests/acceptance/T001*.py"))) == success
    assert git("status", "--porcelain") == ""
    state = json.loads(next((tmp_path / ".harness/state").glob("*.json")).read_text(encoding="utf8"))
    if mode in ("present", "format"):
        assert "positive_control" in state["attempts"][0]["validation_durations_sec"]
        assert state["attempts"][0]["existing_behavior"]
        assert "negative_control_2" in state["attempts"][0]["validation_durations_sec"]


@pytest.mark.parametrize("mode", ["consumer", "partial", "fixed"])
def test_json_keys_through_consumer(tmp_path, mode):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "Test")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    (tmp_path / "tasks.md").write_text("- [ ] T001 Chaves JSON de `settings.json`: `alpha`, `beta`\n")
    content = '{"alpha": false, "beta": {"nested": 42}, "extra": 5}'
    (tmp_path / "settings.json").write_text(content)
    consumer = "import json\nfrom pathlib import Path\nprint(*json.loads(Path('settings.json').read_text()))"
    if mode == "fixed":
        consumer = "print('alpha beta')"
    (tmp_path / "consumer.py").write_text(consumer)
    test = ("import subprocess, sys\n"
            "keys = subprocess.check_output([sys.executable, 'consumer.py'], text=True).split()\n"
            "assert 'alpha' in keys\n")
    if mode != "partial":
        test += "assert 'beta' in keys\n"
    (tmp_path / "agent.py").write_text(
        "from pathlib import Path\nimport json\n"
        "path=Path('tests/acceptance/T001.py')\npath.parent.mkdir(parents=True, exist_ok=True)\n"
        f"path.write_text({test!r})\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()])))")
    git("add", ".")
    git("commit", "-qm", "base")
    code = main(["run", "--repo", str(tmp_path), "--speckit", "tasks.md", "--isolated", "--no-decompose",
                 "--non-interactive", "--max-retries", "1", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"'])
    assert code == (0 if mode == "consumer" else 1)
    assert ("[x]" in git("show", "HEAD:tasks.md")) == (mode == "consumer")
    assert (tmp_path / "settings.json").read_text() == content
    assert git("status", "--porcelain") == ""
