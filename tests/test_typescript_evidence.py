from pathlib import Path
import shutil

import pytest

from adapters.verifier import Verifier
from core.validation_outcome import classify_validation


TSC = Path(__file__).resolve().parents[1] / "apps/desktop/node_modules/typescript/bin/tsc"
DELIVERY = {"target": "result.ts", "name": "Result", "kind": "type", "availability": "new", "row": 1}


@pytest.mark.parametrize("module,symbol,extra,expected", [
    ("result", "Result", "", "CONTRACT_MISSING"),
    ("other", "Result", "", "INCONCLUSIVE"),
    ("result", "Other", "", "INCONCLUSIVE"),
    ("result", "Result", "other.ts(1,1): error TS1005: Syntax error", "INCONCLUSIVE"),
])
def test_diagnostic_requires_one_matching_import(tmp_path, monkeypatch, module, symbol, extra, expected):
    from subprocess import CompletedProcess
    (tmp_path / "check.ts").write_text(f"import type {{ {symbol} }} from './{module}.ts';")
    output = f"check.ts(1,29): error TS2307: Cannot find module './{module}.ts' or its corresponding type declarations.\n{extra}"
    monkeypatch.setattr("adapters.verifier.run_shell", lambda *args: CompletedProcess(args, 2, output))
    check = Verifier(tmp_path).run_command("tsc --noEmit check.ts", deliveries=[DELIVERY], tests={"check.ts"})
    assert classify_validation(check) == expected


@pytest.mark.skipif(not TSC.exists() or not shutil.which("node"), reason="Compilador TypeScript local indisponível")
@pytest.mark.parametrize("source,expected", [
    (None, "CONTRACT_MISSING"),
    ("export interface Other {}", "CONTRACT_MISSING"),
    ("export interface Result {}", "PASSED"),
    ("import type { X } from './other.ts'; export interface Result {}", "INCONCLUSIVE"),
])
def test_real_type_checker(tmp_path, source, expected):
    (tmp_path / "check.ts").write_text("import type { Result } from './result.ts';\nexport type Check = Result;")
    if source:
        (tmp_path / "result.ts").write_text(source)
    command = f'node "{TSC}" --noEmit --pretty false --allowImportingTsExtensions --skipLibCheck check.ts'
    check = Verifier(tmp_path).run_command(command, deliveries=[DELIVERY], tests={"check.ts"})
    assert classify_validation(check) == expected, check.output


@pytest.mark.skipif(not TSC.exists() or not shutil.which("node"), reason="Compilador TypeScript local indisponível")
def test_isolated_check_uses_candidate_and_allows_implementation(tmp_path):
    import subprocess
    from core.loop import OrchestratorLoop, RunConfig, Task

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init")
    test = tmp_path / "check.ts"
    test.write_text("import type { Result } from './result.ts';")
    git("add", "check.ts")
    tree = git("write-tree")
    test.write_text("export {};")
    command = f'node "{TSC}" --noEmit --pretty false --allowImportingTsExtensions --skipLibCheck check.ts'
    task = Task("T01", "Result", "Result", acceptance_cmd=command)
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True, allowed_commands=[command]))
    passed, output, _, repair, outcome = loop._confirm_red(
        task, changed_paths={"check.ts"}, candidate_tree=tree, deliveries=[DELIVERY], has_test_assertion=False,
    )
    assert (passed, repair, outcome) == (True, "", "CONTRACT_MISSING"), output
    assert test.read_text() == "export {};"


@pytest.mark.skipif(not TSC.exists() or not shutil.which("node"), reason="Compilador TypeScript local indisponível")
@pytest.mark.parametrize("module,success", [("result", True), ("other", False), ("result", False)])
def test_cli_static_contract(tmp_path, module, success):
    import json
    import subprocess
    import sys
    from harness import main

    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)

    git("init")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    shutil.copytree(TSC.parents[1], tmp_path / "node_modules/typescript")
    (tmp_path / ".gitignore").write_text("node_modules/\n.harness/\n")
    (tmp_path / "package.json").write_text('{"type":"module"}')
    (tmp_path / "tasks.md").write_text("- [ ] T01 Criar tipo Result com campo id em `result.ts`\n")
    plan = json.dumps({"atomic": True, "deliveries": [DELIVERY]})
    implementation = "export interface Result { id: number }" if success else "export interface Result {}"
    source = f"import type {{ Result }} from '../../{module}.ts';\nexport type Check = Result['id'];"
    (tmp_path / "agent.py").write_text(
        "import sys,json\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf8')\n"
        "if 'Task decomposition' in prompt:\n"
        f"    print({plan!r}); sys.exit()\n"
        "if 'Test-first phase' in prompt:\n"
        "    path = Path('tests/acceptance/T01.ts')\n"
        "    path.parent.mkdir(parents=True, exist_ok=True)\n"
        f"    path.write_text({source!r})\n"
        "else:\n"
        f"    path = Path('result.ts'); path.write_text({implementation!r})\n"
        "print(json.dumps(dict(status_proposto='alteracao_aplicada', arquivos_alterados=[path.as_posix()], hipotese_ou_duvida=None)))\n"
    )
    git("add", ".")
    git("commit", "-qm", "base")
    code = main(["run", "--repo", str(tmp_path), "--isolated", "--non-interactive", "--speckit", "tasks.md",
                 "--max-retries", "1", "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"'])
    journal, = (tmp_path / ".harness/state").glob("*.json")
    attempts = json.loads(journal.read_text(encoding="utf8"))["attempts"]
    assert [a["phase"] for a in attempts] == ["planning", "test_first"] + (["implementation"] if module == "result" else [])
    assert attempts[1]["red_check_outcome"] == ("CONTRACT_MISSING" if module == "result" else "INCONCLUSIVE")
    assert code == (0 if success else 1)
    assert (tmp_path / "result.ts").exists() == success
    assert ("[x]" in (tmp_path / "tasks.md").read_text()) == success
