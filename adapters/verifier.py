"""
<summary>
Adaptador de verificação determinística e controle de versão Git do EvoHarness.
Executa comandos de validação (fast_check, acceptance_cmd, verify_suite),
sanitiza logs extensos preservando cabeçalho e cauda do erro, e gerencia
checkpoints, diffs e rollbacks atômicos no repositório alvo.
</summary>
"""

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CheckResult:
    """
    <summary>
    Representa o resultado da execução de um comando determinístico de verificação.
    </summary>
    <param name="passed">Indica se o comando encerrou com exit code 0.</param>
    <param name="exit_code">Código de saída numérico do processo.</param>
    <param name="output">Saída combinada e sanitizada (stdout e stderr).</param>
    <param name="duration_sec">Tempo decorrido na execução em segundos.</param>
    """

    passed: bool
    exit_code: int
    output: str
    duration_sec: float


class Verifier:
    """
    <summary>
    Responsável por validar o estado do código após cada tentativa do agente
    e manter a integridade do repositório Git via checkpoints e rollbacks.
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="max_log_lines">Número máximo de linhas preservadas na sanitização de logs.</param>
    <param name="timeout_sec">Tempo limite máximo em segundos para cada comando de verificação.</param>
    """

    def __init__(self, repo_path: Path, max_log_lines: int = 120, timeout_sec: int = 180):
        self.repo_path = Path(repo_path)
        self.max_log_lines = max_log_lines
        self.timeout_sec = timeout_sec

    def sanitize_output(self, raw_output: str) -> str:
        """
        <summary>
        Comprime saídas de log extensas mantendo o início e o final do stack trace,
        evitando estouro da janela de contexto do agente na tentativa seguinte.
        </summary>
        <param name="raw_output">Saída bruta capturada do comando de verificação.</param>
        <returns>Texto sanitizado dentro do limite configurado de linhas.</returns>
        """
        lines = raw_output.strip().splitlines()
        if len(lines) <= self.max_log_lines:
            return "\n".join(lines)

        head_count = max(1, self.max_log_lines // 3)
        tail_count = max(1, self.max_log_lines - head_count)
        omitted = len(lines) - (head_count + tail_count)

        head = lines[:head_count]
        tail = lines[-tail_count:]
        marker = f"... [{omitted} linhas omitidas] ..."
        return "\n".join([*head, marker, *tail])

    def run_command(self, cmd: str) -> CheckResult:
        """
        <summary>
        Executa um comando shell de validação no diretório do repositório alvo
        e retorna seu resultado estruturado com saída sanitizada.
        </summary>
        <param name="cmd">Comando de verificação a ser executado.</param>
        <returns>Objeto CheckResult contendo status, exit code, saída sanitizada e duração.</returns>
        """
        if not cmd or not cmd.strip():
            return CheckResult(passed=True, exit_code=0, output="", duration_sec=0.0)

        start = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                cwd=self.repo_path,
                shell=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_sec,
            )
            elapsed = round(time.perf_counter() - start, 3)
            combined = f"{proc.stdout}\n{proc.stderr}".strip()
            return CheckResult(
                passed=(proc.returncode == 0),
                exit_code=proc.returncode,
                output=self.sanitize_output(combined),
                duration_sec=elapsed,
            )
        except subprocess.TimeoutExpired:
            elapsed = round(time.perf_counter() - start, 3)
            return CheckResult(
                passed=False,
                exit_code=124,
                output=f"TIMEOUT: Comando '{cmd}' excedeu o limite de {self.timeout_sec}s.",
                duration_sec=elapsed,
            )

    def has_changes(self) -> bool:
        """
        <summary>
        Verifica se existem alterações não commitadas ou arquivos não rastreados no working tree.
        </summary>
        <returns>True se houver alterações pendentes no repositório Git.</returns>
        """
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return status.returncode == 0 and bool(status.stdout.strip())

    def get_diff(self) -> str:
        """
        <summary>
        Captura o diff atual das alterações não commitadas no repositório Git.
        </summary>
        <returns>Saída textual do git diff HEAD ou string vazia se indisponível.</returns>
        """
        proc = subprocess.run(
            ["git", "diff", "HEAD"],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return proc.stdout.strip() if proc.returncode == 0 else ""

    def checkpoint(self, message: str) -> bool:
        """
        <summary>
        Registra um commit Git local com todas as alterações aprovadas da tarefa.
        Retorna False se não houver alterações pendentes no working tree.
        </summary>
        <param name="message">Mensagem descritiva do commit de checkpoint.</param>
        <returns>True se um novo commit foi criado com sucesso; False caso contrário.</returns>
        """
        if not self.has_changes():
            return False

        add_res = subprocess.run(
            ["git", "add", "-A"],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if add_res.returncode != 0:
            return False

        commit_res = subprocess.run(
            ["git", "commit", "-m", message],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return commit_res.returncode == 0

    def rollback(self) -> bool:
        """
        <summary>
        Reverte o repositório para o último checkpoint Git limpo (git reset --hard HEAD)
        e remove arquivos não rastreados criados durante uma tentativa falha.
        </summary>
        <returns>True se o rollback foi concluído com sucesso.</returns>
        """
        reset_res = subprocess.run(
            ["git", "reset", "--hard", "HEAD"],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        clean_res = subprocess.run(
            ["git", "clean", "-fd"],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return reset_res.returncode == 0 and clean_res.returncode == 0