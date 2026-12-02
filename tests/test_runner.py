"""
<summary>
Testes unitários para o adaptador AgentRunner (adapters/runner.py).
Valida a injeção de prompt via arquivo temporário ({prompt_file}), via argumento inline ({prompt}),
a limpeza automática de arquivos temporários e o tratamento de falhas ou templates inválidos.
</summary>
"""

import sys
from pathlib import Path
import pytest
from adapters.runner import AgentRunner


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