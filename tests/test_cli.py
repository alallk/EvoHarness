"""
<summary>
Testes de integração de ponta a ponta para a CLI unificada (harness.py).
Valida os subcomandos run (via --task e --speckit com .harness/config.yaml)
e audit, verificando exit codes, commits automáticos, telemetria e melhorias geradas.
</summary>
"""

import json
import os
import subprocess
import sys
from pathlib import Path
import pytest

from harness import _build_run_config, build_parser, main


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


def test_cli_run_and_audit_end_to_end(tmp_path: Path, capsys) -> None:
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
    output = capsys.readouterr().out
    milestones = ["Tarefa 1/1", "Tentativa 1/2", "Executando agente", "Validando (acceptance)",
                  "Criando checkpoint Git", "Concluído"]
    positions = [output.index(milestone) for milestone in milestones]
    assert positions == sorted(positions)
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


def test_cli_speckit_without_path_uses_project_resolver(tmp_path, capsys):
    script = tmp_path / ".specify/scripts/python/check_prerequisites.py"
    script.parent.mkdir(parents=True)
    script.write_text(
        "import json, sys\n"
        "assert sys.argv[1:] == ['--json', '--paths-only']\n"
        "print(json.dumps({'TASKS': 'specs/feature/tasks.md'}))\n",
        encoding="utf-8",
    )
    tasks = tmp_path / "specs/feature/tasks.md"
    tasks.parent.mkdir(parents=True)
    tasks.write_text("- [x] T01 Concluída\n", encoding="utf-8")

    assert main(["run", "--repo", str(tmp_path), "--speckit"]) == 0
    output = capsys.readouterr().out
    assert str(tasks) in output
    assert "0 tarefa(s) pendente(s)" in output
    assert not (script.parent / "__pycache__").exists()

    tasks.unlink()
    assert main(["run", "--repo", str(tmp_path), "--speckit"]) == 1
    assert str(tasks) in capsys.readouterr().err


@pytest.mark.parametrize("verify_exit", [0, 1])
def test_speckit_batch_updates_only_approved_task_without_commit(tmp_path, verify_exit):
    tasks = tmp_path / "tasks.md"
    original = (
        b"# Checklist\r\n- [ ] Revisar\r\n"
        b"#### T-001: Servidor\r\n- [ ] Iniciar\r\n- [ ] Testar\r\n"
        b"#### T-002: Cliente\r\n- [ ] Criar"
    )
    tasks.write_bytes(original)
    (tmp_path / "agent.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "verify.py").write_text(f"raise SystemExit({verify_exit})\n", encoding="utf-8")

    assert main([
        "run", "--repo", str(tmp_path), "--speckit", "tasks.md", "--batch-size", "1",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" verify.py',
        "--max-retries", "1", "--no-commit", "--no-rollback",
    ]) == verify_exit
    expected = original if verify_exit else original.replace(
        b"- [ ] Iniciar\r\n- [ ] Testar", b"- [x] Iniciar\r\n- [x] Testar"
    )
    assert tasks.read_bytes() == expected


def test_speckit_recovers_after_agent_timeout_and_logs_stage_timings(tmp_path):
    repo = _setup_repo(tmp_path)
    tasks = repo / "tasks.md"
    tasks.write_text("- [ ] T001 Criar resultado\n", encoding="utf-8")
    (repo / "verify.py").write_text(
        "from pathlib import Path\n"
        "assert Path('result').exists(), 'resultado ausente'\n",
        encoding="utf-8",
    )
    (repo / "agent.py").write_text(
        "from pathlib import Path\nimport sys, time\n"
        "assert 'resultado ausente' in Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "Path('result').touch()\ntime.sleep(10)\n",
        encoding="utf-8",
    )
    args = [
        "run", "--repo", str(repo), "--speckit", "tasks.md", "--batch-size", "1",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" verify.py',
        "--timeout", "2", "--max-retries", "1", "--no-commit", "--no-rollback",
    ]

    assert main(args) == 0
    assert tasks.read_text(encoding="utf-8").startswith("- [x]")
    log_path = repo / ".harness/run_log.json"
    result = json.loads(log_path.read_text(encoding="utf-8"))["results"][0]
    attempt = result["attempts"][0]
    assert attempt["agent_exit_code"] == 124
    assert attempt["agent_duration_sec"] > 0
    assert attempt["validation_durations_sec"]["acceptance"] >= 0

    tasks.write_text("- [ ] T001 Criar resultado\n", encoding="utf-8")
    assert main(args) == 0
    result = json.loads(log_path.read_text(encoding="utf-8"))["results"][0]
    assert result["attempts"] == []
    assert result["preflight_durations_sec"]["acceptance"] >= 0
    assert tasks.read_text(encoding="utf-8").startswith("- [x]")


def test_cli_keeps_running_when_agent_output_cannot_be_encoded(tmp_path):
    (tmp_path / "agent.py").write_text(
        "import sys\nsys.stdout.buffer.write(bytes.fromhex('e286920a'))\n",
        encoding="utf-8",
    )
    cli = Path(__file__).resolve().parents[1] / "harness.py"
    result = subprocess.run(
        [
            sys.executable, str(cli), "run", "--repo", str(tmp_path), "--task", "Teste",
            "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
            "--no-commit", "--no-rollback",
        ],
        capture_output=True, encoding="ascii",
        env={**os.environ, "PYTHONIOENCODING": "ascii:strict"},
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert r"\u2192" in result.stdout
    assert (tmp_path / ".harness/run_log.json").exists()


def test_speckit_batch_preview_selects_prerequisites_before_dependents(tmp_path, capsys):
    tasks = tmp_path / "tasks.md"
    tasks.write_text(
        "# Checklist geral\n"
        "- [ ] Esta revisão não é uma tarefa de implementação\n"
        "#### T-040: Finalizar\n- [ ] Finalizar a partida\n"
        "#### T-010: Preparar\n- [x] Criar estrutura\n- [ ] Configurar o servidor\n"
        "#### T-020: Iniciar\n- [ ] Iniciar a partida\n"
        "#### T-030: Jogar\n- [ ] Implementar movimento\n"
        "## Dependências\n"
        "T-010...T-030 → T-040\n",
        encoding="utf-8",
    )

    assert main(["run", "--repo", str(tmp_path), "--speckit", "tasks.md",
                 "--batch-size", "3", "--plan-only"]) == 0

    output = capsys.readouterr().out
    assert [line.strip() for line in output.splitlines() if line.startswith("  ")] == [
        "[T-010] Preparar", "[T-020] Iniciar", "[T-030] Jogar",
    ]
    assert not (tmp_path / ".harness").exists()


@pytest.mark.parametrize(
    ("yaml_limits", "flags", "expected"),
    [
        ("", [], (9, 3)),
        ("max_retries: null\nmax_restarts: ''\n", [], (9, 3)),
        ("max_restarts: 0\n", [], (9, 0)),
        ("max_retries: 2\nmax_restarts: 1\n", ["--max-retries", "4", "--max-restarts", "0"], (4, 0)),
    ],
)
def test_run_retry_limits_use_defaults_when_omitted(tmp_path, yaml_limits, flags, expected):
    config = tmp_path / ".harness/config.yaml"
    config.parent.mkdir()
    config.write_text("agent_cmd: fake-agent\n" + yaml_limits, encoding="utf-8")
    args = build_parser().parse_args(["run", "--task", "Teste", *flags])

    run_config = _build_run_config(args, tmp_path)

    assert (run_config.max_retries, run_config.max_restarts) == expected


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
