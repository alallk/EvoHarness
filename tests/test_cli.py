"""
<summary>
Testes de integração de ponta a ponta para a CLI unificada (harness.py).
Valida os subcomandos run (via --task e --speckit com .harness/config.yaml)
e audit, verificando exit codes, commits automáticos, telemetria e melhorias geradas.
</summary>
"""

import subprocess
import sys
from pathlib import Path
from harness import main


def _setup_repo(tmp_path: Path) -> Path:
    """
    <summary>
    Cria um repositório Git limpo com commit inicial e arquivo .gitignore padrão.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    <returns>Caminho absoluto do repositório criado.</returns>
    """
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "cli@evoharness.local"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "EvoHarness CLI"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".harness/\nagent_sim.py\nverify_sim.py\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Projeto Alvo\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "chore: init"], cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


def test_cli_run_and_audit_end_to_end(tmp_path: Path) -> None:
    """
    <summary>
    Executa o fluxo completo via CLI:
    1) Lê configurações de .harness/config.yaml;
    2) Executa uma tarefa via --task com verificação determinística;
    3) Roda o subcomando audit e confirma a geração de .harness/improvements.md.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    repo = _setup_repo(tmp_path)

    agent_script = repo / "agent_sim.py"
    agent_script.write_text(
        "from pathlib import Path\n"
        "Path('hello.py').write_text('def greet() -> str:\\n    return \"ok\"\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )

    verify_script = repo / "verify_sim.py"
    verify_script.write_text(
        "from hello import greet\n"
        "assert greet() == 'ok'\n",
        encoding="utf-8",
    )

    harness_dir = repo / ".harness"
    harness_dir.mkdir(parents=True, exist_ok=True)
    (harness_dir / "config.yaml").write_text(
        f'agent_cmd: \'"{sys.executable}" agent_sim.py "{{prompt_file}}"\'\n'
        "max_retries: 2\n"
        "max_context_chars: 12000\n"
        "auto_commit: true\n",
        encoding="utf-8",
    )

    exit_run = main(
        [
            "run",
            "--repo",
            str(repo),
            "--task",
            "Criar função greet em hello.py",
            "--verify",
            f'"{sys.executable}" verify_sim.py',
        ]
    )
    assert exit_run == 0
    assert (repo / "hello.py").exists()
    assert (harness_dir / "run_log.json").exists()

    exit_audit = main(["audit", "--repo", str(repo)])
    assert exit_audit == 0
    improvements = harness_dir / "improvements.md"
    assert improvements.exists()
    assert "Execução Limpa" in improvements.read_text(encoding="utf-8")


def test_cli_speckit_file_runs_matching_verification_once(tmp_path):
    repo = _setup_repo(tmp_path)
    feature = repo / "specs"
    feature.mkdir()
    (feature / "tasks.md").write_text("- [ ] T01 Smoke test\n", encoding="utf-8")
    (repo / "agent_sim.py").write_text("pass\n", encoding="utf-8")
    (repo / "verify_sim.py").write_text(
        "from pathlib import Path\n"
        "marker = Path('.harness/verified')\n"
        "assert not marker.exists(), 'verification ran more than once'\n"
        "marker.touch()\n",
        encoding="utf-8",
    )
    verify = f'"{sys.executable}" verify_sim.py'
    (repo / ".harness").mkdir()
    (repo / ".harness/config.yaml").write_text(
        f"""agent_cmd: '"{sys.executable}" agent_sim.py "{{prompt_file}}"'\n"""
        f"""verify_suite: '{verify}'\n"""
        "max_retries: 1\n",
        encoding="utf-8",
    )

    assert main(["run", "--repo", str(repo), "--speckit", "specs/tasks.md", "--verify", verify]) == 0
    assert (repo / ".harness/verified").exists()


def test_cli_audit_use_llm_invokes_configured_agent(tmp_path):
    (tmp_path / ".harness").mkdir()
    (tmp_path / ".harness/run_log.json").write_text("{}", encoding="utf-8")
    (tmp_path / "agent_sim.py").write_text(
        "from pathlib import Path\n"
        "import sys\n"
        "assert Path(sys.argv[1]).read_text(encoding='utf-8').strip()\n"
        "print('LLM smoke report')\n",
        encoding="utf-8",
    )
    (tmp_path / ".harness/config.yaml").write_text(
        f"""agent_cmd: '"{sys.executable}" agent_sim.py "{{prompt_file}}"'\n""",
        encoding="utf-8",
    )

    assert main(["audit", "--repo", str(tmp_path), "--use-llm"]) == 0
    assert (tmp_path / ".harness/improvements.md").read_text(encoding="utf-8") == "LLM smoke report\n"
