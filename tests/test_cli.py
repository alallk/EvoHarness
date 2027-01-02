"""
<summary>
Testes de integração de ponta a ponta para a CLI unificada (harness.py).
Valida os subcomandos run (via --task e --speckit com .harness/config.yaml)
e audit, verificando exit codes, commits automáticos, telemetria e melhorias geradas.
</summary>
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
import pytest

from adapters.speckit_batch import SpecKitProgress
from harness import _build_run_config, build_parser, main
from core.models import RunConfig
from core.harness_files import project_run_lock
from core.loop import OrchestratorLoop
from core.telemetry import TelemetryStore


def test_ctrl_c_stops_agent_tree_and_saves_speckit_progress(tmp_path, monkeypatch, capsys):
    tasks = tmp_path / "tasks.md"
    tasks.write_text("- [ ] T001 Primeira\n- [ ] T002 Segunda\n- [ ] T003 Terceira\n", encoding="utf-8")
    checks = tmp_path / "tests" / "acceptance"
    checks.mkdir(parents=True)
    (tmp_path / "specs").mkdir()
    spec = tmp_path / "specs/spec.md"
    spec.write_text("requisito local", encoding="utf-8")
    (checks / "T001.py").write_text("pass\n", encoding="utf-8")
    (checks / "T002.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "from pathlib import Path\n"
        "import subprocess, sys\n"
        "Path('draft.txt').write_text('trabalho parcial')\n"
        "Path('tasks.md').write_text('alteracao indevida')\n"
        "Path('specs/spec.md').write_text('alteracao indevida')\n"
        "subprocess.run([sys.executable, 'child.py'], check=True)\n",
        encoding="utf-8",
    )
    (tmp_path / "child.py").write_text(
        "import time\nfrom pathlib import Path\n"
        "print('filho pronto', flush=True)\n"
        "time.sleep(2)\n"
        "Path('child-survived').touch()\n",
        encoding="utf-8",
    )

    child_started = []

    def interrupt_on_child_output(self, line):
        if line == "filho pronto":
            child_started.append(time.monotonic())
            signal.raise_signal(signal.SIGINT)

    monkeypatch.setattr(OrchestratorLoop, "_report_agent_output", interrupt_on_child_output)
    assert main([
        "run", "--repo", str(tmp_path), "--speckit", "tasks.md", "--no-commit",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
    ]) == 130

    assert tasks.read_text(encoding="utf-8") == "- [x] T001 Primeira\n- [ ] T002 Segunda\n- [ ] T003 Terceira\n"
    assert (tmp_path / "draft.txt").read_text() == "trabalho parcial"
    assert spec.read_text(encoding="utf-8") == "requisito local"
    log = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))
    assert [(result["task_id"], result["status"]) for result in log["results"]] == [
        ("T001", "PASSED"), ("T002", "INTERRUPTED"),
    ]
    assert log["summary"]["interrupted_tasks"] == 1
    output = capsys.readouterr().out
    assert "Execução interrompida pelo usuário" in output
    assert "1 tarefa(s) ainda não executada(s)" in output
    with project_run_lock(tmp_path):
        pass
    time.sleep(max(0, child_started[0] + 2.2 - time.monotonic()))
    assert not (tmp_path / "child-survived").exists()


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


@pytest.mark.parametrize("desktop_run_id", [
    "527b855c-1b3b-43da-86a8-a6f3cc0a697a",
    "invalid-round-id",
])
def test_desktop_round_id_is_validated_and_consumed(tmp_path, monkeypatch, desktop_run_id):
    variable = "EVOHARNESS_DESKTOP_RUN_ID"
    monkeypatch.setenv(variable, desktop_run_id)
    check = tmp_path / "verify_sim.py"
    check.write_text(f"import os\nassert {variable!r} not in os.environ\n", encoding="utf-8")

    assert main([
        "run", "--repo", str(tmp_path), "--task", "Verify Desktop correlation",
        "--verify", f'"{sys.executable}" "{check}"', "--no-tdd", "--no-isolated", "--no-commit",
        "--agent-cmd", f'"{sys.executable}" "{check}"',
    ]) == 0
    report = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))
    assert report["summary"]["passed_tasks"] == 1
    if desktop_run_id == "invalid-round-id":
        assert "desktop_run_id" not in report
    else:
        assert report["desktop_run_id"] == desktop_run_id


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
    assert (feature / "tasks.md").read_text(encoding="utf-8").startswith("- [x]")
    assert main(["run", "--repo", str(repo), "--speckit", "specs/tasks.md", "--verify", verify]) == 0


def test_cli_speckit_without_path_uses_project_resolver(tmp_path, capsys):
    script = tmp_path / ".specify/scripts/python/check_prerequisites.py"
    script.parent.mkdir(parents=True)
    script.write_text(
        "import json, sys\n"
        "assert sys.argv[1:] == ['--json', '--paths-only']\n"
        "print(json.dumps({'FEATURE_DIR': 'specs/feature', 'TASKS': 'specs/feature/tasks.md'}))\n",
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

    root_tasks = tmp_path / "specs/tasks.md"
    root_tasks.write_text("- [ ] T02 Outra lista\n", encoding="utf-8")
    tasks.unlink()
    assert main(["run", "--repo", str(tmp_path), "--speckit"]) == 1
    assert str(tasks) in capsys.readouterr().err
    script.write_text(
        """print('{"FEATURE_DIR": "specs", "TASKS": "specs/tasks.md"}')\n""",
        encoding="utf-8",
    )
    assert main(["run", "--repo", str(tmp_path), "--speckit", "--batch-size", "1", "--plan-only"]) == 1
    assert "fora da lista de tarefas da feature" in capsys.readouterr().err
    assert root_tasks.read_text(encoding="utf-8") == "- [ ] T02 Outra lista\n"


def test_speckit_resumes_using_the_official_checklist(tmp_path, capsys):
    tasks = tmp_path / "specs/tasks.md"
    tasks.parent.mkdir()
    original = b"\xef\xbb\xbf- [ ] T001 Primeiro\r\n- [ ] T002 Segundo\n\r\nT001 -> T002"
    tasks.write_bytes(original)
    args = [
        "run", "--repo", str(tmp_path), "--speckit", "specs/tasks.md", "--batch-size", "1",
        "--agent-cmd", "agent-not-needed {prompt_file}", "--verify", f'"{sys.executable}" -c "pass"',
        "--no-commit", "--no-rollback",
    ]

    assert main(args) == 0
    assert "Tarefa 1/1 [T001] aprovada" in capsys.readouterr().out
    assert tasks.read_bytes() == original.replace(b"[ ]", b"[x]", 1)
    assert main(args) == 0
    assert "Tarefa 1/1 [T002] aprovada" in capsys.readouterr().out
    assert main(args) == 0
    assert "Nenhuma tarefa pendente" in capsys.readouterr().out
    assert tasks.read_bytes() == original.replace(b"[ ]", b"[x]")
    assert list(tasks.parent.iterdir()) == [tasks]


def test_speckit_syncs_legacy_approval_without_running_agent(tmp_path):
    tasks = tmp_path / "specs/feature/tasks.md"
    tasks.parent.mkdir(parents=True)
    original = b"- [ ] T001 Primeiro\r\n"
    tasks.write_bytes(original)
    progress = SpecKitProgress(tmp_path, tasks)
    progress.path.parent.mkdir()
    progress.path.write_text(json.dumps({
        str(tasks): {"revision": progress.revision, "completed": ["T001"]},
    }), encoding="utf-8")
    args = ["run", "--repo", str(tmp_path), "--speckit", str(tasks), "--batch-size", "1"]

    assert main([*args, "--plan-only"]) == 0
    assert tasks.read_bytes() == original
    assert main(args) == 0
    assert tasks.read_bytes() == original.replace(b"[ ]", b"[x]")
    assert not (tmp_path / ".harness/run_log.json").exists()


@pytest.mark.parametrize("verify_exit", [0, 1])
@pytest.mark.parametrize("batch_flags", [[], ["--batch-size", "1"]])
def test_speckit_group_marks_only_approved_task(tmp_path, verify_exit, batch_flags):
    tasks = tmp_path / "tasks.md"
    original = (
        b"# Checklist\r\n- [ ] Revisar\r\n"
        b"#### T-001: Servidor\r\n- [ ] Iniciar\r\n- [ ] Testar\r\n"
        b"#### T-002: Cliente\r\n- [ ] Criar"
    )
    tasks.write_bytes(original)
    if not batch_flags:
        original = original.replace(b"- [ ] Criar", b"- [x] Criar")
        tasks.write_bytes(original)
    (tmp_path / "agent.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "verify.py").write_text(f"raise SystemExit({verify_exit})\n", encoding="utf-8")

    assert main([
        "run", "--repo", str(tmp_path), "--speckit", "tasks.md", *batch_flags,
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" verify.py',
        "--max-retries", "1", "--no-commit", "--no-rollback",
    ]) == verify_exit
    expected = original if verify_exit else original.replace(b"[ ] Iniciar", b"[x] Iniciar").replace(
        b"[ ] Testar", b"[x] Testar",
    )
    assert tasks.read_bytes() == expected
    state = tmp_path / ".harness/speckit-progress.json"
    if verify_exit:
        assert not state.exists()
    else:
        progress = json.loads(state.read_text(encoding="utf-8"))
        assert next(iter(progress.values()))["completed"] == ["T-001"]


@pytest.mark.parametrize(("extra_yaml", "timeout_args", "expected"), [
    ({}, [], 180),
    ({"extend_timeout_sec": 30}, [], 210),
    ({"extend_timeout_sec": 30}, ["--extend-timeout", "60"], 240),
    ({"extend_timeout_sec": 30}, ["--extend-timeout", "0"], 180),
    ({"extend_timeout_sec": 30}, ["--timeout", "90", "--extend-timeout", "60"], 150),
])
def test_extend_timeout_combines_with_config_or_cli_limit(tmp_path, extra_yaml, timeout_args, expected):
    args = build_parser().parse_args(["run", "--task", "Exemplo", *timeout_args])
    config = _build_run_config(args, tmp_path, {"agent_cmd": "agent", "timeout_sec": 180, **extra_yaml})
    assert config.timeout_sec == expected


def test_extend_timeout_rejects_negative_seconds(tmp_path):
    args = build_parser().parse_args(["run", "--task", "Exemplo", "--extend-timeout", "-1"])
    with pytest.raises(ValueError, match="--extend-timeout"):
        _build_run_config(args, tmp_path, {"agent_cmd": "agent"})


@pytest.mark.parametrize("limit", [0, -1, True, "500", None])
def test_envelope_limit_rejects_values_that_are_not_positive_integers(tmp_path, limit):
    args = build_parser().parse_args(["run", "--task", "Exemplo"])
    with pytest.raises(ValueError, match="max_envelope_text_chars"):
        _build_run_config(args, tmp_path, {"agent_cmd": "agent", "max_envelope_text_chars": limit})


def test_run_rejects_an_unsupported_locale_before_creating_execution(tmp_path, capsys):
    config = tmp_path / "evo.yaml"
    config.write_text("locale: fr\n", encoding="utf-8")

    assert main(["run", "--repo", str(tmp_path), "--config", str(config), "--task", "Exemplo"]) == 1
    assert "locale must be pt-BR or en" in capsys.readouterr().err
    assert not (tmp_path / ".harness").exists()


def test_run_uses_yaml_defaults_and_cli_overrides_without_rewriting_yaml(tmp_path, capsys):
    tasks = tmp_path / "tasks.md"
    tasks.write_text("- [ ] T001 Primeira\n- [ ] T002 Segunda\n", encoding="utf-8")
    settings = tmp_path / ".harness" / "config.yaml"
    settings.parent.mkdir()
    original = (
        "agent_cmd: nao-executado\n"
        f"""verify: '"{sys.executable}" check.py'\n"""
        "timeout_sec: 10\nextend_timeout_sec: 5\n"
        "batch_size: 1\nplan_only: true\nauto_commit: false\n"
    ).encode("utf-8")
    settings.write_bytes(original)
    (tmp_path / "check.py").write_text("pass\n", encoding="utf-8")
    args = ["run", "--repo", str(tmp_path), "--speckit", "tasks.md"]

    assert main(args) == 0
    preview = capsys.readouterr().out
    assert "[T001]" in preview and "[T002]" not in preview
    assert not (settings.parent / "run_log.json").exists()

    assert main([*args, "--no-plan-only", "--batch-size", "2", "--extend-timeout", "0"]) == 0
    log = json.loads((settings.parent / "run_log.json").read_text(encoding="utf-8"))
    assert log["config"]["timeout_sec"] == 10
    assert [item["status"] for item in log["results"]] == ["PASSED", "PASSED"]
    assert settings.read_bytes() == original


@pytest.mark.parametrize(("restart_yaml", "expected_restarts", "expected_limit"), [
    ("agent_restart: true\n", 1, 1),
    ("agent_restart: true\nmax_agent_restarts: 2\n", 2, 2),
    ("agent_restart: true\nmax_agent_restarts: 0\n", 0, 0),
    ("agent_restart_once: true\nagent_restart: false\nmax_agent_restarts: 2\n", 0, 2),
])
def test_agent_restart_limit_from_yaml_rechecks_task_and_preserves_work(
    tmp_path, restart_yaml, expected_restarts, expected_limit,
):
    settings = tmp_path / ".harness/config.yaml"
    settings.parent.mkdir()
    settings.write_text(
        f"config_schema_version: 1\n{restart_yaml}"
        "max_retries: 1\nmax_restarts: 0\nauto_commit: false\nrollback_on_fail: false\n",
        encoding="utf-8",
    )
    (tmp_path / "draft.txt").write_text("alteracao local", encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "assert Path('draft.txt').read_text() == 'alteracao local'\n"
        "if 'EVOHARNESS_RESTART_TASK' not in prompt:\n"
        "    Path('done').touch()\n"
        "print('EVOHARNESS_RESTART_TASK')\n",
        encoding="utf-8",
    )
    (tmp_path / "check.py").write_text(
        "from pathlib import Path\n"
        "with Path('.harness/checks').open('a') as log: log.write('1\\n')\n"
        "assert Path('done').exists()\n",
        encoding="utf-8",
    )
    assert main([
        "run", "--repo", str(tmp_path), "--task", "Teste de reinício",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" check.py',
    ]) == 0
    data = json.loads((settings.parent / "run_log.json").read_text(encoding="utf-8"))
    result, = data["results"]
    assert data["config"]["max_agent_restarts"] == expected_limit
    assert [attempt["stage_failed"] for attempt in result["attempts"]] == ["agent_restart"] * expected_restarts + [""]
    assert (settings.parent / "checks").read_text().splitlines() == ["1"] * (expected_restarts + 2)


@pytest.mark.parametrize(("limit", "leaf_fails", "expected"), [
    (2, False, 0), (1, False, 1), (2, True, 1), (0, False, 1),
])
def test_internal_prerequisites_restart_parent_and_share_limit(tmp_path, limit, leaf_fails, expected):
    settings = tmp_path / ".harness/config.yaml"
    settings.parent.mkdir()
    settings.write_text(
        f"config_schema_version: 1\nmax_internal_tasks: {limit}\n"
        "max_retries: 1\nmax_restarts: 0\nauto_commit: false\nrollback_on_fail: false\n",
        encoding="utf-8",
    )
    tasks = tmp_path / "tasks.md"
    original = "- [ ] T001 Entregar resultado\n"
    tasks.write_text(original, encoding="utf-8")
    (tmp_path / "check.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "step = sys.argv[1]\n"
        "with Path('.harness/trace').open('a') as log: log.write(f'check {step}\\n')\n"
        "assert Path(step).is_file(), f'{step} pendente'\n"
        "print(f'{step} verificado')\n",
        encoding="utf-8",
    )
    (tmp_path / "agent.py").write_text(
        "import json, re, sys\nfrom pathlib import Path\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "task = re.search(r'\\[(T001(?:-I\\d+)*)\\]', prompt).group(1)\n"
        "step = ['parent', 'child', 'leaf'][task.count('-I')]\n"
        "with Path('.harness/trace').open('a') as log: log.write(f'agent {step}\\n')\n"
        "dependency = {'parent': 'child', 'child': 'leaf'}.get(step)\n"
        "if dependency and not Path(dependency).exists():\n"
        "    payload = dict(title=dependency, objective=f'Criar {dependency}', reason='Pre-requisito',\n"
        "                   criterion_id='objetivo', acceptance_cmd=f'\"{sys.executable}\" check.py {dependency}')\n"
        "    print('EVOHARNESS_INTERNAL_TASK ' + json.dumps(payload))\n"
        f"elif step != 'leaf' or not {leaf_fails!r}:\n"
        "    if dependency: assert 'Internal task' in prompt and 'Acceptance command' in prompt\n"
        "    Path(step).touch()\n",
        encoding="utf-8",
    )
    assert main([
        "run", "--repo", str(tmp_path), "--speckit", "tasks.md",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" check.py parent',
    ]) == expected
    data = json.loads((settings.parent / "run_log.json").read_text(encoding="utf-8"))
    result, = data["results"]
    assert result["task_id"] == "T001"
    accepted = [item for item in result["attempts"] if item["stage_failed"] == "internal_task_requested"]
    assert len(accepted) == limit
    trace = (settings.parent / "trace").read_text().splitlines()
    if expected == 0:
        assert [line for line in trace if line.startswith("agent")] == [
            "agent parent", "agent child", "agent leaf", "agent child", "agent parent",
        ]
        assert trace.count("check parent") == trace.count("check child") == 3
        assert result["criteria_results"][0]["output"] == "parent verificado"
        internal = [item for item in result["attempts"] if item["phase"] == "internal_task"]
        assert [item["criteria_results"][0]["output"] for item in internal] == [
            "leaf verificado", "child verificado",
        ]
        assert tasks.read_text(encoding="utf-8") == original.replace("[ ]", "[x]", 1)
    else:
        assert result["status"] == "BLOCKED"
        assert trace.count("agent parent") == 1
        assert tasks.read_text(encoding="utf-8") == original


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

    revised = "# Documentação revisada\n- [ ] T001 Criar resultado\n"
    tasks.write_text(revised, encoding="utf-8")
    assert main(args) == 0
    result = json.loads(log_path.read_text(encoding="utf-8"))["results"][0]
    assert result["attempts"] == []
    assert result["preflight_durations_sec"]["acceptance"] >= 0
    assert tasks.read_text(encoding="utf-8") == revised.replace("[ ]", "[x]")


@pytest.mark.parametrize("errors", ["strict", "surrogateescape"])
def test_cli_keeps_running_when_agent_output_cannot_be_encoded(tmp_path, errors):
    (tmp_path / "agent.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.stdout.buffer.write(bytes.fromhex('e286920a'))\nPath('ready').touch()\n",
        encoding="utf-8",
    )
    (tmp_path / "verify.py").write_text("from pathlib import Path\nassert Path('ready').exists()\n", encoding="utf-8")
    cli = Path(__file__).resolve().parents[1] / "harness.py"
    result = subprocess.run(
        [
            sys.executable, str(cli), "run", "--repo", str(tmp_path), "--task", "Teste",
            "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
            "--verify", f'"{sys.executable}" verify.py',
            "--no-commit", "--no-rollback",
        ],
        capture_output=True, encoding="ascii",
        env={**os.environ, "PYTHONIOENCODING": f"ascii:{errors}"},
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert r"\u2192" in result.stdout
    assert (tmp_path / ".harness/run_log.json").exists()


def test_backlog_contract_retries_with_specific_criterion_evidence(tmp_path):
    backlog = tmp_path / "backlog.yaml"
    (tmp_path / "check.py").write_text(
        "from pathlib import Path\nimport sys\n"
        "answer = Path('answer.txt')\n"
        "if sys.argv[1] == 'result': assert answer.exists() and answer.read_text() == '42', 'esperado 42'\n"
        "else: print('comportamento preservado')\n",
        encoding="utf-8",
    )
    backlog.write_text(
        "tasks:\n"
        "  - id: T001\n"
        "    objective: Produzir o resultado solicitado\n"
        "    preserve: [Manter a entrada existente]\n"
        "    out_of_scope: [Redesenhar a interface]\n"
        "    criteria:\n"
        "      - id: result\n"
        "        description: Salvar o valor 42\n"
        f"        acceptance_cmd: '\"{sys.executable}\" check.py result'\n"
        "      - id: compatibility\n"
        "        description: Preservar comportamento existente\n"
        f"        acceptance_cmd: '\"{sys.executable}\" check.py compatibility'\n",
        encoding="utf-8",
    )
    (tmp_path / "agent.py").write_text(
        "from pathlib import Path\nimport sys\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "assert '[result]' in prompt and 'esperado 42' in prompt\n"
        "assert 'Manter a entrada existente' in prompt and 'Redesenhar a interface' in prompt\n"
        "Path('answer.txt').write_text('42')\n",
        encoding="utf-8",
    )
    assert main([
        "run", "--repo", str(tmp_path), "--tasks-file", str(backlog),
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"', "--no-commit", "--no-rollback",
    ]) == 0
    result = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))["results"][0]
    assert result["contract"]["criteria"][0]["origin"]["location"] == "tasks[0].criteria[0]"
    assert [item["status"] for item in result["preflight_criteria_results"]] == ["FAILED", "PASSED"]
    assert [item["status"] for item in result["criteria_results"]] == ["PASSED", "PASSED"]
    assert result["criteria_results"][1]["output"] == "comportamento preservado"


def test_speckit_blocks_when_one_criterion_has_no_evidence(tmp_path, capsys):
    tasks = tmp_path / "specs/tasks.md"
    tasks.parent.mkdir()
    original = (
        "- [ ] T001 Calcular resultado\n"
        "  - Aceite [C01]: Valor correto\n"
        "  - Aceite [C02]: Interface preservada\n"
        "- [ ] T002 Próxima tarefa\n"
    )
    tasks.write_text(original, encoding="utf-8")
    checks = tmp_path / "tests/acceptance"
    checks.mkdir(parents=True)
    (checks / "T001-C01.py").write_text("print('valor comprovado')\n", encoding="utf-8")
    args = [
        "run", "--repo", str(tmp_path), "--speckit", "specs/tasks.md", "--batch-size", "1",
        "--agent-cmd", "agent-not-needed {prompt_file}", "--no-commit", "--no-rollback",
    ]
    assert main(args) == 1
    data = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))
    result = data["results"][0]
    assert data["summary"]["blocked_tasks"] == 1
    assert result["status"] == "BLOCKED"
    assert result["attempts"] == []
    assert [(item["criterion_id"], item["status"]) for item in result["criteria_results"]] == [
        ("C01", "PASSED"), ("C02", "INCONCLUSIVE"),
    ]
    assert result["contract"]["criteria"][1]["origin"]["line"] == 3
    assert not (tmp_path / ".harness/speckit-progress.json").exists()
    assert "[C02] inconclusivo" in capsys.readouterr().out

    (checks / "T001-C02.py").write_text("raise SystemExit(2)\n", encoding="utf-8")
    assert main(args) == 1
    result = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))["results"][0]
    assert result["status"] == "BLOCKED"
    assert result["criteria_results"][1]["exit_code"] == 2
    assert [attempt["phase"] for attempt in result["attempts"]] == ["diagnostic"]

    (checks / "T001-C02.py").write_text("print('interface comprovada')\n", encoding="utf-8")
    assert main(args) == 0
    assert tasks.read_text(encoding="utf-8") == original.replace("[ ]", "[x]", 1)
    assert (tmp_path / ".harness/speckit-progress.json").is_file()


def test_successful_regression_suite_does_not_replace_task_acceptance(tmp_path, capsys):
    assert main([
        "run", "--repo", str(tmp_path), "--task", "Entregar resultado",
        "--agent-cmd", "agent-not-needed {prompt_file}", "--verify-suite", f'"{sys.executable}" -c "pass"',
        "--no-commit", "--no-rollback",
    ]) == 1
    result = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))["results"][0]
    assert result["status"] == "BLOCKED"
    assert result["criteria_results"][0]["status"] == "INCONCLUSIVE"
    assert result["attempts"] == []
    assert "[objetivo] inconclusivo" in capsys.readouterr().out


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js indisponível")
@pytest.mark.parametrize("spec_kit", [True, False])
def test_discovers_acceptance_and_uses_failure_to_retry_with_or_without_speckit(tmp_path, spec_kit):
    repo = _setup_repo(tmp_path)
    tasks = repo / "tasks.md"
    original = "#### T-001: Calcular valor\n- [ ] Implementar o resultado\n"
    if spec_kit:
        tasks.write_text(original, encoding="utf-8")
    task_id = "T-001" if spec_kit else "T01"
    test_path = f"tests/{task_id}.test.js"
    constitution = repo / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("Regra exclusiva da integração.", encoding="utf-8")
    (repo / "package.json").write_text("{}", encoding="utf-8")
    test_code = (
        f"require('node:test')('{task_id}: resultado', () => {{ "
        "const assert = require('node:assert/strict'); "
        "assert.ok(require('node:fs').existsSync('calc.js'), 'resultado ausente'); "
        "assert.equal(require('../calc'), 42, 'resultado incorreto'); });"
    )
    (repo / "agent.py").write_text(
        "from pathlib import Path\n"
        "import sys\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        f"assert ('Regra exclusiva da integração.' in prompt) is {spec_kit!r}\n"
        "output = Path('calc.js')\n"
        "if 'Test-first phase' in prompt:\n"
        "    assert not output.exists()\n"
        f"    assert {test_path!r} in prompt\n"
        "    Path('tests').mkdir()\n"
        f"    Path({test_path!r}).write_text({test_code!r})\n"
        "elif output.exists():\n"
        "    assert 'resultado incorreto' in prompt\n"
        "    output.write_text('module.exports = 42;')\n"
        "else:\n"
        "    assert 'resultado ausente' in prompt\n"
        "    output.write_text('module.exports = 0;')\n",
        encoding="utf-8",
    )
    source = ["--speckit", "tasks.md"] if spec_kit else ["--task", "Implementar o resultado", "--tdd"]
    args = [
        "run", "--repo", str(repo), *source,
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--max-retries", "2", "--no-commit", "--no-rollback",
    ]
    assert main(args) == 0
    if spec_kit:
        assert tasks.read_text(encoding="utf-8") == original.replace("[ ]", "[x]")
    else:
        assert not tasks.exists()
    log_path = repo / ".harness/run_log.json"
    log = json.loads(log_path.read_text(encoding="utf-8"))
    attempts = log["results"][0]["attempts"]
    assert [attempt["phase"] for attempt in attempts] == ["test_first", "implementation", "implementation"]
    assert [attempt["passed"] for attempt in attempts] == [True, False, True]
    assert "red_check" in attempts[0]["validation_durations_sec"]
    assert log["summary"]["passed_by"]["after_retry"] == 1

    if spec_kit:
        tasks.write_text("# Documentação revisada\n" + original, encoding="utf-8")
    assert main(args) == 0
    log = json.loads(log_path.read_text(encoding="utf-8"))
    assert log["summary"]["passed_by"]["preflight"] == 1
    assert log["summary"]["total_attempts"] == 0


def test_speckit_keeps_task_pending_if_the_agent_produces_no_acceptance(tmp_path):
    tasks = tmp_path / "tasks.md"
    original = "- [ ] T001 Implementar resultado\n"
    tasks.write_text(original, encoding="utf-8")
    (tmp_path / "agent.py").write_text("pass\n", encoding="utf-8")
    assert main([
        "run", "--repo", str(tmp_path), "--speckit", "tasks.md",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--max-retries", "1", "--no-commit", "--no-rollback",
    ]) == 1
    assert tasks.read_text(encoding="utf-8") == original
    log = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))
    assert log["results"][0]["attempts"][0]["stage_failed"] == "acceptance"


def test_speckit_restores_checklist_if_worker_marks_it_early(tmp_path):
    tasks = tmp_path / "tasks.md"
    original = "- [ ] T001 Implementar resultado\n"
    tasks.write_text(original, encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "from pathlib import Path\n"
        "tasks = Path('tasks.md')\n"
        "tasks.write_text(tasks.read_text().replace('[ ]', '[x]'))\n",
        encoding="utf-8",
    )
    assert main([
        "run", "--repo", str(tmp_path), "--speckit", "tasks.md",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--max-retries", "1", "--no-commit", "--no-rollback",
    ]) == 1
    assert tasks.read_text(encoding="utf-8") == original
    log = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))
    assert log["results"][0]["attempts"][0]["stage_failed"] == "agent_scope"


@pytest.mark.parametrize("check_exit", [0, 1, 2])
def test_speckit_does_not_start_implementation_without_functional_failure(tmp_path, check_exit):
    tasks = tmp_path / "tasks.md"
    original = "- [ ] T001 Implementar resultado\n"
    tasks.write_text(original, encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "from pathlib import Path\n"
        "import sys\n"
        "prompt = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "assert 'Test-first phase' in prompt\n"
        "test = Path('tests/acceptance/T001.py')\n"
        "test.parent.mkdir(parents=True)\n"
        f"test.write_text('raise SystemExit({check_exit})')\n"
        f"if {check_exit} == 1: Path('implementation.txt').write_text('Prematuro')\n",
        encoding="utf-8",
    )
    assert main([
        "run", "--repo", str(tmp_path), "--speckit", "tasks.md",
        "--agent-cmd", f'"{sys.executable}" agent.py "{{prompt_file}}"',
        "--max-retries", "1", "--no-commit", "--no-rollback",
    ]) == 1
    assert tasks.read_text(encoding="utf-8") == original
    attempts = json.loads((tmp_path / ".harness/run_log.json").read_text(encoding="utf-8"))["results"][0]["attempts"]
    assert [attempt["phase"] for attempt in attempts] == ["test_first"]
    assert attempts[0]["passed"] is False
    if check_exit == 1:
        assert "implementation.txt" in attempts[0]["error_output"]
        assert attempts[0]["validation_durations_sec"] == {}
    else:
        assert "red_check" in attempts[0]["validation_durations_sec"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js indisponível")
def test_tap_acceptance_distinguishes_a_broken_node_test_from_an_assertion(tmp_path):
    runner = Path(__file__).resolve().parents[1] / "adapters/tap_acceptance.py"
    scenarios = tmp_path / "T001.test.js"
    scenarios.write_text(
        "const { describe, it } = require('node:test');\n"
        "const assert = require('node:assert/strict');\n"
        "describe('T001: suite', () => {\n"
        "  it('T001: assertion', () => assert.equal(1, 2));\n"
        "  it('T001: broken test', () => missingVariable);\n"
        "});\n",
        encoding="utf-8",
    )
    command = [
        sys.executable, str(runner), "--prefix", "T001:", "--assertion-code", "ERR_ASSERTION",
        "--", "node", "--test", "--test-reporter=tap", str(scenarios),
    ]
    broken = subprocess.run(command, cwd=tmp_path, capture_output=True)
    assert broken.returncode == 2
    scenarios.write_text(
        scenarios.read_text(encoding="utf-8").replace("  it('T001: broken test', () => missingVariable);\n", ""),
        encoding="utf-8",
    )
    red = subprocess.run(command, cwd=tmp_path, capture_output=True)
    assert red.returncode == 1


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
def test_clean_previews_and_removes_only_owned_archives_and_stale_temporaries(tmp_path, capsys):
    latest = TelemetryStore(tmp_path).save_run(RunConfig(), [])
    directory = latest.parent
    archive = next((directory / "runs").glob("*.json"))
    config = directory / "config.yaml"
    config.write_text("keep_runs: 0\n", encoding="utf-8")
    progress = directory / "speckit-progress.json"
    report = directory / "improvements.md"
    custom = directory / "runs/manual.json"
    recent = directory / ".evoharness-recent.tmp"
    for path in (progress, report, custom, recent):
        path.touch()
    stale = directory / ".evoharness-stale.tmp"
    stale.touch()
    old = time.time() - 25 * 3600
    os.utime(stale, (old, old))
    args = ["clean", "--repo", str(tmp_path)]
    assert main(args) == 0
    assert archive.name in capsys.readouterr().out
    assert archive.exists() and stale.exists()

    assert main([*args, "--apply"]) == 0
    assert not archive.exists() and not stale.exists()
    assert all(path.exists() for path in (latest, config, progress, report, custom, recent))
def test_run_rejects_second_process_and_releases_lock(tmp_path):
    cli = Path(__file__).resolve().parents[1] / "harness.py"
    command = [
        sys.executable, str(cli), "run", "--repo", str(tmp_path), "--task", "Teste",
        "--agent-cmd", "agent-not-needed {prompt_file}",
        "--verify", f'"{sys.executable}" -c "pass"', "--no-commit", "--no-rollback",
    ]
    with project_run_lock(tmp_path):
        second = subprocess.run(command, capture_output=True, timeout=10)
        assert second.returncode == 1
        assert b"ativa em" in second.stderr
        assert not (tmp_path / ".harness/run_log.json").exists()
    assert subprocess.run(command, capture_output=True, timeout=10).returncode == 0

def test_rollback_preserves_existing_index_worktree_and_untracked_files(tmp_path):
    repo = _setup_repo(tmp_path)
    path = repo / "README.md"
    path.write_text("staged", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
    path.write_text("unstaged", encoding="utf-8")
    (repo / "local.txt").write_text("local", encoding="utf-8")
    (repo / "agent_sim.py").write_text(
        "from pathlib import Path\nimport subprocess\n"
        "Path('.harness/agent-ran').touch()\n"
        "Path('README.md').write_text('agent')\n"
        "Path('local.txt').unlink()\n"
        "Path('new.txt').touch()\n"
        "subprocess.run(['git', 'add', 'README.md', 'new.txt'], check=True)\n",
        encoding="utf-8",
    )
    (repo / "verify_sim.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
    assert main([
        "run", "--repo", str(repo), "--task", "Edicao reprovada", "--no-isolated",
        "--no-commit", "--rollback", "--max-retries", "1", "--max-restarts", "0",
        "--agent-cmd", f'"{sys.executable}" agent_sim.py "{{prompt_file}}"',
        "--verify", f'"{sys.executable}" verify_sim.py',
    ]) == 1
    assert (repo / ".harness/agent-ran").exists()
    assert path.read_text() == "unstaged"
    assert subprocess.check_output(["git", "show", ":README.md"], cwd=repo, text=True) == "staged"
    assert (repo / "local.txt").read_text() == "local"
    assert not (repo / "new.txt").exists()
    assert subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True).splitlines() == ["README.md"]


@pytest.mark.parametrize("mode",[[],["--slice-context"],["--decompose"]])
def test_context_block_before_agent(tmp_path, capsys, mode):
    import re
    def git(*args):
        subprocess.run(["git",*args],cwd=tmp_path,check=True,capture_output=True)
    git("init")
    (tmp_path / "tasks.md").write_text("- [ ] T001 Implement a counter\n")
    (tmp_path / "agent.py").write_text("raise AssertionError('must not run')")
    git("add",".")
    git("-c","user.name=T","-c","user.email=t@example.org","commit","-qm","base")
    assert main(["run","--repo",str(tmp_path),"--speckit","tasks.md","--isolated",
                 "--no-decompose","--non-interactive","--max-context-chars","500",
                 "--agent-cmd",f'"{sys.executable}" agent.py "{{prompt_file}}"',*mode])==1
    output=capsys.readouterr().out
    record=json.loads((tmp_path/".harness/run_log.json").read_text(encoding="utf8"))
    result=record["results"][0]
    assert result["attempts"] and not any(a["agent_called"] for a in result["attempts"])
    assert "T001" in output and "--max-context-chars" in output and "run_log.json" in output
    assert "antes de chamar o agente" in output and "500" in output
    assert int(re.search(r"(\d+) caracteres obrigatórios",output)[1])>500
    assert result["diagnosis"]=="CONTEXT_LIMIT"
