"""
<summary>
Adaptador de execução de agentes CLI externos (OpenCode, Claude Code, Codex, etc.).
Isola a invocação via subprocesso no diretório do repositório alvo, suportando
injeção de prompt via arquivo temporário ({prompt_file}) ou argumento inline ({prompt}).
</summary>
"""

from core import command_log
import re
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from adapters.opencode import managed_opencode, manages_session, session_activity
from core.locale import tr
from core.tool_activity import summarize
from adapters.process import ProcessScopeChanged, run_shell
from adapters.protected_paths import ProtectedPathError, preserve_specifications
from adapters.sandbox import sandbox_command


_OPENCODE_COMMAND = re.compile(r'^(?:"[^"]*[\\/])?opencode(?:\.(?:exe|cmd|bat))?"?\s+run\b', re.IGNORECASE)
_OPENCODE_MODEL = re.compile(r"^>\s+[\w.-]+\s+·\s+(\S+)\s*$")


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
    reported_model: str = ""
    scope_paths: tuple[str, ...] = ()
    session_id: str = ""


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

    def __init__(
        self, repo_path: Path, command_template: str, timeout_sec: int = 180,
        *, on_output: Callable[[str], None] | None = None,
        on_cancellation: Callable[[str], None] | None = None,
        sandbox: str = "",
        activity_source: Callable[[], list[tuple[str, str]]] | None = None,
    ):
        self.repo_path = Path(repo_path)
        self.command_template = command_template
        self.timeout_sec = timeout_sec
        self.on_output = on_output
        self.on_cancellation = on_cancellation
        self.sandbox = sandbox
        self.activity_source = activity_source
        self.prerequisites = None
        self.tool_activity = {}
        self.check_scope: Callable[[], tuple[str, ...]] | None = None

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
        if self.prerequisites is not None and not self.sandbox:
            from adapters.process import EnvironmentUnavailable, program_issue
            for name, command in (("agent_cmd", self.command_template), *self.prerequisites):
                if program_issue(command, self.repo_path):
                    command_log.finish(command_log.begin("preflight", name, self.repo_path), None, status="blocked")
                    raise EnvironmentUnavailable(f"{name}: confira o executável, as permissões e o PATH do servidor.")
        start_time = time.perf_counter()
        tmp_path: Path | None = None
        session_id = ""
        self.tool_activity = {}
        source = self.activity_source

        def observe(*, live=False):
            try:
                events = source()
            except OSError:
                return
            if events:
                summary = summarize(events)
                if live and summary["repetition"] and not self.tool_activity.get("repetition") and self.on_output:
                    self.on_output(tr("Consultas repetidas sem edição. A chamada continua.",
                                      "Repeated requests without edits. The call continues."))
                self.tool_activity = summary

        def monitor():
            paths = self.check_scope() if self.check_scope else ()
            observe(live=True)
            return paths

        reported_model = ""
        is_opencode = bool(_OPENCODE_COMMAND.match(self.command_template.strip()))

        def handle_output(line: str) -> None:
            nonlocal reported_model
            if is_opencode and not reported_model:
                plain_line = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", line)
                match = _OPENCODE_MODEL.fullmatch(plain_line.strip())
                if match:
                    reported_model = match.group(1)
            if self.on_output is not None:
                self.on_output(line)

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
            options = {"check_scope": self.check_scope} if self.check_scope else {}
            if source:
                options["check_scope"] = monitor
            with preserve_specifications(self.repo_path), command_log.agent(prompt, tmp_path):
                invocation = sandbox_command(self.sandbox, self.repo_path, cmd, tmp_path) if self.sandbox else cmd
                if not self.sandbox and manages_session(self.command_template):
                    with managed_opencode(
                        self.command_template, invocation, self.repo_path, min(5, self.timeout_sec),
                    ) as (invocation, env, session):
                        session_id = getattr(session, "id", "")
                        if session_id and not source:
                            source = lambda: session_activity(session_id)
                            options["check_scope"] = monitor

                        def cancel() -> None:
                            status = session.cancel() if session else "unavailable"
                            if self.on_cancellation:
                                self.on_cancellation(status)

                        remaining = max(0.01, self.timeout_sec - (time.perf_counter() - start_time))
                        proc = run_shell(
                            invocation, self.repo_path, remaining, handle_output,
                            env=env, before_cancel=cancel, **options,
                        )
                else:
                    proc = run_shell(invocation, self.repo_path, self.timeout_sec, handle_output, **options)
            elapsed = round(time.perf_counter() - start_time, 3)
            return AgentResult(
                success=(proc.returncode == 0),
                exit_code=proc.returncode,
                output=proc.stdout.strip(),
                duration_sec=elapsed,
                reported_model=reported_model, session_id=session_id,
            )
        except ProtectedPathError as exc:
            return AgentResult(False, 2, str(exc), round(time.perf_counter() - start_time, 3), reported_model)
        except ProcessScopeChanged as exc:
            return AgentResult(
                False, 125, exc.output.strip(), round(time.perf_counter() - start_time, 3), reported_model, exc.paths, session_id,
            )
        except subprocess.TimeoutExpired as exc:
            elapsed = round(time.perf_counter() - start_time, 3)
            message = f"TIMEOUT: O agente excedeu o limite de {self.timeout_sec}s."
            return AgentResult(
                success=False,
                exit_code=124,
                output=f"{message}\n{exc.output or ''}".rstrip(),
                duration_sec=elapsed,
                reported_model=reported_model, session_id=session_id,
            )
        finally:
            if source:
                observe()
            if tmp_path and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
