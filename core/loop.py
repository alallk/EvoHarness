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
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Event, Thread
from adapters.runner import AgentRunner
from adapters.task_acceptance import detect_task_acceptance
from adapters.verifier import CheckResult, Verifier
from core.context import ContextBuilder
from core.learning import ProjectLearning, detect_signals
from core.models import AttemptRecord, CriterionEvidence, RunConfig, Task, TaskResult
from core.telemetry import TelemetryStore, classify_failure


PROGRESS_INTERVAL_SEC = 30


@dataclass
class _Validation:
    failed_stage: str = ""
    error: str = ""
    durations: dict[str, float] = field(default_factory=dict)
    criteria: list[CriterionEvidence] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failed_stage

    @property
    def inconclusive(self) -> bool:
        return self.failed_stage == "acceptance" and any(item.status == "INCONCLUSIVE" for item in self.criteria)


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
        self.learning = ProjectLearning(self.repo_path.resolve())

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
    ) -> _Validation:
        validation = _Validation(criteria=self._unevaluated(task))
        checks: dict[str, CheckResult] = {}
        label = "Validação inicial" if preflight else "Validando"

        def check_command(stage: str, command: str) -> CheckResult:
            if command not in checks:
                with self._report_stage(f"{label} ({stage})"):
                    checks[command] = self.verifier.run_command(command)
                validation.durations[stage] = checks[command].duration_sec
            return checks[command]

        fast_check = self.config.fast_check.strip()
        if fast_check and not preflight:
            check = check_command("fast_check", fast_check)
            if not check.passed:
                validation.failed_stage, validation.error = "fast_check", check.output
                return validation

        evidence = []
        for criterion in task.acceptance_criteria():
            command = criterion.acceptance_cmd.strip()
            if not command:
                evidence.append(CriterionEvidence(criterion.id, "INCONCLUSIVE", output="Sem teste de aceite associado."))
                continue
            stage = f"acceptance:{criterion.id}" if task.criteria else "acceptance"
            check = check_command(stage, command)
            status = "PASSED" if check.passed else "FAILED" if check.exit_code == 1 else "INCONCLUSIVE"
            evidence.append(CriterionEvidence(criterion.id, status, command, check.exit_code, check.output, check.duration_sec))
        validation.criteria = evidence
        unresolved = [item for item in evidence if item.status != "PASSED"]
        if unresolved:
            validation.failed_stage = "acceptance"
            validation.error = "\n".join(f"[{item.criterion_id}] {item.output or item.status}" for item in unresolved)
            return validation

        remaining = (
            ("fast_check", fast_check if preflight else ""),
            ("acceptance", task.acceptance_cmd.strip() if task.criteria else ""),
            ("verify_suite", self.config.verify_suite.strip()),
        )
        for stage, command in remaining:
            if command:
                check = check_command(stage, command)
                if not check.passed:
                    validation.failed_stage, validation.error = stage, check.output
                    break
        return validation

    @staticmethod
    def _unevaluated(task: Task) -> list[CriterionEvidence]:
        return [
            CriterionEvidence(criterion.id, "INCONCLUSIVE", criterion.acceptance_cmd, output="Aceite não executado.")
            for criterion in task.acceptance_criteria()
        ]

    def execute_task(self, task: Task) -> TaskResult:
        """
        <summary>
        Executa rodadas de tentativas e restaura o checkpoint Git antes de cada recomeço.
        </summary>
        <param name="task">Tarefa canônica a ser processada.</param>
        <returns>Objeto TaskResult consolidando tentativas, status final e diagnóstico.</returns>
        """
        attempts: list[AttemptRecord] = []
        preflight = _Validation(criteria=self._unevaluated(task))
        preflight_passed = False
        initial_error = ""
        if task.criteria:
            task.criteria = [
                replace(
                    criterion,
                    acceptance_cmd=criterion.acceptance_cmd or detect_task_acceptance(
                        self.repo_path, f"{task.id}-{criterion.id}",
                    ),
                )
                for criterion in task.criteria
            ]
        elif task.auto_acceptance:
            task.acceptance_cmd = detect_task_acceptance(self.repo_path, task.id)
            if not task.acceptance_cmd:
                self._report(f"[{task.id}] Sem aceite específico. O agente deverá criar um teste para a tarefa.")
        if task.criteria or task.acceptance_cmd.strip() or not task.auto_acceptance:
            preflight = self._run_validation_stages(task, preflight=True)
            if preflight.inconclusive:
                self._report(f"Tarefa bloqueada antes de executar o agente:\n{preflight.error}")
                return TaskResult(
                    task.id, task.title, "BLOCKED", diagnosis="INCONCLUSIVE_ACCEPTANCE",
                    acceptance_cmd=task.acceptance_cmd, contract=task,
                    preflight_durations_sec=preflight.durations,
                    preflight_criteria_results=preflight.criteria, criteria_results=preflight.criteria,
                )
            preflight_passed = preflight.passed
            if preflight_passed:
                self._report("O código existente passou na validação. Agente dispensado.")
            else:
                initial_error = f"Validação inicial ({preflight.failed_stage}):\n{preflight.error}"
        max_restarts = max(0, self.config.max_restarts) if self.config.rollback_on_fail else 0
        for restart in range(max_restarts + 1):
            if restart:
                self._report(f"Recomeço {restart}/{max_restarts}: iniciando a tarefa do zero")
                if task.auto_acceptance and not task.criteria:
                    task.acceptance_cmd = detect_task_acceptance(self.repo_path, task.id)

            ready_to_implement = True
            feedback = initial_error
            if task.auto_acceptance and not task.criteria and not task.acceptance_cmd:
                ready_to_implement = self._attempt_round(task, attempts, restart, feedback, test_first=True)
                feedback = attempts[-1].error_output
            if preflight_passed or (
                ready_to_implement and self._attempt_round(task, attempts, restart, feedback)
            ):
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
                    diagnosis=classify_failure([item for item in attempts if item.phase == "implementation"])
                    if not preflight_passed else "",
                    restarts=restart,
                    preflight_durations_sec=preflight.durations,
                    acceptance_cmd=task.acceptance_cmd,
                    contract=task,
                    preflight_criteria_results=preflight.criteria,
                    criteria_results=preflight.criteria if preflight_passed else attempts[-1].criteria_results,
                )

            last = attempts[-1]
            if last.phase == "implementation" and last.stage_failed == "acceptance" and any(
                item.status == "INCONCLUSIVE" for item in last.criteria_results
            ):
                return TaskResult(
                    task.id, task.title, "BLOCKED", attempts=attempts, diagnosis="INCONCLUSIVE_ACCEPTANCE",
                    restarts=restart, acceptance_cmd=task.acceptance_cmd, contract=task,
                    preflight_durations_sec=preflight.durations,
                    preflight_criteria_results=preflight.criteria, criteria_results=last.criteria_results,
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
            preflight_durations_sec=preflight.durations,
            acceptance_cmd=task.acceptance_cmd,
            contract=task,
            preflight_criteria_results=preflight.criteria,
            criteria_results=attempts[-1].criteria_results or self._unevaluated(task),
        )

    def _attempt_round(
        self, task: Task, attempts: list[AttemptRecord], restart: int, previous_error: str,
        *, test_first: bool = False,
    ) -> bool:
        max_attempts = max(1, self.config.max_retries)
        phase = "test_first" if test_first else "implementation"
        stage_label = "Criando aceite" if test_first else "Implementando"
        baseline = self.verifier.implementation_snapshot() if test_first else {}
        learned_rules = self.learning.active(phase)
        for attempt_num in range(1, max_attempts + 1):
            attempt_start = time.perf_counter()
            self._report(f"Tentativa {attempt_num}/{max_attempts} ({stage_label}): preparando contexto")
            prompt = self.context_builder.build(
                task, self.config, previous_error=previous_error, test_first=test_first, learned_rules=learned_rules,
            )
            protected_files = {Path(name): Path(name).read_bytes() for name in task.protected_files}
            with self._report_stage(f"Executando agente (limite: {self.config.timeout_sec}s)"):
                agent_res = self.runner.run(prompt)
            restored = []
            for path, original in protected_files.items():
                if not path.is_file() or path.read_bytes() != original:
                    path.write_bytes(original)
                    restored.append(path.name)
            if agent_res.reported_model:
                self._report(f"Modelo reportado pelo agente: {agent_res.reported_model}")
            diff_snapshot = self.verifier.get_diff()

            timed_out = not agent_res.success and agent_res.exit_code == 124
            criteria_results = self._unevaluated(task)
            scope_errors = []
            if restored:
                scope_errors.append(
                    "O agente alterou arquivo reservado ao EvoHarness. A alteração foi desfeita: "
                    + ", ".join(restored)
                )
            if test_first:
                current = self.verifier.implementation_snapshot()
                changed = sorted(path for path in current.keys() | baseline.keys() if current.get(path) != baseline.get(path))
                if changed:
                    paths = "\n".join(
                        f"- {path} ({'criado' if path not in baseline else 'removido' if path not in current else 'alterado'})"
                        for path in changed[:20]
                    )
                    scope_errors.append(f"A etapa de teste alterou arquivos fora de tests/. Desfaça só essas alterações:\n{paths}")
            if scope_errors:
                passed, failed_stage, error_out, durations = False, "agent_scope", "\n".join(scope_errors), {}
            elif test_first and (agent_res.success or timed_out):
                task.acceptance_cmd = detect_task_acceptance(self.repo_path, task.id)
                passed, error_out, durations = self._confirm_red(task)
                failed_stage = "" if passed else "acceptance"
                if not passed:
                    task.acceptance_cmd = ""
            elif timed_out and (task.criteria or task.acceptance_cmd.strip()):
                self._report("O agente atingiu o timeout. Verificando o trabalho produzido.")
                validation = self._run_validation_stages(task, preflight=True)
                passed, failed_stage, error_out, durations = (
                    validation.passed, validation.failed_stage, validation.error, validation.durations,
                )
                criteria_results = validation.criteria
            elif not agent_res.success:
                reason = agent_res.output.partition("\n")[0] if agent_res.exit_code == 124 else f"código {agent_res.exit_code}"
                self._report(f"Tentativa {attempt_num}/{max_attempts} falhou no agente ({reason}).")
                passed, failed_stage, error_out, durations = (
                    False, "agent", self.verifier.sanitize_output(agent_res.output), {},
                )
            else:
                validation = self._run_validation_stages(task)
                passed, failed_stage, error_out, durations = (
                    validation.passed, validation.failed_stage, validation.error, validation.durations,
                )
                criteria_results = validation.criteria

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
                    phase=phase,
                    criteria_results=criteria_results,
                    applied_rules=list(learned_rules),
                    learning_signals=detect_signals(f"{agent_res.output}\n{error_out}", phase),
                )
            )
            if passed:
                return True
            if failed_stage != "agent":
                self._report(f"Tentativa {attempt_num}/{max_attempts} falhou na validação ({failed_stage}).")
            if not test_first and failed_stage == "acceptance" and any(
                item.status == "INCONCLUSIVE" for item in criteria_results
            ):
                return False
            previous_error = error_out

        return False

    def _confirm_red(self, task: Task) -> tuple[bool, str, dict[str, float]]:
        if not task.acceptance_cmd:
            return False, f"Nenhum teste de aceite encontrado para {task.id}.", {}
        with self._report_stage("Confirmando a falha do teste antes da implementação"):
            check = self.verifier.run_command(task.acceptance_cmd)
        durations = {"red_check": check.duration_sec}
        if check.exit_code == 1:
            self._report("Teste reproduziu uma falha funcional. Iniciando a implementação.")
            return True, check.output, durations
        if check.passed:
            return False, (
                "O novo teste já passou. Confirme se ele exercita o requisito descrito. "
                "Não altere a expectativa apenas para forçar uma falha."
            ), durations
        return False, f"O teste não conseguiu executar corretamente:\n{check.output}", durations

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
            statuses = {"PASSED": "aprovada", "FAILED": "falhou", "BLOCKED": "bloqueada"}
            status = statuses[result.status]
            self._report(f"Tarefa {index}/{len(tasks)} [{task.id}] {status}.")
            verdicts = {"PASSED": "aprovado", "FAILED": "reprovado", "INCONCLUSIVE": "inconclusivo"}
            for evidence in result.criteria_results:
                self._report(f"  [{evidence.criterion_id}] {verdicts[evidence.status]}")
            if result.status == "BLOCKED" or stop_on_failure and result.status != "PASSED":
                break

        self.telemetry_store.save_run(self.config, results)
        return results
