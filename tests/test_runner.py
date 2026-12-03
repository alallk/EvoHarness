"""
<summary>
Testes unitários para o adaptador AgentRunner (adapters/runner.py).
Valida a injeção de prompt via arquivo temporário ({prompt_file}), via argumento inline ({prompt}),
a limpeza automática de arquivos temporários e o tratamento de falhas ou templates inválidos.
</summary>
"""

import subprocess
import sys
import time
from pathlib import Path
import pytest
from adapters.runner import AgentRunner


@pytest.mark.parametrize("timed_out", [False, True])
def test_runner_captures_model_from_opencode_banner(tmp_path, monkeypatch, timed_out):
    banner = "\x1b[36m> build · qwen3.5-dev\x1b[0m"

    def run_shell(command, cwd, timeout, on_line):
        on_line(banner)
        if timed_out:
            raise subprocess.TimeoutExpired(command, timeout, output=banner)
        return subprocess.CompletedProcess(command, 0, stdout=banner)

    monkeypatch.setattr("adapters.runner.run_shell", run_shell)
    runner = AgentRunner(tmp_path, 'opencode run --standalone < "{prompt_file}"')

    result = runner.run("Teste")

    assert result.reported_model == "qwen3.5-dev"
    assert result.success is not timed_out


def test_runner_with_prompt_file_and_cleanup(tmp_path: Path) -> None:
    """
    <summary>
    Verifica se o runner cria o arquivo temporário com o prompt, executa o comando
    substituindo {prompt_file} e remove o arquivo temporário ao final.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    helper_script = tmp_path / "echo_agent.py"
    helper_script.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        "prompt_path = Path(sys.argv[1])\n"
        "print('LIDO:', prompt_path.read_text(encoding='utf-8'))\n",
        encoding="utf-8",
    )

    cmd = f'"{sys.executable}" "{helper_script}" "{{prompt_file}}"'
    runner = AgentRunner(tmp_path, cmd, timeout_sec=10)
    result = runner.run("Implementar rota /status")

    assert result.success is True
    assert result.exit_code == 0
    assert "LIDO: Implementar rota /status" in result.output

    leftover_files = list(tmp_path.glob("evoharness_prompt_*"))
    assert leftover_files == []


def test_runner_with_inline_prompt(tmp_path: Path) -> None:
    """
    <summary>
    Valida a substituição segura do placeholder inline {prompt} em comandos simples.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    helper_script = tmp_path / "inline_agent.py"
    helper_script.write_text(
        "import sys\nprint('INLINE:', sys.argv[1])\n",
        encoding="utf-8",
    )

    cmd = f'"{sys.executable}" "{helper_script}" "{{prompt}}"'
    runner = AgentRunner(tmp_path, cmd, timeout_sec=10)
    result = runner.run("Corrigir bug\ncom quebra de linha")

    assert result.success is True
    assert "INLINE: Corrigir bug com quebra de linha" in result.output


def test_runner_rejects_template_without_placeholder(tmp_path: Path) -> None:
    """
    <summary>
    Garante que o runner lance ValueError caso o template não declare {prompt_file} nem {prompt}.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    runner = AgentRunner(tmp_path, "opencode run sem-placeholder")
    with pytest.raises(ValueError):
        runner.run("qualquer coisa")


def test_runner_reports_stdout_before_process_exits(tmp_path):
    script = tmp_path / "agent.py"
    script.write_text(
        "import time\n"
        "from pathlib import Path\n"
        "print('pronto', flush=True)\n"
        "while not Path('received').exists():\n"
        "    time.sleep(0.01)\n"
        "print('finalizado', flush=True)\n",
        encoding="utf-8",
    )
    received = []

    def on_output(line):
        received.append(line)
        if line == "pronto":
            (tmp_path / "received").touch()

    command = f'"{sys.executable}" "{script}" "{{prompt_file}}"'
    result = AgentRunner(tmp_path, command, timeout_sec=5, on_output=on_output).run("Teste")

    assert result.success
    assert received == ["pronto", "finalizado"]


def test_runner_timeout_ends_shell_and_child_and_preserves_partial_output(tmp_path):
    child = tmp_path / "child.py"
    child.write_text(
        "import time\n"
        "from pathlib import Path\n"
        "print('filho iniciou', flush=True)\n"
        "time.sleep(3)\n"
        "Path('child-survived').touch()\n",
        encoding="utf-8",
    )
    parent = tmp_path / "parent.py"
    parent.write_text(
        "import subprocess, sys\n"
        "subprocess.run([sys.executable, 'child.py'], check=True)\n",
        encoding="utf-8",
    )
    command = f'"{sys.executable}" "{parent}" "{{prompt_file}}"'
    output = []
    start = time.monotonic()
    result = AgentRunner(tmp_path, command, timeout_sec=1, on_output=output.append).run("Teste")

    assert result.exit_code == 124
    assert result.duration_sec < 3
    assert "TIMEOUT" in result.output
    assert "filho iniciou" in result.output
    assert "filho iniciou" in output
    time.sleep(max(0, start + 3.5 - time.monotonic()))
    assert not (tmp_path / "child-survived").exists()
