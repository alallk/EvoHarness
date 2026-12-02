"""
<summary>
Testes unitários para o adaptador Verifier (adapters/verifier.py).
Valida truncamento de saídas extensas, captura de códigos de erro de comandos
e operações de checkpoint e rollback em repositórios Git temporários.
</summary>
"""

import subprocess
from pathlib import Path
from adapters.verifier import Verifier


def init_temp_git_repo(tmp_path: Path) -> Path:
    """
    <summary>
    Inicializa um repositório Git limpo em diretório temporário para isolamento dos testes.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    <returns>Caminho do repositório Git inicializado.</returns>
    """
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@evoharness.local"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "EvoHarness"], cwd=tmp_path, check=True)
    readme = tmp_path / "README.md"
    readme.write_text("# Init\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


def test_sanitize_output_truncates_middle() -> None:
    """
    <summary>
    Garante que saídas maiores que max_log_lines tenham o miolo omitido,
    mantendo o início e o fim do log intactos.
    </summary>
    """
    verifier = Verifier(Path("."), max_log_lines=6)
    raw = "\n".join([f"line {i}" for i in range(20)])
    sanitized = verifier.sanitize_output(raw)
    lines = sanitized.splitlines()

    assert len(lines) == 7
    assert lines[0] == "line 0"
    assert lines[1] == "line 1"
    assert "14 linhas omitidas" in lines[2]
    assert lines[-1] == "line 19"


def test_run_command_captures_pass_and_fail(tmp_path: Path) -> None:
    """
    <summary>
    Verifica se run_command identifica corretamente comandos bem-sucedidos e falhas.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    verifier = Verifier(tmp_path)

    ok_res = verifier.run_command('python -c "print(\'tudo certo\')"')
    assert ok_res.passed is True
    assert ok_res.exit_code == 0
    assert "tudo certo" in ok_res.output

    fail_res = verifier.run_command('python -c "import sys; sys.stderr.write(\'erro fatal\'); sys.exit(2)"')
    assert fail_res.passed is False
    assert fail_res.exit_code == 2
    assert "erro fatal" in fail_res.output


def test_checkpoint_and_rollback(tmp_path: Path) -> None:
    """
    <summary>
    Valida a criação de commit automático quando há mudanças e a restauração
    completa do working tree (incluindo arquivos não rastreados) no rollback.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    repo = init_temp_git_repo(tmp_path)
    verifier = Verifier(repo)

    assert verifier.checkpoint("chore(harness): vazio") is False

    valid_file = repo / "app.py"
    valid_file.write_text("x = 1\n", encoding="utf-8")
    assert verifier.checkpoint("chore(harness): T01") is True
    assert verifier.has_changes() is False

    valid_file.write_text("x = BROKEN\n", encoding="utf-8")
    junk_file = repo / "temp.txt"
    junk_file.write_text("lixo\n", encoding="utf-8")
    assert "x = BROKEN" in verifier.get_diff()

    verifier.rollback()
    assert valid_file.read_text(encoding="utf-8") == "x = 1\n"
    assert not junk_file.exists()