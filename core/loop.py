"""
<summary>
Motor central de orquestração do EvoHarness.
Coordena o ciclo de execução atômica por tarefa: construção de contexto isolado,
invocação do agente CLI, validação determinística em estágios, retentativas com
feedback de erro, checkpoints Git, rollback em caso de falha e registro de telemetria.
</summary>
"""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from adapters.runner import AgentRunner
from adapters.verifier import Verifier
from core.context import ContextBuilder
from core.models import AttemptRecord, RunConfig, Task, TaskResult
from core.telemetry import TelemetryStore, classify_failure


PROGRESS_INTERVAL_SEC = 30


class OrchestratorLoop:
    """
    <summary>
    Executa uma sequência de tarefas canônicas sobre um repositório alvo
    garantindo isolamento de contexto e validação determinística a cada passo.
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="config">Configuração operacional da execução.</param>
    <param name="runner">Adaptador opcional customizado de execução do agente.</param>
    <param name="verifier">Adaptador opcional customizado de verificação e Git.</param>
    <param name="context_builder">Construtor opcional customizado de prompts.</param>
    <param name="telemetry_store">Repositório opcional customizado de telemetria.</param>
    """

    def __init__(
        self,
        repo_path: Path,
        config: RunConfig,
        runner: AgentRunner | None = None,
        verifier: Verifier | None = None,
        context_builder: ContextBuilder | None = None,
        telemetry_store: TelemetryStore | None = None,
        *,
        progress: Callable[[str], None] | None = None,
        on_task_passed: Callable[[Task], None] | None = None,
    ):
        self.repo_path = Path(repo_path)
        self.config = config
        self.runner = runner or AgentRunner(
            repo_path=self.repo_path,
            command_template=config.agent_cmd,
            timeout_sec=config.timeout_sec,
            on_output=self._report_agent_output if progress is not None else None,
        )
        self.verifier = verifier or Verifier(
            repo_path=self.repo_path,
            max_log_lines=config.max_log_lines,
            timeout_sec=config.timeout_sec,
        )
        self.context_builder = context_builder or ContextBuilder(repo_path=self.repo_path)
        self.telemetry_store = telemetry_store or TelemetryStore(repo_path=self.repo_path)
        self.progress = progress
        self.on_task_passed = on_task_passed

    def _report(self, message: str) -> None:
        if self.progress is not None:
            self.progress(message)

    def _report_agent_output(self, line: str) -> None:
        if line.strip():
            self._report(f"Agente | {line}")

    @contextmanager
    def _report_stage(self, stage: str) -> Iterator[None]:
        if self.progress is None:
            yield
            return

        self._report(stage)
        started = time.monotonic()
        done = Event()

        def report_while_running() -> None:
            while not done.wait(PROGRESS_INTERVAL_SEC):
                elapsed = int(time.monotonic() - started)
                self._report(f"{stage} (em andamento há {elapsed}s)")

        reporter = Thread(target=report_while_running, daemon=True)
        reporter.start()
        try:
            yield
        finally:
            done.set()
            reporter.join()

    def _run_validation_stages(
        self, task: Task, *, preflight: bool = False,
    ) -> tuple[bool, str, str, dict[str, float]]:
        """
        <summary>
        Executa os comandos determinísticos de validação configurados em ordem crescente de custo:
        1) fast_check global, 2) acceptance_cmd específico da tarefa, 3) verify_suite global.
        </summary>
        <param name="task">Tarefa atual em validação.</param>
        <returns>Resultado, etapa da falha, saída sanitizada e duração de cada etapa.</returns>
        """
        stages: list[tuple[str, str]] = []
        acceptance_cmd = task.acceptance_cmd.strip()
        verify_suite = self.config.verify_suite.strip()
        if preflight:
            stages.append(("acceptance", acceptance_cmd))
        if self.config.fast_check.strip():
            stages.append(("fast_check", self.config.fast_check.strip()))
        if acceptance_cmd and not preflight:
            stages.append(("acceptance", acceptance_cmd))
        if verify_suite and verify_suite != acceptance_cmd:
            stages.append(("verify_suite", verify_suite))

        durations = {}
        for stage_name, cmd in stages:
            label = "Validação inicial" if preflight else "Validando"
            with self._report_stage(f"{label} ({stage_name})"):
                check = self.verifier.run_command(cmd)
            durations[stage_name] = check.duration_sec
            if not check.passed:
                return False, stage_name, check.output, durations

        return True, "", "", durations

    def execute_task(self, task: Task) -> TaskResult:
        """
        <summary>
        Executa rodadas de tentativas e restaura o checkpoint Git antes de cada recomeço.
        </summary>
        <param name="task">Tarefa canônica a ser processada.</param>
        <returns>Objeto TaskResult consolidando tentativas, status final e diagnóstico.</returns>
        """
        attempts: list[AttemptRecord] = []
        preflight_durations = {}
        preflight_passed = False
        initial_error = ""
        if task.acceptance_cmd.strip():
            preflight_passed, stage, error, preflight_durations = self._run_validation_stages(
                task, preflight=True,
            )
            if preflight_passed:
                self._report("O código existente passou na validação. Agente dispensado.")
            else:
                initial_error = f"Validação inicial ({stage}):\n{error}"
        max_restarts = max(0, self.config.max_restarts) if self.config.rollback_on_fail else 0
        for restart in range(max_restarts + 1):
            if restart:
                self._report(f"Recomeço {restart}/{max_restarts}: iniciando a tarefa do zero")

            if preflight_passed or self._attempt_round(task, attempts, restart, initial_error):
                if self.on_task_passed is not None:
                    self.on_task_passed(task)
                if self.config.auto_commit:
                    self._report("Criando checkpoint Git")
                    self.verifier.checkpoint(f"feat(harness): [{task.id}] {task.title}")
                return TaskResult(
                    task_id=task.id,
                    title=task.title,
                    status="PASSED",
                    attempts=attempts,
                    diagnosis="" if preflight_passed else classify_failure(attempts),
                    restarts=restart,
                    preflight_durations_sec=preflight_durations,
                )

            if self.config.rollback_on_fail:
                self._report("Limite de tentativas atingido. Revertendo as alterações da tarefa")
                if not self.verifier.rollback():
                    raise RuntimeError(f"Falha no rollback Git da tarefa {task.id}. Execução interrompida.")

        return TaskResult(
            task_id=task.id,
            title=task.title,
            status="FAILED",
            attempts=attempts,
            diagnosis=classify_failure(attempts),
            restarts=max_restarts,
            preflight_durations_sec=preflight_durations,
        )

    def _attempt_round(
        self, task: Task, attempts: list[AttemptRecord], restart: int, previous_error: str,
    ) -> bool:
        max_attempts = max(1, self.config.max_retries)
        for attempt_num in range(1, max_attempts + 1):
            attempt_start = time.perf_counter()
            self._report(f"Tentativa {attempt_num}/{max_attempts}: preparando contexto")
            prompt = self.context_builder.build(task, self.config, previous_error=previous_error)
            with self._report_stage(f"Executando agente (limite: {self.config.timeout_sec}s)"):
                agent_res = self.runner.run(prompt)
            if agent_res.reported_model:
                self._report(f"Modelo reportado pelo agente: {agent_res.reported_model}")
            diff_snapshot = self.verifier.get_diff()

            timed_out = not agent_res.success and agent_res.exit_code == 124
            if timed_out and task.acceptance_cmd.strip():
                self._report("O agente atingiu o timeout. Verificando o trabalho produzido.")
                passed, failed_stage, error_out, durations = self._run_validation_stages(task, preflight=True)
            elif not agent_res.success:
                reason = agent_res.output.partition("\n")[0] if agent_res.exit_code == 124 else f"código {agent_res.exit_code}"
                self._report(f"Tentativa {attempt_num}/{max_attempts} falhou no agente ({reason}).")
                passed, failed_stage, error_out, durations = (
                    False, "agent", self.verifier.sanitize_output(agent_res.output), {},
                )
            else:
                passed, failed_stage, error_out, durations = self._run_validation_stages(task)

            attempts.append(
                AttemptRecord(
                    attempt=len(attempts) + 1,
                    restart=restart,
                    passed=passed,
                    stage_failed=failed_stage,
                    error_output=error_out,
                    duration_sec=round(time.perf_counter() - attempt_start, 3),
                    diff=diff_snapshot,
                    reported_model=agent_res.reported_model,
                    agent_duration_sec=agent_res.duration_sec,
                    validation_durations_sec=durations,
                    agent_exit_code=agent_res.exit_code,
                )
            )
            if passed:
                return True
            if failed_stage != "agent":
                self._report(f"Tentativa {attempt_num}/{max_attempts} falhou na validação ({failed_stage}).")
            previous_error = error_out

        return False

    def run_all(self, tasks: list[Task], *, stop_on_failure: bool = False) -> list[TaskResult]:
        """
        <summary>
        Processa sequencialmente a lista de tarefas e persiste a telemetria final da rodada.
        </summary>
        <param name="tasks">Lista ordenada de tarefas canônicas.</param>
        <returns>Lista com os resultados individuais de cada tarefa executada.</returns>
        """
        results: list[TaskResult] = []
        for index, task in enumerate(tasks, start=1):
            self._report(f"Tarefa {index}/{len(tasks)} [{task.id}] {task.title}")
            result = self.execute_task(task)
            results.append(result)
            status = "aprovada" if result.status == "PASSED" else "falhou"
            self._report(f"Tarefa {index}/{len(tasks)} [{task.id}] {status}.")
            if stop_on_failure and result.status != "PASSED":
                break

        self.telemetry_store.save_run(self.config, results)
        return results
