"""
<summary>
Adaptador de execução de agentes CLI externos (OpenCode, Claude Code, Codex, etc.).
Isola a invocação via subprocesso no diretório do repositório alvo, suportando
injeção de prompt via arquivo temporário ({prompt_file}) ou argumento inline ({prompt}).
</summary>
"""

import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class AgentResult:
    """
    <summary>
    Representa o resultado da execução de uma invocação do agente CLI.
    </summary>
    <param name="success">Indica se o processo do agente encerrou com exit code 0.</param>
    <param name="exit_code">Código de retorno numérico do processo do agente.</param>
    <param name="output">Saída combinada (stdout e stderr) produzida pelo agente.</param>
    <param name="duration_sec">Tempo total decorrido na chamada em segundos.</param>
    """

    success: bool
    exit_code: int
    output: str
    duration_sec: float


class AgentRunner:
    """
    <summary>
    Executa qualquer agente de linha de comando em modo não-interativo (headless)
    dentro do diretório de trabalho do projeto alvo.
    </summary>
    <param name="repo_path">Caminho raiz do repositório onde o agente atuará.</param>
    <param name="command_template">Template de comando contendo {prompt_file} ou {prompt}.</param>
    <param name="timeout_sec">Tempo limite máximo em segundos para a execução do agente.</param>
    """

    def __init__(self, repo_path: Path, command_template: str, timeout_sec: int = 180):
        self.repo_path = Path(repo_path)
        self.command_template = command_template
        self.timeout_sec = timeout_sec

    def _build_command(self, prompt: str, prompt_file_path: Path) -> str:
        """
        <summary>
        Monta a linha de comando final substituindo os placeholders suportados.
        </summary>
        <param name="prompt">Texto completo do prompt a ser enviado ao agente.</param>
        <param name="prompt_file_path">Caminho do arquivo temporário contendo o prompt.</param>
        <returns>String de comando pronta para execução via shell.</returns>
        """
        if "{prompt_file}" in self.command_template:
            return self.command_template.replace("{prompt_file}", str(prompt_file_path))

        if "{prompt}" in self.command_template:
            escaped_prompt = prompt.replace('"', '\\"').replace("\r\n", " ").replace("\n", " ")
            return self.command_template.replace("{prompt}", escaped_prompt)

        raise ValueError(
            "O template de comando do agente deve conter '{prompt_file}' ou '{prompt}'."
        )

    def run(self, prompt: str) -> AgentResult:
        """
        <summary>
        Grava o prompt em arquivo temporário isolado, executa o agente como subprocesso
        e garante a remoção do arquivo temporário ao término da execução.
        </summary>
        <param name="prompt">Prompt estruturado contendo regras, tarefa e contexto.</param>
        <returns>Objeto AgentResult com status, saída e duração da execução.</returns>
        """
        start_time = time.perf_counter()
        tmp_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".md",
                prefix="evoharness_prompt_",
                encoding="utf-8",
                delete=False,
            ) as tmp_file:
                tmp_file.write(prompt)
                tmp_path = Path(tmp_file.name)

            cmd = self._build_command(prompt, tmp_path)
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
            elapsed = round(time.perf_counter() - start_time, 3)
            combined = f"{proc.stdout}\n{proc.stderr}".strip()
            return AgentResult(
                success=(proc.returncode == 0),
                exit_code=proc.returncode,
                output=combined,
                duration_sec=elapsed,
            )
        except subprocess.TimeoutExpired:
            elapsed = round(time.perf_counter() - start_time, 3)
            return AgentResult(
                success=False,
                exit_code=124,
                output=f"TIMEOUT: O agente excedeu o limite de {self.timeout_sec}s.",
                duration_sec=elapsed,
            )
        finally:
            if tmp_path and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)