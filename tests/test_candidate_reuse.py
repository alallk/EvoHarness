"""Reuso entre rodadas em repositórios Git temporários."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from harness import main


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


@pytest.mark.parametrize("mode", ["published", "ready", "repair", "changed", "base", "scope", "missing", "disabled", "guided", "manual"])
def test_new_run_revalidates_only_compatible_candidate_before_planning(tmp_path, mode, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.org")
    git(repo, "config", "user.name", "Test")
    task = "- [ ] T001 Publicar resultado\n"
    if mode == "guided":
        task = "#### T001: Publicar resultados\n- [ ] Publicar alfa\n- [ ] Publicar beta\n"
    (repo / "tasks.md").write_text(task, encoding="utf-8")
    (repo / ".gitignore").write_text(".harness/\n")
    calls = tmp_path / "calls"
    (repo / ".agent.py").write_text(f"mode={mode!r}\ncalls={str(calls)!r}\n" + r"""
import json,sys
from pathlib import Path
prompt=Path(sys.argv[1]).read_text(encoding='utf-8')
phase='plan' if 'Task decomposition' in prompt else 'test' if 'Test-first phase' in prompt else 'implement'
with Path(calls).open('a') as stream:
    print(phase, file=stream)
if phase=='plan':
    print('{"atomic":true}')
    sys.exit()
second='T001-C02' in prompt
name='other' if second else 'result'
if phase=='test':
    key=('T001-C02' if second else 'T001-C01') if mode=='guided' else 'T001'
    path=Path('tests/acceptance/'+key+'.py')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(f"from pathlib import Path\nassert Path('{name}').read_text() == 'ok' if Path('{name}').exists() else False, 'missing delivery'\n")
else:
    path=Path(name)
    if not path.exists() and not second:
        path.write_text('partial' if mode=='repair' else 'ok')
        print('{"status_proposto":"alteracao_aplicada"}')
        sys.exit()
    if not second:
        assert path.read_text()=='partial' and 'missing delivery' in prompt
    else:
        assert Path('result').read_text()=='ok'
    path.write_text('ok')
print(json.dumps(dict(status_proposto='alteracao_aplicada',arquivos_alterados=[path.as_posix()],hipotese_ou_duvida=None)))
""", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    args = ["run", "--repo", str(repo), "--isolated", "--non-interactive", "--speckit", "tasks.md",
            "--agent-cmd", f'"{sys.executable}" .agent.py "{{prompt_file}}"', "--max-retries", "1"]
    assert main(args) == 1
    journal, = (repo / ".harness/state").glob("*.json")
    old = json.loads(journal.read_text(encoding="utf-8"))
    tree = Path(old["worktree"])
    assert (tree / "result").exists()
    if mode == "changed":
        (tree / "result").write_text("personal")
    if mode == "base":
        git(repo, "commit", "--allow-empty", "-qm", "other")
    if mode == "scope":
        (repo / ".harness/config.yaml").write_text("max_changed_files: 1\n")
    if mode == "missing":
        git(repo, "worktree", "remove", "--force", str(tree))
    if mode == "disabled":
        args.append("--no-reuse-candidate")
    if mode == "ready":
        # Uma rodada mais recente terminou antes de produzir uma candidata.
        (journal.parent / ("f" * 32 + ".json")).write_text(
            json.dumps(dict(old, checkpoint="", attempts=[])), encoding="utf-8",
        )
    existing = set(journal.parent.glob("*.json"))
    calls.write_text("")

    questions = []
    if mode == "manual":
        position = next(n for n, item in enumerate(old["attempts"], 1)
                        if item["phase"] == "implementation" and item["tree"] == old["checkpoint"])
        args.extend(["--restore-candidate", f"{journal.stem}:{position}"])
        assert main(args) == 1
        args.remove("--non-interactive")
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
        monkeypatch.setattr("builtins.input", lambda text: questions.append(text) or "s")
    code = main(args)
    if mode == "manual":
        assert any(journal.stem in question and "result" in question for question in questions)

    latest, = [p for p in journal.parent.glob("*.json") if p not in existing]
    state = json.loads(latest.read_text(encoding="utf-8"))
    if mode in ("changed", "base", "scope", "missing", "disabled"):
        assert code == 1 and not state.get("reused_from")
        assert calls.read_text().startswith("plan")
        return
    assert code == 0
    assert state["reused_from"] == journal.stem
    assert (repo / "result").read_text() == "ok"
    assert (repo / "tasks.md").read_text() == task.replace("[ ]", "[x]")
    assert (tree / "result").read_text() == ("partial" if mode == "repair" else "ok")
    assert calls.read_text().splitlines() == {"published": [], "manual": [], "ready": [], "repair": ["implement"], "guided": ["test","implement"]}[mode]

    if mode == "published":
        assert git(repo, "status", "--porcelain") == ""
        assert git(repo, "show", "HEAD:tasks.md") == task.replace("[ ]", "[x]").strip()
        assert git(repo, "show", "HEAD:result") == "ok"
        assert main(args) == 0
        assert calls.read_text() == ""
