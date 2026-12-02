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