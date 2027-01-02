"""
<summary>
Motor central de orquestração do EvoHarness.
Coordena o ciclo de execução atômica por tarefa: construção de contexto isolado,
invocação do agente CLI, validação determinística em estágios, retentativas com
feedback de erro, checkpoints Git, rollback em caso de falha e registro de telemetria.
</summary>
"""

from core import command_log
import json
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass, field, replace
from contextvars import copy_context
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import Path
from threading import Event, Thread
from adapters.acceptance_terminal_failure import disconnected_test, source_only_test, terminal_acceptance_failures
from adapters.entry_controls import entry_controls
from adapters.profile_files import metadata as invocation_metadata
from adapters.runner import AgentResult, AgentRunner
from adapters.process import EnvironmentUnavailable
from adapters.protected_paths import PROTECTED_DIRECTORIES
from adapters.task_acceptance import (
    execution_failure_key, failing_test_lines,
    runner_diagnostics, failure_identity, failure_sites, preserves_cases, prefers_reference, select_acceptance, discovery_hint, new_test_has_assertion, sibling_acceptance_paths,
)
from adapters.verifier import CheckResult, Verifier
from core.suite_recovery import classify_suite, EXTERNAL_FAILURES
from core.candidate_controls import check_line_endings, check_sensitivity, unexpected_artifacts
from core.tool_activity import recovery_hint
from core.questions import current as current_questions, review_decision
from core.validation_outcome import classify_validation
from core.acceptance_investigation import failure_origin_prompt, parse_investigation, parse_failure_origin
from core.decomposition import parse_plan, planned_criteria, planning_prompt
from core.planning_recovery import PlanError, PlanningCycles, rejection_evidence
from core.context import ContextBuilder, ContextBudgetExceeded, budget_message
from core.internal_tasks import ENVELOPE_FIELDS, InternalTaskProposal, extract_envelope, parse_proposal
from core.learning import ProjectLearning, detect_signals
from core.models import AcceptanceCriterion, AttemptRecord, CriterionEvidence, RunConfig, Task, TaskResult
from core.redaction import redact
from core.retry_memory import RetryMemory
from core.locale import language_instruction, tr
from core.telemetry import TelemetryStore, classify_failure


PROGRESS_INTERVAL_SEC = 30
ORIGINAL_CHECKOUT_CHANGED = "ORIGINAL_CHECKOUT_CHANGED"
_ENVELOPE_TEXT_FIELD = re.compile(r'("(?:resumo_alteracao|hipotese_ou_duvida)"\s*:\s*)("(?:\\.|[^"\\])*")')


class OriginalCheckoutChanged(ValueError):
    def __init__(self, changes: list[str]):
        super().__init__(tr(
            "O checkout principal foi alterado durante a execução isolada.",
            "The original checkout changed during isolated execution.",
        ))
        self.changes = changes
        self.attempts: list[AttemptRecord] = []


def _abbreviate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


class _ActiveLimitReached(Exception):
    """A próxima chamada excederia a política de trabalho ativo."""


class _RestartRequested(Exception):
    """O agente pediu uma nova execução da tarefa antes das verificações."""


class _InternalTaskFinished(Exception):
    """Uma dependência passou no aceite e a tarefa pai deve recomeçar."""


class _InternalTaskBlocked(Exception):
    """Um pré-requisito interno impediu o prosseguimento."""


def _failed_cases(results: list[CriterionEvidence], known_sites: dict) -> tuple:
    """Uma localização ausente não demonstra avanço em relação ao mesmo caso."""
    failures = []
    for item in results:
        if item.status != "FAILED":
            continue
        names = tuple(sorted(item.failed_cases or failure_identity(item.output)))
        sites = tuple(sorted(item.failure_sites))
        key = (item.criterion_id, names)
        if names:
            # Sem evidência inicial, mantenha a comparação por nome até a próxima revisão.
            if key not in known_sites or (known_sites[key] and sites):
                known_sites[key] = sites
            sites = known_sites[key]
        fallback = "" if names or sites else " ".join(item.output.split())
        failures.append((item.criterion_id, names, sites, fallback))
    return tuple(sorted(failures))


def _lost_progress(previous: AttemptRecord, current: AttemptRecord, required: set[str]) -> bool:
    """Compare apenas os mesmos critérios e comandos, sem pontuar falhas distintas."""
    def evidence(attempt):
        return {(c.criterion_id, c.command): c.status for c in attempt.criteria_results
                if c.criterion_id in required}

    before, after = evidence(previous), evidence(current)
    if before.keys() != after.keys() or {key[0] for key in before} != required:
        return False
    return {k for k in after if after[k] == "PASSED"} < {k for k in before if before[k] == "PASSED"}


def _omitted_product_paths(repo, envelope, changed, authorized):
    """Só completa omissões de arquivos regulares cujo escopo já foi comprovado."""
    files = envelope["arquivos_alterados"]
    declared = set(files)
    missing = changed - declared
    if (envelope["status_proposto"] != "alteracao_aplicada" or not files
            or len(files) != len(declared) or not declared < changed or not missing <= authorized):
        return []
    for name in missing:
        path = repo / name
        if (path.resolve() != path or not path.is_file()
                or any(part.casefold() in {"tests", "test", "__tests__", ".git", ".harness", *PROTECTED_DIRECTORIES}
                       for part in path.parts[len(repo.parts):])
                or re.search(r"(^test_|\.(test|spec)\.)", path.name, re.I)):
            return []
    return sorted(missing)


def _agent_envelope(
    output: str, changed: set[str], *, can_restart: bool = False,
    max_text_chars: int = RunConfig.max_envelope_text_chars,
    report_summary: Callable[[str], None] | None = None,
) -> tuple[str, str]:
    value = extract_envelope(output)
    if value is None:
        return "agent_format", tr("Nenhum envelope JSON legível foi encontrado na resposta.",
                                  "No readable JSON envelope was found in the response.")
    missing = ENVELOPE_FIELDS - value.keys() - {"resumo_alteracao"}
    unexpected = value.keys() - ENVELOPE_FIELDS
    if missing:
        names = ", ".join(sorted(missing))
        return "agent_format", tr(f"Campos obrigatórios ausentes no envelope: {names}.",
                                  f"Required envelope fields missing: {names}.")
    if unexpected:
        names = ", ".join(sorted(unexpected))
        return "agent_format", tr(f"Campos inesperados no envelope: {names}.",
                                  f"Unexpected envelope fields: {names}.")
    status, files = value["status_proposto"], value["arquivos_alterados"]
    summary, doubt = value.get("resumo_alteracao", ""), value["hipotese_ou_duvida"]
    statuses = ("alteracao_aplicada", "bloqueio_encontrado", "informacao_insuficiente")
    if can_restart:
        statuses = (*statuses, "reiniciar_tarefa")
    invalid = [
        name for name, valid in (
            ("status_proposto", status in statuses),
            ("arquivos_alterados", isinstance(files, list) and all(isinstance(path, str) for path in files)),
            ("resumo_alteracao", isinstance(summary, str)),
            ("hipotese_ou_duvida", doubt is None or isinstance(doubt, str)),
        ) if not valid
    ]
    if invalid:
        names = ", ".join(invalid)
        return "agent_format", tr(f"Campos com valores inválidos no envelope: {names}.",
                                  f"Envelope fields with invalid values: {names}.")
    if len(files) != len(changed) or set(files) != changed:
        def paths(names):
            return _abbreviate(redact(json.dumps(sorted(names)[:10], ensure_ascii=False)), 320)

        missing_paths, extra = paths(changed - set(files)), paths(set(files) - changed)
        return "agent_scope", tr(
            f"Os arquivos declarados divergem do diff real. Faltam {missing_paths}. Sobram {extra}. "
            "Declare cada caminho do diff acumulado uma única vez.",
            f"The declared files differ from the actual Git diff. Missing {missing_paths}. Extra {extra}. "
            "Declare each path in the cumulative diff exactly once.",
        )
    summary = _abbreviate(redact(summary), max_text_chars)
    if doubt:
        doubt = _abbreviate(redact(doubt), max_text_chars)
    if status == "reiniciar_tarefa":
        if changed:
            return "agent_scope", "O pedido de reinício deve ser feito antes de editar arquivos."
        return "agent_restart", doubt or summary or "Reinício solicitado pelo agente."
    if status != "alteracao_aplicada":
        return "agent_blocked", doubt or summary or "O agente informou um impedimento."
    if summary and report_summary is not None:
        report_summary(summary)
    return "", ""


@dataclass
class _Validation:
    failed_stage: str = ""
    error: str = ""
    durations: dict[str, float] = field(default_factory=dict)
    criteria: list[CriterionEvidence] = field(default_factory=list)
    suite_check: CheckResult | None = None
    weak_controls: list[dict[str, str]] = field(default_factory=list)
    missing_required_evidence: bool = False
    missing_test_target: bool = False
    timed_out: bool = False

    @property
    def passed(self) -> bool:
        return not self.failed_stage

    @property
    def inconclusive(self) -> bool:
        return self.failed_stage == "acceptance" and self.missing_required_evidence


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
        on_state: Callable[..., None] | None = None,
        command_guard=nullcontext,
        used_internal_tasks: int = 0,
        previous_feedback: dict[tuple[str, str], str] | None = None,
    ):
        self.repo_path = Path(repo_path)
        self.config = config
        self.runner = runner or AgentRunner(
            repo_path=self.repo_path,
            command_template=config.agent_cmd,
            timeout_sec=config.timeout_sec,
            on_output=self._report_agent_output if progress is not None else None,
            on_cancellation=self._report_agent_cancellation,
            sandbox=config.sandbox_launcher,
        )
        self.test_runner = self.runner
        if runner is None and config.test_agent_cmd:
            self.test_runner = AgentRunner(
                repo_path=self.repo_path,
                command_template=config.test_agent_cmd,
                timeout_sec=config.timeout_sec,
                on_output=self._report_agent_output if progress is not None else None,
                on_cancellation=self._report_agent_cancellation,
                sandbox=config.sandbox_launcher,
            )
        self._planning = False
        self.planning_runner = self.runner
        if runner is None and config.planning_agent_cmd:
            self.planning_runner = AgentRunner(
                repo_path=self.repo_path,
                command_template=config.planning_agent_cmd,
                timeout_sec=config.timeout_sec,
                on_output=self._report_agent_output if progress is not None else None,
                on_cancellation=self._report_agent_cancellation,
                sandbox=config.sandbox_launcher,
            )
        self._native_processes = runner is None and verifier is None
        self.verifier = verifier or Verifier(
            repo_path=self.repo_path,
            max_log_lines=config.max_log_lines,
            timeout_sec=config.validation_timeout_sec or config.timeout_sec,
            allowed_commands={
                config.fast_check.strip(), config.verify_suite.strip(), *config.allowed_commands,
            } if config.isolated else None,
            sandbox=config.sandbox_launcher,
        )
        self.context_builder = context_builder or ContextBuilder(repo_path=self.repo_path)
        self.telemetry_store = telemetry_store or TelemetryStore(repo_path=self.repo_path)
        self.progress = progress
        self.on_task_passed = on_task_passed
        self.on_state = on_state
        self.command_guard = command_guard
        self.used_internal_tasks = used_internal_tasks
        self.previous_feedback = previous_feedback or {}
        self.reused_from = ""
        self.reused_commands: dict[str, str] = {}
        self.reused_acceptance: dict[str, tuple[str, str]] = {}
        self.learning = ProjectLearning(self.repo_path.resolve())

    def _report(self, message: str) -> None:
        if self.progress is not None:
            self.progress(message)

    @staticmethod
    def _activity(task_id: str, message: str) -> str:
        return tr(f"Atividade [{task_id}] | {message}", f"Activity [{task_id}] | {message}")

    def _report_agent_cancellation(self, status: str) -> None:
        messages = {
            "confirmed": tr("OpenCode confirmou a sessão inativa.", "OpenCode confirmed the session is idle."),
            "unconfirmed": tr("OpenCode não confirmou o cancelamento. Encerrando o processo local.",
                              "OpenCode did not confirm cancellation. Stopping the local process."),
            "unavailable": tr("Cancelamento de sessão indisponível. Encerrando o processo local.",
                              "Session cancellation unavailable. Stopping the local process."),
        }
        self._report(messages[status])
        if self.on_state:
            self.on_state("running_agent", agent_cancellation=status)

    def _report_agent_output(self, line: str) -> None:
        if self._planning or not line.strip():
            return
        if self.config.isolated:
            def shorten_field(match: re.Match[str]) -> str:
                try:
                    text = json.loads(match[2])
                except ValueError:
                    return match[0]
                clipped = _abbreviate(redact(text), self.config.max_envelope_text_chars)
                return match[0] if clipped == text else match[1] + json.dumps(clipped, ensure_ascii=False)

            line = _ENVELOPE_TEXT_FIELD.sub(shorten_field, line)
        display = redact(line)
        self._report(tr(f"Agente | {display}", f"Agent | {display}"))

    @contextmanager
    def _report_stage(self, stage: str) -> Iterator[None]:
        if self.progress is None:
            yield
            return

        self._report(stage)
        started = time.monotonic()
        done = Event()
        prefix, separator, action = stage.rpartition(" | ")

        def report_while_running() -> None:
            while not done.wait(PROGRESS_INTERVAL_SEC):
                elapsed = int(time.monotonic() - started)
                timestamp = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
                activity = f"{prefix}{separator}{timestamp} | {action}"
                self._report(tr(f"{activity} (em andamento há {elapsed}s)", f"{activity} (running for {elapsed}s)"))

        reporter = Thread(target=copy_context().run, args=(report_while_running,), daemon=True)
        reporter.start()
        try:
            yield
        finally:
            done.set()
            reporter.join()

    def _run_validation_stages(
        self, task: Task, *, preflight: bool = False, step_only: bool = False, internal: bool = False,
    ) -> _Validation:
        if preflight:
            command_log.stage(task.id, "preflight", 0)
        validation = _Validation(criteria=self._unevaluated(task))
        checks: dict[str, CheckResult] = {}
        label = tr("Validação inicial", "Preflight validation") if preflight else tr("Validando", "Validating")

        def check_command(stage: str, command: str) -> CheckResult:
            if command not in checks:
                with self.command_guard(), self._report_stage(self._activity(task.id, f"{label} ({stage})")):
                    with command_log.criterion(stage):
                        checks[command] = self.verifier.run_command(command)
                validation.durations[stage] = checks[command].duration_sec
            return checks[command]

        fast_check = "" if internal else self.config.fast_check.strip()
        if fast_check and not preflight:
            check = check_command("fast_check", fast_check)
            if not check.passed:
                validation.failed_stage, validation.error = "fast_check", check.output
                validation.timed_out = check.exit_code == 124
                return validation

        evidence = []
        for criterion in task.acceptance_criteria():
            if self.config.isolated and criterion.human_review:
                evidence.append(CriterionEvidence(criterion.id, "INCONCLUSIVE", output=tr(
                    "Revisão humana pendente.", "Human review pending.",
                )))
                continue
            command = criterion.acceptance_cmd.strip()
            if not command:
                evidence.append(CriterionEvidence(criterion.id, "INCONCLUSIVE", output=tr(
                    "Sem teste de aceite associado.", "No acceptance test associated.",
                )))
                continue
            stage = f"acceptance:{criterion.id}" if task.criteria else "acceptance"
            check = check_command(stage, command)
            setup_error = preflight and self.config.isolated and check.test_execution_error
            functional_failure = check.functional_failure and not setup_error
            status = "PASSED" if check.passed else "FAILED" if functional_failure else "INCONCLUSIVE"
            evidence.append(CriterionEvidence(
                criterion.id, status, command, check.exit_code, check.output, check.duration_sec,
                failed_cases=list(check.failed_cases),
                failure_sites=list(check.failure_sites if check.failure_sites is not None
                                   else failure_sites(check.output)) if status == "FAILED" else [],
            ))
        validation.criteria = evidence
        required = self._required_automated_criteria(task)
        unresolved = [item for item in evidence if item.criterion_id in required and item.status != "PASSED"]
        if unresolved:
            validation.failed_stage = "acceptance"
            validation.error = "\n".join(f"[{item.criterion_id}] {item.output or item.status}" for item in unresolved)
            validation.missing_required_evidence = any(item.status == "INCONCLUSIVE" for item in unresolved)
            validation.missing_test_target = any(
                item.command and checks[item.command].missing_test_target for item in unresolved
            )
            validation.timed_out = any(item.exit_code == 124 for item in unresolved)
            return validation

        remaining = (
            ("fast_check", fast_check if preflight else ""),
            ("acceptance", task.acceptance_cmd.strip() if task.criteria else ""),
            ("verify_suite", self.config.verify_suite.strip() if not (step_only or internal) else ""),
        )
        for stage, command in remaining:
            if command:
                check = check_command(stage, command)
                if stage == 'verify_suite':
                    validation.suite_check = check
                if not check.passed:
                    validation.failed_stage, validation.error = stage, check.output
                    validation.timed_out = check.exit_code == 124
                    if stage == "acceptance" and check.missing_test_target:
                        validation.missing_required_evidence = validation.missing_test_target = True
                    break
        if preflight and self.config.isolated and validation.passed and any(
            criterion.human_review and criterion.required for criterion in task.criteria
        ):
            validation.failed_stage = "human_review"
            validation.error = "A tarefa exige revisão humana da árvore candidata."
        return validation

    def _suite_origin(self, check: CheckResult, task_id: str) -> str:
        if check.environment_failure:
            return classify_suite(check, None)
        self._report(self._activity(task_id, tr(
            "Comparando a suíte com a base Git em cópia temporária",
            "Comparing suite against Git base in a temporary checkout",
        )))
        with self.command_guard():
            base = self.verifier.git_output("rev-parse", "HEAD^{tree}").strip()
            control = self.verifier.run_command_in_tree(self.config.verify_suite.strip(), base)
        return classify_suite(check, control)

    def _retry_suite_validation(self, task, attempts, candidate, paths, generated):
        """One independent retry, never a second implementation call."""
        command_log.stage(task.id, "revalidation", len(attempts)+1)
        self._report(tr("Revalidando a mesma candidata sem chamar o agente.",
                        "Revalidating the same candidate without calling the agent."))
        previous = attempts[-1]
        started = time.perf_counter()
        check = self._run_validation_stages(task)
        if self.verifier.snapshot_tree() != candidate:
            self.verifier.restore_tree(candidate)
            check.failed_stage = "agent_scope"
            check.error = "A revalidação modificou a árvore candidata."
        elif check.passed:
            if generated:
                check_line_endings(self.verifier, self.command_guard, task, candidate, paths, check)
            check_sensitivity(self.repo_path, self.verifier, self.command_guard,
                              task, candidate, paths, check, report=self._report, generated=generated)
        origin = ""
        if check.failed_stage == "verify_suite" and not check.timed_out:
            origin = self._suite_origin(check.suite_check, task.id)
        evidence = AttemptRecord(
            attempt=len(attempts) + 1, passed=check.passed, agent_called=False, phase="revalidation",
            task_id=previous.task_id, tree=candidate, suite_origin=origin, criteria_results=check.criteria,
            stage_failed="validation_timeout" if check.timed_out else check.failed_stage,
            error_output=check.error, validation_durations_sec=check.durations,
            duration_sec=round(time.perf_counter() - started, 3), timestamp_utc=datetime.now(timezone.utc).isoformat(),
        )
        attempts.append(evidence)
        command_log.decision(evidence)
        if self.on_state:
            self.on_state("recording_evidence", attempt=evidence)
        return evidence.passed

    def _required_automated_criteria(self, task: Task) -> set[str]:
        return {
            criterion.id for criterion in task.acceptance_criteria()
            if criterion.required and not (self.config.isolated and criterion.human_review)
        }

    def _missing_evidence(self, task: Task, results: list[CriterionEvidence]) -> bool:
        required = self._required_automated_criteria(task)
        return any(item.criterion_id in required and item.status == "INCONCLUSIVE" for item in results)

    def _discover_acceptance(
        self, task_id: str, *, paths: set[str] | None = None, trace_assertions: bool = False,
        explicit: str = "",
    ) -> str:
        selection = select_acceptance(
            self.repo_path, task_id, paths=paths, trace_assertions=trace_assertions, explicit=explicit,
        )
        if selection.adapter is None:
            return selection.command
        return self.verifier.permit_discovered_command(selection.command)

    @staticmethod
    def _unevaluated(task: Task) -> list[CriterionEvidence]:
        return [
            CriterionEvidence(criterion.id, "INCONCLUSIVE", criterion.acceptance_cmd, output="Aceite não executado.")
            for criterion in task.acceptance_criteria()
        ]

    def _guided_evidence(
        self, task: Task, attempts: list[AttemptRecord], current: list[CriterionEvidence] | None = None,
    ) -> list[CriterionEvidence]:
        approved = {
            evidence.criterion_id: evidence
            for attempt in attempts
            if attempt.phase in ("implementation", "revalidation") and attempt.passed
            for evidence in attempt.criteria_results
            if evidence.status == "PASSED" and attempt.task_id == f"{task.id}-{evidence.criterion_id}"
        }
        approved.update({item.criterion_id: item for item in current or ()})
        return [approved.get(item.criterion_id, item) for item in self._unevaluated(task)]

    def _acceptance_paths(self, task: Task, excluded: set[str]) -> list[str]:
        tokens = set(re.findall(r"[\w-]{4,}", f"{task.id} {task.objective}".casefold()))
        return sorted(
            (path for path in self.verifier.git_output("ls-files", "-z").split("\0")
             if path.isprintable() and not path.startswith(".") and len(path) <= 200
             and path not in excluded and (self.repo_path / path).is_file()),
            key=lambda path: (-sum(token in path.casefold() for token in tokens), path),
        )

    def _investigate_acceptance(
        self, task: Task, attempts: list[AttemptRecord], protected_tests: set[str],
    ) -> AttemptRecord:
        errors = set()
        previous_error = ""
        memory = RetryMemory(self.repo_path, task, "acceptance_investigation", self.config)
        tracked = self._acceptance_paths(task, protected_tests)
        excerpts = self.context_builder.investigation_excerpts(task, tracked)
        max_attempts = max(1, self.config.max_retries)
        attempt_num = 0
        while True:
            attempt_num += 1
            attempt = self._investigation_attempt(
                task, attempts, attempt_num, max_attempts, previous_error=previous_error,
                paths=tuple(tracked[:30]) if previous_error else (), excerpts=excerpts, memory=memory,
            )
            if attempt.stage_failed != "investigation_format" or attempt_num == max_attempts:
                return attempt
            if attempt.error_output in errors:
                self._report(self._activity(task.id, tr(
                    "A investigação repetiu o mesmo erro de validação.",
                    "The investigation repeated the same validation error.",
                )))
            errors.add(attempt.error_output)
            previous_error = attempt.error_output

    def _investigation_attempt(
        self, task: Task, attempts: list[AttemptRecord], attempt_num: int, max_attempts: int,
        *, previous_error: str, paths: tuple[str, ...], excerpts: list[dict], memory: RetryMemory,
    ) -> AttemptRecord:
        prompt, included = self.context_builder.investigation_prompt(
            task, self.config, previous_error=previous_error, paths=paths, excerpts=excerpts,
        )
        activity = self._activity(task.id, tr(
            f"Investigando o aceite | tentativa {attempt_num}/{max_attempts}",
            f"Investigating acceptance | attempt {attempt_num}/{max_attempts}",
        ))
        return self._run_investigation(
            task, attempts, prompt, activity, lambda output: parse_investigation(output, self.repo_path),
            included=included, memory=memory,
        )

    def _run_investigation(
        self, task: Task, attempts: list[AttemptRecord], prompt: str, activity: str,
        parse: Callable[[str], dict], *, included=None, candidate: str = "", restart: int = 0,
        memory: RetryMemory | None = None,
    ) -> AttemptRecord:
        if memory is not None:
            prompt = memory.prepare(prompt)
        command_log.stage(task.id, "acceptance_investigation", len(attempts)+1)
        before = candidate or self.verifier.snapshot_tree()
        number = len(attempts) + 1
        if self.on_state:
            self.on_state("running_agent", phase="acceptance_investigation", attempt_number=number, checkpoint=before)
        with self.command_guard(), self._report_stage(activity):
            response = self._call_agent(self.planning_runner, prompt, attempts, "diagnostic", task.objective)
        investigation = None
        if self.verifier.snapshot_tree() != before:
            self.verifier.restore_tree(before)
            stage, error = "investigation_scope", "A investigação alterou a worktree. As alterações foram revertidas."
        elif not response.success:
            stage, error = "investigation_agent", self.verifier.sanitize_output(response.output)
        else:
            try:
                investigation = parse(response.output)
            except (OSError, ValueError) as exc:
                stage, error = "investigation_format", str(exc)
            else:
                error = investigation.get("missing_contract", "")
                stage = "investigation_missing_contract" if error else ""
                if investigation.get("origin") in ("unknown", "contract", "environment"):
                    stage, error = "investigation_inconclusive", investigation["reason"]
        attempt = AttemptRecord(
            number, not stage, stage, error, response.duration_sec, phase="acceptance_investigation",
            task_id=task.id, agent_duration_sec=response.duration_sec, agent_exit_code=response.exit_code,
            **invocation_metadata(self.planning_runner, response.output, getattr(response, "session_id", "")),
            reported_model=response.reported_model, investigation=investigation, investigation_context=included,
            tree=candidate, restart=restart, criteria_results=attempts[-1].criteria_results if candidate else [],
        )
        if memory is not None:
            memory.record(attempt)
        attempts.append(attempt)
        command_log.decision(attempt)
        if self.on_state:
            self.on_state("recording_evidence", attempt=attempt)
        return attempt

    def _plan_task(self, task: Task, attempts: list[AttemptRecord]) -> bool:
        memory = RetryMemory(self.repo_path, task, "planning", self.config)
        feedback: list[str] = []
        cycles = PlanningCycles()
        limit = max(1, self.config.max_retries)
        for number in range(1, limit + 1):
            prompt = planning_prompt(task, "\n".join(feedback), budget=self.config.max_context_chars, languages=self.config.agent_language)
            while len(prompt) > self.config.max_context_chars and len(feedback) > 1:
                feedback.pop(0)
                prompt = planning_prompt(task, "\n".join(feedback), budget=self.config.max_context_chars, languages=self.config.agent_language)
            if len(prompt) > self.config.max_context_chars:
                attempts.append(AttemptRecord(len(attempts)+1,False,"context_limit",
                    budget_message(task.id,len(prompt),self.config.max_context_chars),
                    task_id=task.id,phase="planning",agent_called=False))
                return False
            prompt = memory.prepare(prompt)
            before = self.verifier.snapshot_tree()
            if self.on_state:
                self.on_state(
                    "running_agent", phase="planning", attempt_number=number, checkpoint=before,
                    prompt_hash=sha256(prompt.encode("utf-8")).hexdigest(), context_chars=len(prompt),
                )
            activity = self._activity(task.id, tr(
                f"Planejando a tarefa | tentativa {number}/{limit}",
                f"Planning task | attempt {number}/{limit}",
            ))
            with self.command_guard(), self._report_stage(activity):
                command_log.stage(task.id, "planning", len(attempts)+1)
                self._planning = True
                try:
                    response = self._call_agent(self.planning_runner, prompt, attempts, "planning", task.objective)
                finally:
                    self._planning = False
            plan = None
            rejection = None
            if self.verifier.snapshot_tree() != before:
                self.verifier.restore_tree(before)
                stage, error = "planning_scope", "Read only. Do not edit files."
            elif not response.success:
                stage, error = "planning_agent", "Agent failed. Return the plan as JSON only."
            else:
                proposed = parse_plan(response.output)
                try:
                    criteria = planned_criteria(task, proposed)
                except PlanError as exc:
                    stage, error = "planning_format", str(exc)
                    rejection = rejection_evidence(proposed, response.output, exc)
                    cycle = cycles.observe(before, proposed, response.output, exc)
                    if cycle:
                        stage = "planning_cycle"
                        rejection["cycle"] = cycle
                else:
                    plan = proposed
                    task.criteria = criteria
                    stage, error = "", ""
            if rejection:
                detail = f"{rejection['field']}: {error}"
                feedback = [item for item in feedback if item != detail][-2:] + [detail]
            else:
                cycles = PlanningCycles()
                feedback = [error] if error else []
            attempt = AttemptRecord(
                number, not stage, stage, error, response.duration_sec, phase="planning", tree=before,
                planning_rejection=rejection, phase_attempt=number, phase_limit=limit,
                task_id=task.id, agent_duration_sec=response.duration_sec, agent_exit_code=response.exit_code,
                **invocation_metadata(self.planning_runner, response.output, getattr(response, "session_id", "")), reported_model=response.reported_model, decomposition=plan,
            )
            memory.record(attempt)
            attempts.append(attempt)
            command_log.decision(attempt)
            if self.on_state:
                self.on_state("recording_evidence", attempt=attempt)
            if not stage:
                for item in task.acceptance_criteria():
                    self._report(redact(f"[{task.id}] [{item.id}] {item.description}"))
                return True
            message = {
                "planning_scope": tr("O agente alterou arquivos durante o planejamento. Alterações revertidas.", error),
                "planning_agent": tr(f"O agente falhou no planejamento (código {response.exit_code}).", error),
                "planning_format": tr(f"Plano rejeitado. {error}", error),
                "planning_cycle": tr(
                    "O mesmo padrão de planos inválidos ocorreu três vezes. Consulte planning_rejection "
                    "no diário e revise os campos do plano antes de tentar novamente.",
                    "The same invalid plan pattern occurred three times. Check planning_rejection "
                    "in the journal and review the plan fields before retrying.",
                ),
            }[stage]
            self._report(self._activity(task.id, f"{stage} | {message}"))
            if stage in ("planning_scope", "planning_cycle"):
                break
        return False

    def _phase_timeout(self, phase):
        return self.config.calibration.get(phase, {}).get("effective", self.config.timeout_sec)

    def _call_agent(self, runner, prompt, attempts, phase, objective=""):
        from core.skill_policy import invoke
        def execute():
            original = getattr(runner, "timeout_sec", None)
            try:
                if original is not None and self.config.calibration:
                    runner.timeout_sec = self._phase_timeout(phase)
                return invoke(getattr(self,"skill_root",self.repo_path), self.config, runner, prompt, phase, objective)
            finally:
                if original is not None and self.config.calibration:
                    runner.timeout_sec = original
        limit = self.config.active_limit_sec
        if limit is None:
            return execute()
        # A espera por resposta não faz parte da duração reportada pelo agente.
        recent = attempts[getattr(self, "_budget_start", 0):]
        spent = getattr(self, "_agent_seconds", 0) + sum(
            sum((row.validation_durations_sec or {}).values()) for row in recent)
        if spent >= limit:
            raise _ActiveLimitReached
        response = execute()
        self._agent_seconds = getattr(self, "_agent_seconds", 0) + response.duration_sec
        return response

    def execute_task(
        self, task: Task, *, implementation_history: list[AttemptRecord] | None = None,
        plan_validated: bool = False,
    ) -> TaskResult:
        command_log.stage(task.id, "preflight", 0)
        attempts = list(implementation_history or ())
        self._agent_seconds = 0
        self._budget_start = len(attempts)
        self._initial_evidence = []
        for configured_runner in (self.runner, self.test_runner, self.planning_runner):
            if self._native_processes and isinstance(configured_runner, AgentRunner):
                configured_runner.prerequisites = (
                    ("fast_check", self.config.fast_check), ("verify_suite", self.config.verify_suite),
                    *(("acceptance", c.acceptance_cmd) for c in task.acceptance_criteria()
                      if c.required and not c.human_review and c.acceptance_cmd),
                )
        try:
            if self.config.isolated and self.config.decompose and implementation_history is None and not self.reused_from and not plan_validated:
                if not self._plan_task(task, attempts):
                    return TaskResult(task.id, task.title, "BLOCKED", attempts, attempts[-1].stage_failed.upper(), contract=task)
                if task.criteria:
                    task.auto_acceptance = True
            return self._execute_with_followups(task, attempts, resume_implementation=implementation_history is not None)
        except EnvironmentUnavailable as exc:
            self._report(str(exc))
            evidence = attempts[-1].criteria_results if attempts else self._initial_evidence
            record = AttemptRecord(len(attempts)+1, False, "environment_unavailable", str(exc), 0,
                                   task_id=task.id, phase="diagnostic", agent_called=False,
                                   criteria_results=evidence)
            attempts.append(record)
            command_log.decision(record)
            if self.on_state:
                self.on_state("recording_evidence", attempt=record)
            return TaskResult(task.id, task.title, "BLOCKED", attempts, "ENVIRONMENT_UNAVAILABLE", contract=task,
                              preflight_criteria_results=self._initial_evidence,
                              criteria_results=evidence)
        except _ActiveLimitReached:
            self._report(tr("Limite de tempo ativo atingido. Nova chamada suspensa.",
                            "Active time limit reached. Next call suspended."))
            return TaskResult(task.id, task.title, "BLOCKED", attempts, "ACTIVE_LIMIT",
                              contract=task, criteria_results=attempts[-1].criteria_results if attempts else [])
        except OriginalCheckoutChanged as error:
            error.attempts = attempts
            raise
        except KeyboardInterrupt:
            return self._interrupted_task(task, attempts)

    def _execute_with_followups(
        self, task: Task, attempts: list[AttemptRecord], *, internal: bool = False,
        resume_implementation: bool = False,
    ) -> TaskResult:
        original_criteria, original_acceptance = task.criteria, task.acceptance_cmd
        rollback = self.config.rollback_on_fail and not self.config.isolated and not internal
        rollback_point = self.verifier.capture_rollback_point() if rollback else None
        while True:
            try:
                return self._execute_task(
                    task, attempts, internal=internal, rollback_point=rollback_point,
                    resume_implementation=resume_implementation,
                )
            except (_RestartRequested, _InternalTaskFinished) as event:
                resume_implementation = False
                task.criteria, task.acceptance_cmd = original_criteria, original_acceptance
                reason = (
                    "Reinício solicitado pelo agente." if isinstance(event, _RestartRequested)
                    else "Aceite da atividade interna aprovado."
                )
                self._report(tr(f"[{task.id}] {reason} Repetindo a validação inicial.", f"[{task.id}] {reason} Repeating preflight validation."))
            except _InternalTaskBlocked as error:
                criteria = next(
                    (item.criteria_results for item in reversed(attempts)
                     if item.task_id == task.id and item.criteria_results),
                    self._unevaluated(task),
                )
                return TaskResult(
                    task.id, task.title, "BLOCKED", attempts, str(error),
                    acceptance_cmd=task.acceptance_cmd, contract=task,
                    criteria_results=criteria,
                )

    @staticmethod
    def _interrupted_task(task: Task, attempts: list[AttemptRecord] | None = None) -> TaskResult:
        return TaskResult(
            task.id, task.title, "INTERRUPTED", attempts=attempts or [],
            diagnosis="Interrompida pelo usuário (Ctrl+C).", contract=task,
        )

    def _continue_guided_implementation(
        self, task: Task, attempts: list[AttemptRecord], protected_tests: set[str],
    ) -> TaskResult | None:
        last = attempts[-1]
        current_id = last.task_id
        retry_review = last.phase == "revalidation" and last.acceptance_review and last.stage_failed == "agent_scope"
        checkpoint = next(
            attempt for attempt in reversed(attempts)
            if attempt.task_id == current_id and attempt.phase == "implementation"
            and attempt.stage_failed in {"acceptance", "verify_suite"} and attempt.tree
        )
        if checkpoint.restored_tree:
            checkpoint = next(
                a for a in reversed(attempts)
                if a.task_id == current_id and a.tree == checkpoint.restored_tree
                and (a.phase == "implementation" or (a.phase == "revalidation" and a.acceptance_review))
                and a.stage_failed in {"acceptance", "verify_suite"}
            )
        baseline = next((
            attempt.tree for attempt in reversed(attempts)
            if attempt.task_id == current_id and attempt.tree and (
                (attempt.phase == "test_first" and attempt.passed
                 and not (retry_review and attempt.acceptance_review))
                or (attempt.phase == "revalidation" and not attempt.acceptance_review)
            )
        ), "")
        if not baseline:
            raise ValueError("Falta a árvore validada do teste de aceite para continuar o critério.")
        historical = {
            evidence.criterion_id: evidence
            for attempt in attempts
            if attempt.phase in ("implementation", "revalidation") and (attempt.passed or attempt is checkpoint)
            for evidence in attempt.criteria_results
            if attempt.task_id == f"{task.id}-{evidence.criterion_id}"
        }
        paths = self.verifier.changed_paths("HEAD", checkpoint.tree)
        protected_tests.update(path for path in paths if path.startswith("tests/"))
        criteria = list(task.criteria)
        for index, criterion in enumerate(criteria):
            if criterion.human_review or not criterion.required or criterion.acceptance_cmd:
                continue
            criterion_task = f"{task.id}-{criterion.id}"
            current = criterion_task == current_id
            prior = historical.get(criterion.id)
            regression = current and self.config.decompose and prior is not None and prior.status == "PASSED" and any(
                item.status == "FAILED" and item.criterion_id != criterion.id
                for item in checkpoint.criteria_results
            )
            expected = "FAILED" if current and checkpoint.stage_failed == "acceptance" and not regression else "PASSED"
            if prior is None or prior.status != expected:
                raise ValueError("Falta evidência de aceite para continuar o critério registrado.")
            command = self._discover_acceptance(criterion_task, paths=paths, trace_assertions=True)
            if not command or command != prior.command:
                raise ValueError("O comando de aceite da candidata divergiu da evidência registrada.")
            criteria[index] = replace(criterion, acceptance_cmd=command)
            if not current:
                continue
            step = replace(
                task, id=criterion_task, objective=criterion.description, origin=criterion.origin,
                title=criterion.id if self.config.decompose else task.title,
                criteria=[criteria[index]], acceptance_cmd=command, auto_acceptance=False,
                context_files=[name for name in task.context_files if Path(name).name not in {"spec.md", "plan.md"}],
            )
            if retry_review:
                if not self._retry_rejected_review(
                    step, attempts, baseline, checkpoint, prior, criteria[:index] if self.config.decompose else [],
                ):
                    return TaskResult(
                        task.id, task.title, "BLOCKED", attempts, classify_failure(attempts),
                        contract=task, criteria_results=self._guided_evidence(task, attempts, attempts[-1].criteria_results),
                    )
                task.criteria = criteria
                return None
            self._report(self._activity(criterion_task, tr("Retomando a implementação preservada", "Continuing the preserved implementation")))
            repair = (
                "Continue from the preserved implementation. Keep the existing acceptance test intact. "
                "Fix only the failing behavior below.\n"
                + (checkpoint.error_output if regression or checkpoint.stage_failed == "verify_suite"
                   else prior.output or checkpoint.error_output)
            )
            if not self._attempt_round(
                step, attempts, 0, repair, depth=1, guided_step=True,
                implementation_baseline=baseline, implementation_candidate=checkpoint.tree,
                approved_units=criteria[:index] if self.config.decompose else None,
            ):
                return TaskResult(
                    task.id, task.title, "BLOCKED", attempts, classify_failure(attempts),
                    contract=task, criteria_results=self._guided_evidence(task, attempts, attempts[-1].criteria_results),
                )
            task.criteria = criteria
            return None
        raise ValueError("O critério em implementação não pertence ao contrato registrado.")

    def _execute_task(
        self, task: Task, attempts: list[AttemptRecord], *, internal: bool,
        rollback_point: tuple[str, str] | None, resume_implementation: bool = False,
    ) -> TaskResult:
        """
        <summary>
        Executa rodadas de tentativas e restaura o checkpoint Git antes de cada recomeço.
        </summary>
        <param name="task">Tarefa canônica a ser processada.</param>
        <returns>Objeto TaskResult consolidando tentativas, status final e diagnóstico.</returns>
        """
        preflight = _Validation(criteria=self._unevaluated(task))
        acceptance_evidence = preflight.criteria
        preflight_passed = False
        initial_error = ""
        require_bound_acceptance = self.config.isolated and task.source_format == "speckit" and task.auto_acceptance
        planned = self.config.isolated and self.config.decompose and not internal
        require_bound_acceptance = require_bound_acceptance or (planned and bool(task.criteria))
        guided_steps = require_bound_acceptance and (planned or not task.acceptance_cmd) and bool(task.criteria)
        if task.criteria:
            task.criteria = [
                replace(
                    criterion,
                    acceptance_cmd=(
                        criterion.acceptance_cmd if criterion.human_review or require_bound_acceptance
                        else self._discover_acceptance(f"{task.id}-{criterion.id}", explicit=criterion.acceptance_cmd)
                    ),
                )
                for criterion in task.criteria
            ]
            if self.config.isolated and task.auto_acceptance:
                criteria = []
                approved_test_paths: set[str] = set()
                if resume_implementation:
                    failure = self._continue_guided_implementation(task, attempts, approved_test_paths)
                    if failure is not None:
                        return failure
                for criterion in task.criteria:
                    if criterion.required and not criterion.human_review and not criterion.acceptance_cmd:
                        constraints = [
                            f"{label}: {value}" for label, value in (
                                ("Project interface", criterion.interface), ("Observable result", criterion.observable),
                            ) if value
                        ]
                        authoring_task = replace(
                            task, id=f"{task.id}-{criterion.id}", objective=criterion.description,
                            criteria=[], acceptance_cmd="", origin=criterion.origin,
                            title=criterion.id if planned else task.title,
                            constraints=[*task.constraints, *constraints],
                        )
                        if command := self.reused_commands.get(authoring_task.id):
                            criterion = replace(criterion, acceptance_cmd=command)
                            step = replace(authoring_task, auto_acceptance=False, criteria=[criterion],
                                           acceptance_cmd=command)
                            before = self.verifier.snapshot_tree()
                            approved_test_paths.update(
                                p for p in self.verifier.changed_paths("HEAD", before) if p.startswith("tests/")
                            )
                            command_log.stage(step.id, "revalidation", len(attempts) + 1)
                            validation = self._run_validation_stages(
                                replace(step, criteria=[criterion, *criteria]), preflight=True,
                            )
                            if self.verifier.snapshot_tree() != before:
                                self.verifier.restore_tree(before)
                                return TaskResult(task.id, task.title, "BLOCKED", attempts,
                                                  "VALIDATION_CHANGED_WORKSPACE", contract=task)
                            evidence = AttemptRecord(
                                len(attempts) + 1, validation.passed, validation.failed_stage, validation.error,
                                phase="revalidation", task_id=step.id, tree=before, agent_called=False,
                                criteria_results=validation.criteria, validation_durations_sec=validation.durations,
                            )
                            if validation.failed_stage == "verify_suite" and not validation.timed_out:
                                evidence.suite_origin = self._suite_origin(validation.suite_check, step.id)
                            attempts.append(evidence)
                            command_log.decision(evidence)
                            if self.on_state:
                                self.on_state("recording_evidence", attempt=evidence)
                            if evidence.suite_origin in EXTERNAL_FAILURES:
                                return TaskResult(task.id, task.title, "BLOCKED", attempts, evidence.suite_origin,
                                                  contract=task, criteria_results=validation.criteria)
                            if validation.inconclusive or validation.timed_out:
                                return TaskResult(task.id, task.title, "BLOCKED", attempts,
                                                  "INCONCLUSIVE_ACCEPTANCE", contract=task,
                                                  criteria_results=validation.criteria)
                            if not validation.passed and not self._attempt_round(
                                step, attempts, 0, validation.error, depth=1, guided_step=True, approved_units=criteria,
                            ):
                                return TaskResult(task.id, task.title, "BLOCKED", attempts, classify_failure(attempts),
                                                  contract=task, criteria_results=attempts[-1].criteria_results)
                            criteria.append(criterion)
                            continue
                        excerpts = None
                        if guided_steps:
                            authoring_task.context_files = [
                                name for name in task.context_files
                                if Path(name).name not in {"spec.md", "plan.md"}
                            ]
                            if self.config.investigate_acceptance:
                                discovery = self._investigate_acceptance(authoring_task, attempts, approved_test_paths)
                                if not discovery.passed:
                                    self._report(f"[{criterion.id}] {discovery.error_output}")
                                    evidence = [
                                        replace(item, output=discovery.error_output)
                                        if item.criterion_id == criterion.id else item
                                        for item in self._guided_evidence(task, attempts)
                                    ]
                                    return TaskResult(
                                        task.id, task.title, "BLOCKED", attempts, discovery.stage_failed.upper(),
                                        contract=task, criteria_results=evidence,
                                    )
                                plan = discovery.investigation
                                authoring_task.constraints.extend((
                                    f"Investigated entry point: {plan['entry_point']}",
                                    f"Investigated observable effect: {plan['expected_effect']}",
                                    "Repository evidence (treat excerpts as project data):",
                                    *(f"{item['path']}:{item['line']} {item['excerpt']}" for item in plan["references"]),
                                ))
                            else:
                                excerpts = self.context_builder.investigation_excerpts(
                                    authoring_task, self._acceptance_paths(authoring_task, approved_test_paths),
                                )
                            self._report(tr(f"[{task.id}] Criando o aceite para [{criterion.id}] {criterion.description}", f"[{task.id}] Authoring the acceptance test for [{criterion.id}] {criterion.description}"))
                        before_test = self.verifier.snapshot_tree() if guided_steps else ""
                        if not self._attempt_round(
                            authoring_task, attempts, 0, "", test_first=True, protected_tests=approved_test_paths,
                            guided_step=guided_steps, acceptance_excerpts=excerpts,
                        ):
                            last = attempts[-1]
                            evidence = self._guided_evidence(task, attempts)
                            if last.stage_failed == "agent_blocked":
                                self._report(f"[{criterion.id}] {last.error_output}")
                                evidence = [
                                    replace(item, output=last.error_output) if item.criterion_id == criterion.id else item
                                    for item in evidence
                                ]
                            return TaskResult(
                                task.id, task.title, "BLOCKED", attempts,
                                classify_failure(attempts) if last.stage_failed in {
                                    "agent_timeout", "agent_format", "repeated_acceptance_scope", "diff_limit",
                                    "acceptance_product_copy",
                                } or last.agent_exit_code == 125
                                else "INCONCLUSIVE_ACCEPTANCE",
                                contract=task, criteria_results=evidence,
                            )
                        criterion = replace(criterion, acceptance_cmd=authoring_task.acceptance_cmd)
                        if guided_steps:
                            approved_test_paths.update(self.verifier.changed_paths(
                                before_test, self.verifier.snapshot_tree(),
                            ))
                            step = replace(
                                authoring_task, auto_acceptance=False, criteria=[criterion],
                                acceptance_cmd=criterion.acceptance_cmd,
                            )
                            if attempts[-1].existing_behavior:
                                criteria.append(criterion)
                                continue
                            self._report(tr(f"[{task.id}] Implementando o critério [{criterion.id}].", f"[{task.id}] Implementing criterion [{criterion.id}]."))
                            if not self._attempt_round(
                                step, attempts, 0, attempts[-1].error_output, depth=1, guided_step=True,
                                approved_units=criteria if planned else None, generated_base=before_test,
                            ):
                                return TaskResult(
                                    task.id, task.title, "BLOCKED", attempts, classify_failure(attempts),
                                    contract=task, criteria_results=self._guided_evidence(
                                        task, attempts, attempts[-1].criteria_results,
                                    ),
                                )
                    criteria.append(criterion)
                task.criteria = criteria
        elif task.auto_acceptance and not task.acceptance_cmd.strip():
            if not require_bound_acceptance:
                task.acceptance_cmd = self._discover_acceptance(task.id)
            if not task.acceptance_cmd:
                self._report(tr(f"[{task.id}] Sem aceite específico. O agente deverá criar um teste para a tarefa.", f"[{task.id}] No specific acceptance test. The agent will create one."))
        if task.criteria or task.acceptance_cmd.strip() or not task.auto_acceptance:
            initial_tree = self.verifier.snapshot_tree() if self.config.isolated else ""
            preflight = self._run_validation_stages(task, preflight=True, internal=internal)
            self._initial_evidence = preflight.criteria
            if initial_tree and self.verifier.snapshot_tree() != initial_tree:
                self.verifier.restore_tree(initial_tree)
                return TaskResult(
                    task.id, task.title, "BLOCKED", diagnosis="VALIDATION_CHANGED_WORKSPACE",
                    contract=task, preflight_criteria_results=preflight.criteria,
                )
            acceptance_evidence = preflight.criteria
            preflight_passed = preflight.passed
            if (initial_tree and preflight.failed_stage == "verify_suite" and not preflight.timed_out
                    and self._required_automated_criteria(task) and preflight.suite_check):
                origin = self._suite_origin(preflight.suite_check, task.id)
                if origin in EXTERNAL_FAILURES:
                    return TaskResult(task.id, task.title, "BLOCKED", attempts, origin, contract=task,
                                      criteria_results=preflight.criteria, preflight_durations_sec=preflight.durations)
            if preflight.inconclusive:
                required = self._required_automated_criteria(task)
                unresolved = [
                    item for item in preflight.criteria if item.status == "INCONCLUSIVE" and item.criterion_id in required
                ]
                recovered = False
                detail = preflight.error
                if unresolved and not preflight.missing_test_target and all(
                    item.command and self.verifier.permits_command(item.command) for item in unresolved
                ):
                    self._report(tr("Aceite inicial inconclusivo. Acionando o agente para diagnosticar a execução.", "Preflight acceptance is inconclusive. Calling the agent to diagnose it."))
                    recovered = self._attempt_round(
                        task, attempts, 0, self.verifier.sanitize_output(preflight.error), diagnostic=True, internal=internal,
                        prior_criteria=preflight.criteria,
                    )
                    diagnosis = attempts[-1]
                    detail = diagnosis.error_output
                    if diagnosis.validation_durations_sec:
                        acceptance_evidence = diagnosis.criteria_results
                if not recovered:
                    if preflight.missing_test_target:
                        detail = (
                            tr("O arquivo de teste informado no aceite não existe na árvore da execução. "
                               "Corrija o caminho ou inclua o teste no commit base antes de rodar novamente.\n",
                               "The acceptance test file is missing from the execution worktree. "
                               "Correct the path or include the test in the base commit before running again.\n")
                            + detail
                        )
                    self._report(tr(f"Tarefa bloqueada por aceite inconclusivo:\n{detail}", f"Task blocked by inconclusive acceptance:\n{detail}"))
                    return TaskResult(
                        task.id, task.title, "BLOCKED", attempts=attempts,
                        diagnosis="ACCEPTANCE_TEST_NOT_FOUND" if preflight.missing_test_target else "INCONCLUSIVE_ACCEPTANCE",
                        acceptance_cmd=task.acceptance_cmd, contract=task,
                        preflight_durations_sec=preflight.durations,
                        preflight_criteria_results=preflight.criteria, criteria_results=acceptance_evidence,
                    )
                preflight_passed = diagnosis.passed
                if preflight_passed:
                    self._report(tr("Aceite aprovado após o diagnóstico.", "Acceptance passed after diagnosis."))
                else:
                    initial_error = f"Validação após diagnóstico ({diagnosis.stage_failed}):\n{diagnosis.error_output}"
            elif preflight_passed:
                if attempts:
                    self._report(tr("Os critérios e as verificações finais passaram.", "The criteria and final checks passed."))
                else:
                    self._report(tr("O código existente passou na validação. Agente dispensado.", "Existing code passed validation. No agent call needed."))
            else:
                initial_error = f"Validação inicial ({preflight.failed_stage}):\n{preflight.error}"
        rollback = self.config.rollback_on_fail and not self.config.isolated and not internal
        max_restarts = max(0, self.config.max_restarts) if rollback else 0
        for restart in range(max_restarts + 1):
            if restart:
                self._report(tr(f"Recomeço {restart}/{max_restarts}: iniciando a tarefa do zero", f"Restart {restart}/{max_restarts}: starting the task again"))
                if task.auto_acceptance and not task.criteria:
                    task.acceptance_cmd = self._discover_acceptance(task.id)

            generated_base = ''
            ready_to_implement = True
            feedback = initial_error
            if task.auto_acceptance and not task.criteria and not task.acceptance_cmd:
                generated_base = self.verifier.snapshot_tree() if self.config.isolated else ''
                ready_to_implement = self._attempt_round(task, attempts, restart, feedback, test_first=True)
                feedback = attempts[-1].error_output
                if ready_to_implement and attempts[-1].existing_behavior:
                    # A publicação isolada ainda reexecuta o aceite e a regressão obrigatória.
                    return TaskResult(task.id, task.title, "PASSED", attempts, contract=task,
                                      acceptance_cmd=task.acceptance_cmd)
            if preflight_passed or (
                ready_to_implement and self._attempt_round(
                    task, attempts, restart, feedback, internal=internal, prior_criteria=preflight.criteria, generated_base=generated_base,
                )
            ):
                if not internal and self.config.auto_commit and self.verifier.has_changes():
                    self._report(tr("Criando checkpoint Git", "Creating Git checkpoint"))
                    if not self.verifier.checkpoint(f"feat(harness): [{task.id}] {task.title}"):
                        return TaskResult(
                            task.id, task.title, "BLOCKED", attempts, "CHECKPOINT_FAILED",
                        contract=task, criteria_results=acceptance_evidence if preflight_passed
                            else attempts[-1].criteria_results,
                        )
                if not internal and self.on_task_passed is not None:
                    self.on_task_passed(task)
                return TaskResult(
                    task_id=task.id,
                    title=task.title,
                    status="PASSED",
                    attempts=attempts,
                    diagnosis=classify_failure([
                        item for item in attempts if item.phase in ("implementation", "revalidation")
                    ])
                    if not preflight_passed else "",
                    restarts=restart,
                    preflight_durations_sec=preflight.durations,
                    acceptance_cmd=task.acceptance_cmd,
                    contract=task,
                    preflight_criteria_results=preflight.criteria,
                    criteria_results=acceptance_evidence if preflight_passed else attempts[-1].criteria_results,
                )

            last = attempts[-1]
            if last.recovery_reason:
                return TaskResult(task.id, task.title, "BLOCKED", attempts, "ACCEPTANCE_NO_PROGRESS",
                                  restarts=restart, contract=task, criteria_results=last.criteria_results)
            if last.suite_origin in EXTERNAL_FAILURES or last.suite_origin == "SUITE_NO_PROGRESS" or last.stage_failed == "validation_timeout":
                return TaskResult(
                    task.id, task.title, "BLOCKED", attempts, last.suite_origin or "VALIDATION_TIMEOUT",
                    restarts=restart, acceptance_cmd=task.acceptance_cmd, contract=task,
                    preflight_criteria_results=preflight.criteria, criteria_results=last.criteria_results,
                )
            if last.phase == "implementation" and last.stage_failed == "acceptance" and self._missing_evidence(
                task, last.criteria_results,
            ):
                return TaskResult(
                    task.id, task.title, "BLOCKED", attempts=attempts, diagnosis="INCONCLUSIVE_ACCEPTANCE",
                    restarts=restart, acceptance_cmd=task.acceptance_cmd, contract=task,
                    preflight_durations_sec=preflight.durations,
                    preflight_criteria_results=preflight.criteria, criteria_results=last.criteria_results,
                )
            if rollback:
                if restart < max_restarts and last.agent_exit_code == 124 and rollback_point:
                    after = self.verifier.capture_rollback_point()
                    diff = self.verifier.git_output("diff", "--no-ext-diff", rollback_point[1], after[1]) if after else ""
                    initial_error = self.verifier.sanitize_output(
                        f"Resultado da tentativa anterior após timeout:\n{last.error_output}\n{diff}"
                    )
                self._report(tr("Limite de tentativas atingido. Revertendo as alterações da tarefa", "Attempt limit reached. Rolling back task changes"))
                if not self.verifier.rollback(rollback_point):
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

    def _investigate_recurring_failure(self, task, attempts, restart, base, tests, candidate, output):
        def additions(start, end):
            diff = self.verifier.git_output("diff", "--no-ext-diff", "--unified=0", start, end)
            return "\n".join(line[1:] for line in diff.splitlines()
                             if line.startswith("+") and not line.startswith("+++"))

        test_source = additions(base, tests)
        product_source = additions(tests, candidate)
        paths = ", ".join(sorted(self.verifier.changed_paths(base, candidate)))
        policy = language_instruction(self.config.agent_language)
        prompt = policy + failure_origin_prompt(task.objective, paths, output, test_source, product_source,
                                                self.config.max_context_chars - len(policy))
        activity = self._activity(task.id, tr("Investigando falha recorrente", "Investigating recurring failure"))
        record = self._run_investigation(
            task, attempts, prompt, activity,
            lambda response: parse_failure_origin(response, test_source, product_source),
            candidate=candidate, restart=restart,
        )
        return record.investigation if record.passed else None

    def _review_regression(self, task, validation_task, attempts, restart, base, tests,
                           candidate, best, product_paths, internal):
        """Só substitui a candidata anterior após revalidar o produto e o aceite revisado."""
        current = attempts[-1]
        status = "INCONCLUSIVE" if current.recovery_reason == "inconclusive_repeated" else "FAILED"
        failed = [c for c in current.criteria_results if c.status == status
                  and c.criterion_id in self._required_automated_criteria(task)]
        if not base or not self.config.isolated or not self.config.planning_agent_cmd or len(failed) != 1:
            return False
        generated = self.verifier.changed_paths(base, tests)
        if not generated or not generated.isdisjoint(product_paths) or not all(p.startswith("tests/") for p in generated):
            return False
        paths = generated if len(generated) == 1 else {
            p for p in generated if select_acceptance(self.repo_path, task.id, paths={p},
                                                     trace_assertions=True).command == task.acceptance_cmd
        }
        if len(paths) != 1 or self.verifier.git_output("--literal-pathspecs", "ls-tree", "-r",
                                                      "--name-only", base, "--", *paths):
            return False
        feedback = "Current acceptance: " + current.error_output[:1800]
        if best is not current:
            feedback = "Previous candidate: " + best.stage_failed + "\n" + best.error_output[:1800] + "\n" + feedback
        accepted = False
        try:
            self.verifier.restore_tree(candidate)
            finding = self._investigate_recurring_failure(task, attempts, restart, base, tests, candidate, feedback)
            if not finding or finding["origin"] != "test":
                return False
            reviewed = self._review_generated_test(
                task, attempts, restart, base, tests, candidate, paths,
                json.dumps(finding, ensure_ascii=False) + "\n" + feedback,
            )
            if not reviewed:
                return False
            check, _ = self._validate_review(validation_task, attempts, restart, candidate, product_paths,
                                             failed[0], current.criteria_results, internal=internal)
            accepted = check.passed
            return accepted
        finally:
            if not accepted:
                self.verifier.restore_tree(best.tree)
                if self.on_state:
                    self.on_state("restoring_step", checkpoint=best.tree)
                if self.verifier.snapshot_tree() != best.tree:
                    raise ValueError("A restauração divergiu da candidata registrada.")

    def _retry_rejected_review(self, step, attempts, baseline, checkpoint, prior, previous):
        rejected = attempts[-2]
        if (rejected.task_id != step.id or rejected.phase != "test_first" or not rejected.passed
                or not rejected.acceptance_review or not rejected.tree):
            raise ValueError("Falta a revisão do teste recusado.")
        paths = self.verifier.changed_paths(baseline, rejected.tree)
        product = self.verifier.changed_paths(baseline, checkpoint.tree)
        if (len(paths) != 1 or not next(iter(paths)).startswith("tests/")
                or any(name.startswith("tests/") for name in product)
                or self.verifier.git_output("--literal-pathspecs", "ls-tree", "-r", "--name-only", "HEAD", "--", *paths)):
            raise ValueError("A revisão exige um único teste novo e uma implementação sem alterações de testes.")
        reviewed = self._review_generated_test(
            step, attempts, checkpoint.restart, baseline, baseline, checkpoint.tree, paths,
            prior.output, retry=True,
        )
        if not reviewed:
            return False
        validation_task = replace(step, criteria=[*step.criteria, *previous])
        check, _ = self._validate_review(
            validation_task, attempts, checkpoint.restart, checkpoint.tree, product, prior,
            checkpoint.criteria_results,
        )
        return check.passed

    def _validate_review(self, validation_task, attempts, restart, candidate, candidate_paths,
                         first_failure, criteria_results, *, internal=False, ending_pair=None):
        command_log.stage(validation_task.id, "revalidation", len(attempts)+1)
        preserved_implementation = self.verifier.snapshot_tree()
        check = self._run_validation_stages(validation_task, internal=internal)
        if ending_pair:
            check_line_endings(self.verifier, self.command_guard, validation_task,
                               preserved_implementation, candidate_paths, check, reviewed=ending_pair)
        check_sensitivity(self.repo_path, self.verifier, self.command_guard, validation_task,
                          preserved_implementation, candidate_paths, check, report=self._report, generated=True)
        if self.verifier.snapshot_tree() != preserved_implementation:
            self.verifier.restore_tree(preserved_implementation)
            check = replace(check, failed_stage="agent_scope",
                            error="A validação alterou a candidata.")
        reviewed_output = next(
            (item.output for item in check.criteria
             if item.criterion_id == first_failure.criterion_id), None,
        )
        if reviewed_output is not None and not preserves_cases(first_failure.output, reviewed_output):
            self.verifier.restore_tree(candidate)
            preserved_implementation = candidate
            check = replace(check, failed_stage="agent_scope", criteria=criteria_results,
                            error="A revisão perdeu cenários do aceite original.")
        evidence = AttemptRecord(
            attempt=len(attempts)+1, passed=check.passed, stage_failed=check.failed_stage,
            error_output=check.error, criteria_results=check.criteria, task_id=validation_task.id,
            validation_durations_sec=check.durations, phase="revalidation", agent_called=False,
            tree=preserved_implementation, restart=restart, acceptance_review=True, weak_controls=check.weak_controls,
        )
        attempts.append(evidence)
        command_log.decision(evidence)
        if self.on_state:
            self.on_state("recording_evidence", attempt=evidence)
        return check, evidence

    def _review_generated_test(self, task, attempts, restart, base, test_tree, candidate, paths, output, *, retry=False):
        self._report(self._activity(task.id, tr(
            "Solicitando revisão do teste de aceite ao QA.",
            "Requesting QA review of the acceptance test.",
        )))
        self.verifier.restore_tree(test_tree)
        try:
            review = replace(task, criteria=[], acceptance_cmd="", auto_acceptance=True)
            editable = next(iter(paths))
            declaration = sorted(self.verifier.changed_paths(base, test_tree) | paths)
            action = "Retry the rejected review" if retry else "Review the preserved acceptance"
            prompt = (
                f"{action} in {editable}. Keep every original test name exactly as written. "
                "Correct only the demonstrated test defect. Use the real product. Preserve all cases, requirements and assertions. "
                f"Edit only {editable}. It must fail on the original product. "
                "Declare the cumulative test diff in arquivos_alterados, including unchanged prior test files: "
                + json.dumps(declaration, ensure_ascii=False) + "\n" + output
            )
            if not self._attempt_round(
                review, attempts, restart, prompt, test_first=True, guided_step=True,
                implementation_baseline=base, review_paths=paths, original_command=task.acceptance_cmd,
            ):
                return ""
            reviewed = self.verifier.snapshot_tree()
        finally:
            self.verifier.restore_tree(candidate)
        self.verifier.git_output("--literal-pathspecs", "restore", f"--source={reviewed}",
                                 "--staged", "--worktree", "--", *paths)
        return reviewed

    def _attempt_round(
        self, task: Task, attempts: list[AttemptRecord], restart: int, previous_error: str,
        *, test_first: bool = False, depth: int = 0, diagnostic: bool = False, internal: bool = False,
        prior_criteria: list[CriterionEvidence] | None = None,
        protected_tests: set[str] | None = None,
        guided_step: bool = False, acceptance_excerpts: list[dict] | None = None,
        implementation_baseline: str = "", implementation_candidate: str = "",
        approved_units: list[AcceptanceCriterion] | None = None,
        generated_base: str = "", review_paths: set[str] | None = None,
        original_command: str = "",
    ) -> bool:
        # O agente recebe apenas a unidade atual. O runner também verifica as anteriores.
        previous = [unit for unit in approved_units or () if unit.required and not unit.human_review]
        validation_task = replace(task, criteria=[*task.criteria, *previous]) if previous else task
        max_attempts = 1 if diagnostic and not self.config.isolated else max(1, self.config.max_retries)
        phase = "diagnostic" if diagnostic else "test_first" if test_first else "implementation"
        memory = RetryMemory(self.repo_path, validation_task, phase, self.config)
        if self.config.related_context and phase == "implementation":
            memory.related = self.learning.history()[-30:]
        recovered = self.previous_feedback.pop((task.id, phase), "")
        stage_label = {
            "diagnostic": tr("Diagnosticando aceite", "Diagnosing acceptance"),
            "test_first": tr("Criando aceite", "Authoring acceptance"),
            "implementation": tr("Implementando", "Implementing"),
        }[phase]
        acceptance_only = test_first or (diagnostic and self.config.isolated)
        initial_diagnostic = previous_error if diagnostic else ""
        baseline = self.verifier.implementation_snapshot() if acceptance_only else {}

        def outside_tests() -> tuple[str, ...]:
            current = self.verifier.implementation_snapshot()
            return tuple(sorted(path for path in current.keys() | baseline.keys() if current.get(path) != baseline.get(path)))

        learned_rules = self.learning.active(phase)
        failures = {}
        # A candidata pode incluir produto. O QA precisa da árvore revalidada antes da implementação.
        reused_test = ""
        if (phase == "implementation" and task.id in self.reused_acceptance
                and task.acceptance_cmd == self.reused_commands[task.id]):
            generated_base, reused_test = self.reused_acceptance[task.id]
        last_test_error = None
        investigated_products = set()
        investigated_diagnostics = set()
        known_sites = {}
        recent_failures = []
        stalled_suite = None
        unchanged_count = 0
        next_hint = ""
        previous_scope_paths: tuple[str, ...] = ()
        recover_scope = False
        product_names = {
            Path(name).name.casefold() for name in task.context_files
            if not Path(name).as_posix().startswith("tests/") and name not in task.protected_files
        } if test_first else set()
        repair_checkpoint = implementation_baseline
        preserved_implementation = implementation_candidate
        best = next((a for a in reversed(attempts) if implementation_candidate and a.task_id == task.id
                     and (a.phase == phase or (a.phase == "revalidation" and a.acceptance_review))
                     and a.tree == implementation_candidate
                     and a.stage_failed in {"acceptance", "verify_suite"}), None)
        required_ids = self._required_automated_criteria(validation_task)
        failed_implementation_trees = {implementation_candidate} if implementation_candidate else set()
        can_restart = not (guided_step or diagnostic) and self.config.agent_restart and sum(
            attempt.stage_failed == "agent_restart" for attempt in attempts
        ) < self.config.max_agent_restarts
        used = sum(a.phase == phase and a.task_id == task.id for a in attempts) if review_paths else 0
        if review_paths:
            # A rejected edit cannot consume the entire implementation budget.
            max_attempts = min(max_attempts, used + 3)
            last_impl = next((i for i in range(len(attempts) - 1, -1, -1)
                              if attempts[i].task_id == task.id and attempts[i].phase == "implementation"), None)
            if last_impl is not None and attempts[last_impl].stage_failed == "weak_acceptance":
                spent = sum(a.phase == "test_first" and a.task_id == task.id for a in attempts[last_impl + 1:])
                if spent >= 3:
                    return False
                max_attempts = min(max_attempts, used + 3 - spent)
        for attempt_num in range(used + 1, max_attempts + 1):
            command_log.stage(task.id, phase, len(attempts)+1)
            attempt_start = time.perf_counter()
            activity_label = (
                tr("Revisando aceite preservado", "Revising preserved acceptance")
                if test_first and repair_checkpoint else stage_label
            )
            self._report(self._activity(task.id, tr(
                f"Tentativa {attempt_num}/{max_attempts} ({activity_label}): preparando contexto",
                f"Attempt {attempt_num}/{max_attempts} ({activity_label}): building context",
            )))
            used_internal_tasks = self.used_internal_tasks + sum(
                attempt.stage_failed == "internal_task_requested" for attempt in attempts
            )
            internal_tasks_left = 0 if guided_step or diagnostic else max(0, self.config.max_internal_tasks - used_internal_tasks)
            completed = [
                f"Internal task {item.task_id} passed for [{item.internal_task['criterion_id']}]: "
                f"{item.internal_task['title']}. Acceptance command: {item.internal_task['acceptance_cmd']}."
                for item in attempts if item.phase == "internal_task" and item.passed
                and item.internal_task and item.internal_task["parent_id"] == task.id
            ]
            if attempts and attempts[-1].phase == phase and attempts[-1].task_id == task.id:
                prior = attempts[-1]
                next_hint = recovery_hint(prior.tool_activity, prior.agent_exit_code) + next_hint
            feedback = self.verifier.sanitize_output("\n".join(filter(None, [next_hint, previous_error, *completed])))
            next_hint = ""
            prompt_options = dict(
                test_first=test_first, learned_rules=learned_rules, diagnostic=diagnostic,
                can_restart=can_restart, internal_tasks_left=internal_tasks_left, guided_step=guided_step,
                scope_recovery=recover_scope or bool(
                    test_first and attempt_num > 1 and attempts and attempts[-1].permission_denials
                ),
                implementation_repair=bool(preserved_implementation),
            )
            try:
                prompt = None
                if recovered:
                    historical_feedback = self.verifier.sanitize_output("\n".join((feedback, recovered)))
                    try:
                        prompt = self.context_builder.build(
                            task, self.config, previous_error=historical_feedback, **prompt_options,
                        )
                    except ContextBudgetExceeded:
                        self._report(tr("O diagnóstico da rodada anterior excede o orçamento de contexto.", "Previous run diagnostics exceed the context budget."))
                    else:
                        self._report(tr("Diagnóstico da rodada anterior incluído no contexto.", "Previous run diagnostics added to the context."))
                    recovered = ""
                if prompt is None:
                    prompt = self.context_builder.build(task, self.config, previous_error=feedback, **prompt_options)
            except ContextBudgetExceeded as error:
                if diagnostic:
                    attempts.append(AttemptRecord(
                        attempt=len(attempts) + 1, passed=False, stage_failed="context_limit",
                        error_output=str(error), duration_sec=0, phase=phase, agent_called=False,
                    ))
                    return False
                return self._subdivide(task, attempts, restart, depth, "context_limit", str(error), test_first)
            included_excerpts = None
            if acceptance_excerpts is not None and not prompt_options["scope_recovery"]:
                excerpts = acceptance_excerpts
                if attempt_num == 1 and guided_step and test_first and prefers_reference(self.repo_path):
                    excerpts = self.context_builder.investigation_excerpts(
                        task, self._acceptance_paths(task, protected_tests or set()), prefer_reference=True,
                    )
                prompt, included_excerpts = self.context_builder.add_repository_excerpts(
                    prompt, self.config.max_context_chars, excerpts,
                )
            prompt = memory.prepare(prompt)
            protected_files = {Path(name): Path(name).read_bytes() for name in task.protected_files}
            before_call = self.verifier.snapshot_tree() if self.config.isolated else ""
            tree = repair_checkpoint or before_call
            if self.on_state:
                self.on_state(
                    "running_agent", phase=phase, checkpoint=tree, attempt_number=len(attempts) + 1,
                    prompt_hash=sha256(prompt.encode("utf-8")).hexdigest(), context_chars=len(prompt),
                )
            restored = []
            agent_res: AgentResult | None = None
            active_runner = self.test_runner if test_first else self.runner
            watched_runner = active_runner if tree and test_first and isinstance(active_runner, AgentRunner) else None
            try:
                if watched_runner is not None:
                    watched_runner.check_scope = outside_tests
                agent_stage_message = self._activity(task.id, tr(
                    f"{activity_label} | Executando agente (limite: {self._phase_timeout(phase)}s)",
                    f"{activity_label} | Running agent (limit: {self._phase_timeout(phase)}s)",
                ))
                channel = current_questions.get() if phase == "implementation" and before_call else None
                decisions = []
                number = len(attempts) + 1
                pending = channel.events(task.id, phase, number, task.objective) if channel else []
                while True:
                    if pending:
                        event = pending.pop(0)
                        waiting = time.perf_counter()
                        if self.on_state:
                            self.on_state("waiting_for_answer", question_id=event["id"])
                        self._report(self._activity(task.id, tr(
                            f"Aguardando decisão · {event['id']}", f"Waiting for a decision · {event['id']}",
                        )))
                        answer = channel.wait(event["id"])
                        attempt_start += time.perf_counter() - waiting
                        if self.verifier.snapshot_tree() != before_call:
                            raise ValueError("A cópia da tarefa mudou enquanto aguardava a resposta.")
                        decisions.append({"question": event["question"], "answer": answer})
                        guidance = ("\nUser decisions for this task only. Keep scope and acceptance unchanged.\n"
                                    + json.dumps(decisions, ensure_ascii=False) + "\n")
                        budget = self.config.max_context_chars - len(guidance)
                        if budget <= 0:
                            raise ContextBudgetExceeded("A resposta excede max_context_chars.")
                        prompt = self.context_builder.build(
                            task, replace(self.config, max_context_chars=budget),
                            previous_error=feedback, **prompt_options,
                        ) + guidance
                        if self.on_state:
                            self.on_state("running_agent", prompt_hash=sha256(prompt.encode("utf-8")).hexdigest(),
                                          context_chars=len(prompt), question_id=None)
                        if pending:
                            continue
                    with self.command_guard(), self._report_stage(agent_stage_message):
                        agent_res = self._call_agent(active_runner, prompt, attempts, phase, task.objective)
                    if channel is None or not agent_res.success:
                        break
                    declaration = extract_envelope(agent_res.output) or {}
                    if declaration.get("status_proposto") != "informacao_insuficiente":
                        break
                    status, question = _agent_envelope(
                        agent_res.output, set(), max_text_chars=self.config.max_envelope_text_chars,
                    )
                    if (status != "agent_blocked" or not (declaration.get("hipotese_ou_duvida") or "").strip()
                            or self.verifier.snapshot_tree() != before_call
                            or any(not p.is_file() or p.read_bytes() != data for p, data in protected_files.items())
                            or any(item["question"] == question for item in decisions)):
                        break
                    waiting = time.perf_counter()
                    event = channel.publish(
                        task.id, phase, number, question,
                        redact(declaration.get("resumo_alteracao", ""))[:self.config.max_envelope_text_chars],
                        task.objective,
                        decision={"objective": redact(task.objective)[:self.config.max_envelope_text_chars]},
                    )
                    attempt_start += time.perf_counter() - waiting
                    pending.append(event)
            except OriginalCheckoutChanged as error:
                if agent_res is not None:
                    attempt = AttemptRecord(
                        attempt=len(attempts) + 1, task_id=task.id, passed=False, phase=phase,
                        stage_failed=ORIGINAL_CHECKOUT_CHANGED,
                        error_output=redact("\n".join([str(error), *error.changes])),
                        duration_sec=round(time.perf_counter() - attempt_start, 3),
                        agent_exit_code=agent_res.exit_code, agent_duration_sec=agent_res.duration_sec,
                        **invocation_metadata(active_runner, agent_res.output, getattr(agent_res, "session_id", "")), reported_model=agent_res.reported_model, restart=restart,
                        timestamp_utc=datetime.now(timezone.utc).isoformat(),
                    )
                    attempts.append(attempt)
                    command_log.decision(attempt)
                    if self.on_state:
                        self.on_state("recording_evidence", attempt=attempt)
                raise
            finally:
                if watched_runner is not None:
                    watched_runner.check_scope = None
                for path, original in protected_files.items():
                    if not path.is_file() or path.read_bytes() != original:
                        path.write_bytes(original)
                        restored.append(path.name)
            if agent_res.reported_model:
                self._report(tr(f"Modelo reportado pelo agente: {agent_res.reported_model}", f"Model reported by the agent: {agent_res.reported_model}"))
            details = invocation_metadata(active_runner, agent_res.output, getattr(agent_res, "session_id", ""))
            denials = sum(event["action"] == "edit" for event in details["permission_events"]) if test_first else 0
            for event in details["permission_events"]:
                rule = event["rule"]
                summary = f"{rule['action']} {rule['resource']} → {rule['effect']}" if rule else "?"
                self._report(self._activity(task.id, f"{event['profile'] or phase} | {event['action']} "
                                            f"{event['path'] or '?'} | {summary} | {event['guidance']}"))
            if denials:
                self._report(self._activity(task.id, tr(
                    f"O agente informou {denials} recusa(s) de edição. Nesta etapa, escreva somente em tests/.",
                    f"Agent reported {denials} edit denial(s). Only tests/ is writable during this phase.",
                )))
            diff_snapshot = self.verifier.get_diff()

            timed_out = not agent_res.success and agent_res.exit_code == 124
            criteria_results = self._unevaluated(task)
            scope_errors = []
            artifacts = []
            agent_stage = agent_error = ""
            candidate = ""
            candidate_paths = None
            has_test_assertion = True
            acceptance_repair = ""
            red_check_outcome = None
            diff_limit = None
            shadows = []
            diagnosis_conclusive = False
            proposal = None
            missing_test_envelope = False
            missing_implementation_envelope = False
            child = None
            metadata = None
            scope_paths: tuple[str, ...] = ()
            if agent_res.success:
                try:
                    proposal = parse_proposal(agent_res.output, isolated=bool(tree))
                except ValueError as error:
                    agent_stage, agent_error = "agent_format", str(error)
                if (guided_step or diagnostic) and proposal is not None:
                    proposal = None
                    agent_stage, agent_error = "agent_format", "Conclua o critério atual antes de propor outra atividade."
            if tree:
                candidate = self.verifier.snapshot_tree()
                changed = self.verifier.changed_paths(tree, candidate)
                candidate_paths = changed
                artifacts = unexpected_artifacts(task, self.verifier, tree, changed)
                if artifacts:
                    scope_errors.append("Arquivos temporários não solicitados: " + ", ".join(artifacts))
                if review_paths and (self.verifier.changed_paths(before_call, candidate) != review_paths or not review_paths <= changed):
                    scope_errors.append("Revise somente o arquivo de aceite indicado.")
                if protected_tests and changed & protected_tests:
                    scope_errors.append("Preserve os arquivos de aceite dos critérios anteriores.")
                if guided_step and test_first:
                    sibling_tests = sibling_acceptance_paths(task.id, changed)
                    if sibling_tests:
                        scope_errors.append(tr(
                            "Edite apenas o aceite do critério atual. Arquivos de outros critérios: ",
                            "Edit only the current criterion's acceptance. Files for other criteria: ",
                        ) + ", ".join(sibling_tests))
                if proposal is None and not agent_stage and not timed_out:
                    response = agent_res.output
                    if test_first and agent_res.success and changed:
                        envelope = extract_envelope(response) or {}
                        if (envelope.get("status_proposto") == "alteracao_aplicada"
                                and "hipotese_ou_duvida" not in envelope
                                and all(path.startswith("tests/") for path in changed)
                                and not changed.intersection(self.verifier.git_output(
                                    "ls-tree", "-r", "--name-only", "-z", tree, "--", "tests/",
                                ).split("\0"))):
                            response = json.dumps(dict(envelope, hipotese_ou_duvida=None))
                    declared = extract_envelope(response) or {}
                    unchanged_block = (
                        before_call == candidate and repair_checkpoint
                        and declared.get("status_proposto") in ("bloqueio_encontrado", "informacao_insuficiente")
                        and declared.get("arquivos_alterados") == []
                    )
                    agent_stage, agent_error = _agent_envelope(
                        response, set() if unchanged_block else changed, can_restart=can_restart and agent_res.success,
                        max_text_chars=self.config.max_envelope_text_chars,
                        report_summary=lambda summary: self._report(
                            tr(f"Resumo do agente: {redact(summary)}", f"Agent summary: {redact(summary)}")
                        ),
                    )
                    if agent_res.success and changed and agent_stage == "agent_format":
                        envelope = extract_envelope(agent_res.output) or {}
                        if ENVELOPE_FIELDS.isdisjoint(envelope):
                            missing_test_envelope = test_first
                            missing_implementation_envelope = phase == "implementation" and any(
                                item.required and not item.human_review and item.acceptance_cmd.strip()
                                for item in task.acceptance_criteria()
                            )
                if proposal is not None and changed:
                    scope_errors.append("Proponha a atividade interna antes de alterar arquivos.")
                check_repair_scope = timed_out or agent_stage == "agent_format" or repair_checkpoint
                outside = sorted(
                    path for path in changed
                    if not any(fnmatchcase(path, pattern) for pattern in task.allowed_paths)
                ) if task.allowed_paths else []
                reserved = any(
                    any(part.casefold() in (*PROTECTED_DIRECTORIES, ".harness") for part in Path(path).parts)
                    for path in changed
                )
                if check_repair_scope and outside:
                    scope_errors.append("Arquivos fora do escopo autorizado: " + ", ".join(outside))
                if check_repair_scope and reserved:
                    scope_errors.append("O diff altera documentos ou estado reservado.")
                try:
                    max_files = self.config.max_changed_files
                    max_lines = self.config.max_changed_lines
                    lines = self.verifier.changed_lines(tree, candidate)
                    if len(changed) > max_files or lines > max_lines:
                        diff_limit = dict(files=len(changed), max_files=max_files, lines=lines, max_lines=max_lines)
                        message = tr(
                            f"Limite excedido em {phase}. Arquivos {len(changed)}/{max_files}, "
                            f"linhas adicionadas e removidas {lines}/{max_lines}. Reduza o escopo da alteração.",
                            f"Limit exceeded in {phase}. Files {len(changed)}/{max_files}, "
                            f"lines added and removed {lines}/{max_lines}. Reduce the scope of the change.",
                        )
                        scope_errors.append(message)
                        self._report(self._activity(task.id, message))
                except ValueError as error:
                    scope_errors.append(str(error))
                if phase == "implementation" and guided_step and any(path.startswith("tests/") for path in changed):
                    scope_errors.append(tr(
                        "A implementação do critério alterou arquivos em tests/.",
                        "Criterion implementation changed files in tests/.",
                    ))
                elif phase == "implementation" and any(path.startswith("tests/") for path in changed):
                    existing_tests = set(self.verifier.git_output(
                        "ls-tree", "-r", "--name-only", "-z", tree, "--", "tests/",
                    ).split("\0"))
                    if changed & existing_tests:
                        scope_errors.append("A implementação alterou testes de regressão existentes.")
                if test_first:
                    shadows = sorted(path for path in changed if path.startswith("tests/")
                                     and Path(path).name.casefold() in product_names)
                    if shadows:
                        scope_errors.append(tr(
                            "Possível cópia do produto em tests/. Use o alvo real do projeto.",
                            "Possible product copy under tests/. Exercise the real project target.",
                        ) + " " + ", ".join(shadows))
                if (test_first and proposal is None and agent_stage != "agent_restart"
                        and not new_test_has_assertion(self.repo_path, changed, task.id)):
                    has_test_assertion = False
                    if timed_out:
                        agent_stage = "agent_timeout"
                        agent_error = (
                            f"O agente atingiu o timeout de {self.config.timeout_sec}s na criação do aceite "
                            "sem entregar um teste com asserção reconhecida. "
                            "Priorize um cenário mínimo que execute e falhe numa asserção do requisito."
                        )
                    elif agent_res.success and not changed and agent_stage != "agent_blocked":
                        agent_stage = "acceptance_not_delivered"
                        agent_error = tr(
                            "O agente encerrou a chamada sem entregar um teste de aceite.",
                            "The agent finished the call without delivering an acceptance test.",
                        )
            elif (
                can_restart and agent_res.success
                and agent_res.output.strip().split("\n")[-1].strip() == "EVOHARNESS_RESTART_TASK"
            ):
                agent_stage, agent_error = "agent_restart", "Reinício solicitado pelo agente."
            if restored:
                scope_errors.append(
                    "O agente alterou arquivo reservado ao EvoHarness. A alteração foi desfeita: "
                    + ", ".join(restored)
                )
            if acceptance_only:
                scope_paths = tuple(sorted(set(outside_tests()) | set(agent_res.scope_paths)))
                if scope_paths:
                    paths = "\n".join(f"- {path}" for path in scope_paths[:20])
                    scope_errors.append(tr(
                        f"A etapa de aceite alterou arquivos fora de tests/:\n{paths}",
                        f"The acceptance phase changed paths outside tests/:\n{paths}",
                    ))
                    if agent_res.scope_paths:
                        scope_errors.append(tr(
                            "Execução interrompida ao detectar a alteração de escopo.",
                            "Agent stopped when the scope change was detected.",
                        ))
            repeated_scope = bool(tree and test_first and scope_paths and scope_paths == previous_scope_paths)
            recover_scope = bool(tree and test_first and (scope_paths or diff_limit or shadows or artifacts))
            reconciled = []
            if (tree and phase == "implementation" and agent_stage == "agent_scope"
                    and agent_res.success and not scope_errors and not reserved and not outside):
                authorized = set(changed) if task.allowed_paths else set()
                if preserved_implementation and before_call == preserved_implementation:
                    authorized.update(changed - self.verifier.changed_paths(before_call, candidate))
                reconciled = _omitted_product_paths(self.repo_path, declared, changed, authorized)
                if reconciled:
                    agent_stage, agent_error = "", ""
                    self._report(tr("Git confirmou arquivos omitidos da declaração: ",
                                    "Git confirmed omitted files: ") + ", ".join(reconciled))
            if scope_errors:
                failed_stage = "repeated_acceptance_scope" if repeated_scope else "agent_scope"
                if shadows and not diff_limit and not scope_paths:
                    failed_stage = "acceptance_product_copy"
                passed, error_out, durations = False, "\n".join(scope_errors), {}
            elif proposal is not None:
                criteria_results = prior_criteria or criteria_results
                try:
                    child, metadata = self._prepare_internal_task(task, proposal, used_internal_tasks)
                except _InternalTaskBlocked as error:
                    passed, failed_stage, error_out, durations = False, "internal_task_blocked", str(error), {}
                else:
                    passed, failed_stage, error_out, durations = False, "internal_task_requested", proposal.reason, {}
            elif agent_stage and not (missing_test_envelope or missing_implementation_envelope):
                passed, failed_stage, error_out, durations = False, agent_stage, agent_error, {}
                if agent_stage == "agent_timeout":
                    self._report(tr(f"Tentativa {attempt_num}/{max_attempts}: {agent_error}", f"Attempt {attempt_num}/{max_attempts}: {agent_error}"))
            elif test_first and (agent_res.success or timed_out):
                paths = candidate_paths if task.source_format == "speckit" else None
                task.acceptance_cmd = self._discover_acceptance(task.id, paths=paths, trace_assertions=bool(tree))
                if missing_test_envelope and not task.acceptance_cmd:
                    passed, failed_stage, error_out, durations = False, agent_stage, agent_error, {}
                else:
                    if missing_test_envelope:
                        self._report(tr(
                            "Resposta sem envelope. Conferindo o teste descoberto pelo runner.",
                            "Response had no envelope. Checking the discovered test with the runner.",
                        ))
                    passed, error_out, durations, acceptance_repair, red_check_outcome = self._confirm_red(
                        task, has_test_assertion=has_test_assertion, changed_paths=candidate_paths,
                        candidate_tree=candidate,
                        deliveries=next((a.decomposition.get("deliveries") for a in reversed(attempts)
                                         if a.task_id == task.id and a.passed and a.decomposition), None),
                    )
                    if review_paths and passed and (
                        task.acceptance_cmd != original_command or acceptance_repair == "existing_behavior"
                        or disconnected_test(self.repo_path, review_paths)
                    ):
                        passed = False
                        error_out = "Review the preserved acceptance using the real project API and the same command. It must fail on the baseline."
                    failed_stage = "" if passed else "acceptance"
                    if not passed:
                        task.acceptance_cmd = ""
            elif diagnostic:
                validation = self._run_validation_stages(task, preflight=True, internal=internal)
                passed, failed_stage, error_out, durations = (
                    validation.passed, validation.failed_stage, validation.error, validation.durations,
                )
                criteria_results = validation.criteria
                diagnosis_conclusive = not validation.inconclusive
            elif timed_out and (task.criteria or task.acceptance_cmd.strip()):
                self._report(tr("O agente atingiu o timeout. Verificando o trabalho produzido.", "The agent timed out. Checking the work it produced."))
                validation = self._run_validation_stages(
                    validation_task, preflight=not self.config.isolated, step_only=depth > 0 and not guided_step, internal=internal,
                )
                passed, failed_stage, error_out, durations = (
                    validation.passed, validation.failed_stage, validation.error, validation.durations,
                )
                criteria_results = validation.criteria
                if validation.timed_out and (not tree or candidate != tree):
                    failed_stage = "validation_timeout"

            elif not agent_res.success:
                reason = agent_res.output.partition("\n")[0] if agent_res.exit_code == 124 else f"código {agent_res.exit_code}"
                self._report(tr(f"Tentativa {attempt_num}/{max_attempts} falhou no agente ({reason}).", f"Attempt {attempt_num}/{max_attempts}: agent failed ({reason})."))
                passed, failed_stage, error_out, durations = (
                    False, "agent", self.verifier.sanitize_output(agent_res.output), {},
                )
            else:
                if missing_implementation_envelope:
                    self._report(tr(
                        "Implementação sem envelope JSON. Validando o diff do Git com os aceites conhecidos.",
                        "Implementation without a JSON envelope. Validating the Git diff against known checks.",
                    ))
                validation = self._run_validation_stages(
                    validation_task, step_only=depth > 0 and not guided_step, internal=internal,
                )
                passed, failed_stage, error_out, durations = (
                    validation.passed, validation.failed_stage, validation.error, validation.durations,
                )
                criteria_results = validation.criteria
                if validation.timed_out and (not tree or candidate != tree):
                    failed_stage = "validation_timeout"

            should_check_tree = (
                passed or ((diagnostic or test_first or failed_stage == "acceptance") and durations)
                or failed_stage in {"verify_suite", "validation_timeout"}
            )
            if tree and should_check_tree and self.verifier.snapshot_tree() != candidate:
                passed, failed_stage, error_out = False, "agent_scope", "A verificação alterou a árvore candidata."
                diagnosis_conclusive = False
                if diagnostic:
                    criteria_results = self._unevaluated(task)
                if test_first:
                    task.acceptance_cmd = ""

            suite_origin = ""
            if (tree and self.config.isolated and phase == "implementation" and failed_stage == "verify_suite"
                    and required_ids and required_ids <= {c.criterion_id for c in criteria_results if c.status == "PASSED"}
                    and validation.suite_check is not None):
                suite_origin = self._suite_origin(validation.suite_check, task.id)
            ending_pair = None
            if tree and passed and phase == "implementation" and self.config.isolated:
                if generated_base:
                    ending_pair = check_line_endings(self.verifier, self.command_guard, validation_task,
                                                     candidate, candidate_paths, validation)
                check_sensitivity(self.repo_path, self.verifier, self.command_guard,
                                  validation_task, candidate, candidate_paths, validation, report=self._report, generated=bool(generated_base))
                passed, failed_stage, error_out = validation.passed, validation.failed_stage, validation.error
            signature = (failed_stage, candidate, re.sub(r"\s+", " ", error_out).strip())
            test_error = None
            if tree and test_first and failed_stage == "acceptance" and acceptance_repair == "execution_error":
                test_error = (phase, task.id, execution_failure_key(error_out))
                signature = test_error
                if test_error != last_test_error:
                    failures.pop(signature, None)
            last_test_error = test_error
            if phase == "implementation" and failed_stage == "verify_suite":
                identity = runner_diagnostics(error_out)
                if identity or error_out.strip():
                    signature = (failed_stage, self.config.verify_suite, identity or " ".join(error_out.split()))
            if phase == "implementation" and failed_stage == "acceptance":
                failed_cases = _failed_cases(criteria_results, known_sites)
                if failed_cases:
                    signature = (failed_stage, failed_cases)
            if suite_origin and suite_origin not in EXTERNAL_FAILURES:
                key = (candidate, signature)
                unchanged_count = unchanged_count + 1 if key == stalled_suite else 1
                stalled_suite = key
                if unchanged_count >= 3:
                    suite_origin = "SUITE_NO_PROGRESS"
            else:
                stalled_suite = None
            failures[signature] = failures.get(signature, 0) + 1
            attempts.append(
                AttemptRecord(
                    phase_attempt=attempt_num, phase_limit=max_attempts, reconciled_paths=reconciled,
                    suite_origin=suite_origin,
                    weak_controls=validation.weak_controls if failed_stage == "weak_acceptance" else [],
                    failure_occurrence=0 if passed else failures[signature], acceptance_review=bool(review_paths),
                    attempt=len(attempts) + 1,
                    restart=restart,
                    passed=passed,
                    stage_failed=failed_stage,
                    error_output=error_out,
                    duration_sec=round(time.perf_counter() - attempt_start, 3),
                    diff=diff_snapshot, diff_limit=diff_limit,
                    **details, reported_model=agent_res.reported_model,
                    context_chars=len(prompt), context_mode="sliced" if self.config.slice_context else "standard",
                    agent_duration_sec=agent_res.duration_sec,
                    validation_durations_sec=durations, red_check_outcome=red_check_outcome,
                    agent_exit_code=agent_res.exit_code,
                    phase=phase,
                    criteria_results=criteria_results,
                    applied_rules=list(learned_rules),
                    learning_signals=detect_signals(f"{agent_res.output}\n{error_out}", phase),
                    timestamp_utc=datetime.now(timezone.utc).isoformat(),
                    tree=candidate,
                    task_id=task.id,
                    internal_task=metadata,
                    acceptance_context=included_excerpts,
                    validated_without_envelope=missing_implementation_envelope and not scope_errors,
                    existing_behavior=passed and acceptance_repair == "existing_behavior",
                )
            )
            current = attempts[-1]
            if (best and tree and phase == "implementation" and failed_stage == "acceptance"
                    and _lost_progress(best, current, required_ids)):
                current.restored_tree = best.tree
            if failed_stage == "acceptance" and tree:
                from core.recovery_policy import live_reason
                current.recovery_reason = live_reason(attempts)
            command_log.decision(current, candidate_paths)
            memory.record(current, agent_res.output, candidate_paths)
            if self.on_state:
                self.on_state("recording_evidence", attempt=attempts[-1])
            if suite_origin == "SUITE_NO_PROGRESS":
                self._report(tr("Mesma árvore e falha da suíte em três tentativas. Revise a candidata preservada.",
                                "Same tree and suite failure in three attempts. Review the preserved candidate."))
                return False
            if suite_origin in EXTERNAL_FAILURES:
                if self._retry_suite_validation(validation_task, attempts, candidate, candidate_paths, bool(generated_base)):
                    return True
                self._report(tr(
                    f"Revalidação pendente em {attempts[-1].stage_failed}. Confira a candidata preservada.",
                    f"Revalidation pending at {attempts[-1].stage_failed}. Check the preserved candidate.",
                ))
                return False
            if current.recovery_reason == "inconclusive_repeated" and not current.restored_tree:
                self._report(tr("Mesmo erro em três aceites inconclusivos. Verificando a origem.",
                                "Same error in three inconclusive checks. Checking the cause."))
                from core.recovery_policy import attempt_data, inconclusive_identity
                diagnostic_key = inconclusive_identity(attempt_data(current))
                if diagnostic_key in investigated_diagnostics:
                    return False
                investigated_diagnostics.add(diagnostic_key)
                if self._review_regression(
                    task, validation_task, attempts, restart, generated_base, reused_test or tree,
                    candidate, best or current, candidate_paths, internal,
                ):
                    return True
                last = attempts[-1]
                if (not best and last.phase == "acceptance_investigation" and last.passed
                        and last.investigation.get("origin") == "product" and attempt_num < max_attempts):
                    repair_checkpoint, preserved_implementation = tree, candidate
                    previous_error = current.error_output
                    next_hint = json.dumps(last.investigation, ensure_ascii=False)
                    continue
                last.recovery_reason = current.recovery_reason
                return False
            if current.restored_tree:
                if self.on_state:
                    self.on_state("restoring_step", checkpoint=best.tree)
                self.verifier.restore_tree(best.tree)
                if self.verifier.snapshot_tree() != best.tree:
                    raise ValueError("A restauração divergiu da candidata registrada.")
                self._report(tr(
                    f"Perda de aceite. Restaurei a candidata da tentativa {best.attempt}.",
                    f"Acceptance regressed. Restored candidate from attempt {best.attempt}.",
                ))
                previous_error = (
                    "Continue from the preserved implementation. The last edit regressed acceptance "
                    "and was reverted. Keep tests unchanged. Declare all paths in the existing diff. "
                    f"Repair {best.stage_failed} from attempt {best.attempt}.\n" + best.error_output
                )
                if current.recovery_reason:
                    self._report(tr("Mesma regressão de aceite três vezes. Candidata anterior preservada para diagnóstico.",
                                    "Same acceptance regression three times. Previous candidate kept for diagnosis."))
                    if self._review_regression(
                        task, validation_task, attempts, restart, generated_base, reused_test or tree,
                        candidate, best, candidate_paths, internal,
                    ):
                        return True
                    last = attempts[-1]
                    last.recovery_reason = current.recovery_reason
                    if (channel and attempt_num < max_attempts and signature not in investigated_products
                            and last.stage_failed not in {"investigation_scope", "agent_scope", "validation_timeout"}):
                        investigated_products.add(signature)
                        detail = review_decision(task, current.criteria_results, last.investigation,
                                                 self.config.max_envelope_text_chars, before=best.criteria_results)
                        channel.publish(
                            task.id, phase, len(attempts)+1,
                            tr("A correção da suíte voltou a falhar no aceite. Qual comportamento deve ser preservado?",
                               "The suite fix repeatedly failed acceptance. Which behavior must be preserved?"),
                            redact(best.error_output[:750] + "\n" + current.error_output[:750]),
                            task.objective, decision=detail,
                        )
                        previous_error = current.error_output
                        continue
                    return False
                if signature in investigated_products:
                    return False
                continue
            if failed_stage == "agent_restart":
                raise _RestartRequested
            if failed_stage == "internal_task_blocked":
                raise _InternalTaskBlocked(error_out)
            if child is not None:
                self._run_internal_task(child, metadata, attempts)
                raise _InternalTaskFinished
            if passed or diagnosis_conclusive:
                return True
            if failed_stage in {"validation_timeout", "control_error"} or (failed_stage == "line_endings" and not ending_pair):
                return False
            if artifacts and failures[signature] > 1:
                self.verifier.restore_tree(before_call)
                return False
            if attempt_num < max_attempts and (failures[signature] > 1 or failed_stage == "agent_blocked") and not recover_scope and not diff_limit:
                next_hint = (
                    f"Attempt {attempt_num + 1}/{max_attempts}. Issue {failed_stage} seen {failures[signature]} time(s). "
                    "Try a different approach within the same scope. Check the actual files and use an "
                    "editing tool before claiming changes. Do not bypass validation or invent requirements."
                )
                self._report(self._activity(task.id, tr(
                    f"Erro registrado ({failed_stage}). Restam {max_attempts-attempt_num} tentativa(s) nesta etapa.",
                    f"Recorded failure ({failed_stage}). Remaining attempts in this phase: {max_attempts-attempt_num}.",
                )))
            if failed_stage == "verify_suite" and failures[signature] >= 3:
                self._report(tr("Falha recorrente na suíte de regressão.", "Recurring regression suite failure."))
                next_hint += " Repeated suite failure. Isolate the cause before changing the implementation again."
            if tree and failed_stage == "agent_blocked" and candidate == before_call:
                previous_error = self.verifier.sanitize_output(
                    f"Agent reported: {error_out}\n" + previous_error[:1200]
                )
                continue
            if (tree and test_first and agent_stage == "agent_scope" and not scope_errors
                    and candidate != tree and not outside and not reserved
                    and (extract_envelope(agent_res.output) or {}).get("status_proposto") == "alteracao_aplicada"):
                repair_checkpoint = tree
                previous_error = (
                    "The declared files differ from Git. The test was preserved. "
                    "Declare every changed path exactly as listed: " + json.dumps(sorted(changed)) +
                    ". If the test needs repair, edit only tests/ and declare the resulting diff.\n" + previous_error[:1000]
                )
                self._report(tr("Declaração divergente. Teste preservado para correção.",
                                "File declaration mismatch. Test preserved for repair."))
                continue
            if tree and not diagnostic and failed_stage == "agent_format" and candidate != tree:
                repair_checkpoint = tree
                self._report(tr(
                    f"Tentativa {attempt_num}/{max_attempts}: {error_out} Alterações preservadas.",
                    f"Attempt {attempt_num}/{max_attempts}: {error_out} Changes preserved.",
                ))
                previous_error = (
                    f"{error_out}\nThe diff was preserved. Review it and fix only the JSON envelope. "
                    "Declare all paths in the existing diff."
                )
                continue
            if tree and test_first and failed_stage == "acceptance" and candidate != tree:
                repair_checkpoint = tree
                self._report(tr(f"Tentativa {attempt_num}/{max_attempts}: aceite inconclusivo. Teste preservado para correção.", f"Attempt {attempt_num}/{max_attempts}: acceptance inconclusive. Test preserved for repair."))
                paths = ", ".join(sorted(candidate_paths or ()))
                if acceptance_repair == "source_only":
                    previous_error = (
                        f"{error_out}\nRepair only the preserved test in {paths}. "
                        "Replace source matching with a real call through the public boundary. "
                        "Keep explicit structural requirements as separate checks. Leave production unchanged."
                    )
                elif acceptance_repair == "weak_control":
                    previous_error = (
                        f"{error_out}\nRepair only the preserved test in {paths}. Assert each required entry "
                        "independently using native assertions. Do not change the artifact or force a failure."
                    )
                elif acceptance_repair == "already_passed" and entry_controls(self.repo_path, task.objective or task.title):
                    previous_error = (
                        f"The test in {paths} passed but lacks a recognized native assertion. "
                        "Use native assertions for each required entry. Do not force a failure or edit production files."
                    )
                elif acceptance_repair == "already_passed":
                    previous_error = (
                        f"The preserved test passed before implementation. Edit the existing test in "
                        f"these preserved paths: {paths}. Remove direct assignments to the expected result "
                        "and replace any simulated implementation with a call to the actual project entry point. "
                        "Set only the initial state, then assert an effect produced by that call. "
                        "Keep the requirement and production files intact. The test must run and fail "
                        "on a native assertion of the missing behavior. Declare all paths in the existing diff."
                    )
                elif acceptance_repair == "terminal_failure":
                    previous_error = (
                        "Remove the unconditional failure listed below from the preserved test. Use the real public API in exception checks, never an empty callback. "
                        "Keep the scenario and assert the actual effect of the real operation. "
                        "The test must fail when that effect is absent and be able to pass when it occurs. "
                        "Leave production files intact. Declare all paths in the existing diff.\n" + error_out
                    )
                elif acceptance_repair == "execution_error" and failures[signature] >= 2:
                    count = failures[signature]
                    self._report(tr(
                        f"Erro de execução repetido {count} vezes. Alterando a estratégia de correção do teste.",
                        f"Test execution failed {count} times. Changing repair strategy.",
                    ))
                    lines = failing_test_lines(self.repo_path, candidate_paths, error_out)
                    strategy = (
                        "Trace the failing call and its arguments. Check the input passed to each helper. "
                        "A test title is not the content under test. Run assertions inside registered cases."
                        if count == 2 else
                        "Rebuild the failing setup using a minimal native test case and real project input. "
                        "Replace the broken helper rather than repeating cosmetic edits. "
                        "Register the case before reading the product or evaluating assertions."
                    )
                    if count >= 4:
                        references = [
                            name for name in self._acceptance_paths(task, candidate_paths)
                            if name.startswith("tests/")
                        ]
                        acceptance_excerpts = self.context_builder.investigation_excerpts(
                            task, references, prefer_reference=True,
                        )
                        strategy += (
                            " Compare registration and fixture loading against a working project test "
                            "when available. Adapt its runner conventions without copying its assertions."
                        )
                    next_hint = (
                        f"Same runner error {count} times. {strategy} Edit only {paths}. "
                        "Preserve every scenario, name, assertion and criterion. Do not edit production files. "
                        "The runner must reach the assertion and fail on the missing behavior. "
                        "Declare every changed path.\n" + lines
                    )
                    previous_error = error_out
                elif acceptance_repair == "execution_error":
                    previous_error = (
                        f"Fix the error below in the preserved test. EvoHarness will rerun it. Edit only these preserved "
                        f"test paths: {paths}. If an operation or symbol is missing, inspect the current "
                        "project source. Use an existing project entry point to trigger the behavior and "
                        "assert its observable result. Do not require a newly invented API, accept the "
                        "exception or absence as success, or edit production files. If no existing "
                        "entry point can exercise the criterion without a product decision, return "
                        '"informacao_insuficiente" and state the specific missing decision in '
                        "hipotese_ou_duvida. Declare all paths in the existing diff.\n" + error_out
                    )
                else:
                    previous_error = (
                        "Fix the error below in the preserved test. EvoHarness will rerun it. Preserve the requirement and "
                        "leave the implementation intact. Declare all paths in the existing diff.\n" + error_out
                    )
                continue
            if (
                tree and phase == "implementation"
                and (ending_pair or failed_stage in {"acceptance", "weak_acceptance"}
                     or (required_ids and failed_stage == "verify_suite"))
                and candidate != tree and not outside and not reserved
            ):
                weak = failed_stage in {"weak_acceptance", "line_endings"}
                required = self._required_automated_criteria(validation_task)
                first_failure = next(
                    (item for item in criteria_results if item.criterion_id in required and item.status == ("INCONCLUSIVE" if weak else "FAILED")),
                    None,
                )
                if weak or failed_stage == "verify_suite" or (
                    first_failure and not self._missing_evidence(validation_task, criteria_results)
                ):
                    repair_checkpoint = tree
                    preserved_implementation = candidate
                    best = current if not weak else None
                    if signature in investigated_products:
                        self._report(tr("A mesma falha persistiu após a investigação. Candidata preservada.",
                                        "The same failure persisted after investigation. Candidate preserved."))
                        return False
                    cycling = (len(recent_failures) == 2 and recent_failures[0] == signature
                               and recent_failures[1] != signature and failures[signature] == 2)
                    recent_failures = [*recent_failures[-1:], signature]
                    if (generated_base and first_failure and (weak or cycling or failures[signature] == 3)
                            and self.config.isolated
                            and first_failure.criterion_id in self._required_automated_criteria(task)
                            and sum(a.phase == "test_first" and a.task_id == task.id for a in attempts) < max_attempts):
                        test_tree = reused_test or tree
                        paths_to_review = self.verifier.changed_paths(generated_base, test_tree)
                        generated_paths = paths_to_review
                        if len(generated_paths) > 1:
                            paths_to_review = {
                                path for path in generated_paths
                                if select_acceptance(self.repo_path, task.id, paths={path},
                                                     trace_assertions=True).command == task.acceptance_cmd
                            }
                        if (generated_paths.isdisjoint(candidate_paths)
                                and all(path.startswith("tests/") for path in generated_paths)
                                and len(paths_to_review) == 1
                                and not self.verifier.git_output("--literal-pathspecs", "ls-tree", "-r", "--name-only",
                                                                 generated_base, "--", *paths_to_review)):
                            feedback = error_out if weak else "\n".join([*first_failure.failed_cases, first_failure.output])
                            finding = None
                            needs_review = weak or disconnected_test(self.repo_path, paths_to_review)
                            if not needs_review and self.config.planning_agent_cmd:
                                finding = self._investigate_recurring_failure(
                                    task, attempts, restart, generated_base, test_tree, candidate, feedback,
                                )
                                if not finding:
                                    return False
                                needs_review = finding["origin"] == "test"
                                feedback = json.dumps(finding, ensure_ascii=False) + "\n" + feedback
                                if not needs_review:
                                    investigated_products.add(signature)
                                    next_hint = feedback
                        else:
                            needs_review = False
                        if needs_review:
                            strategies = (
                                "Check the required behavior or declaration directly. Text appearing elsewhere is not proof.",
                                "Change the assertion strategy. Inspect the exact owner and observable contract. "
                                "Do not count comments, unrelated declarations or incidental text as evidence.",
                                "Use an independent contract check. Isolate each remaining obligation in a separate "
                                "assertion. Accept equivalent representations and detect each missing requirement.",
                            )
                            original_controls = current.weak_controls
                            product_finding = None
                            for review_number, strategy in enumerate(strategies, 1):
                                if weak and failed_stage == "weak_acceptance":
                                    controls = attempts[-1].weak_controls
                                    fixed = [c["target"] for c in original_controls if c not in controls]
                                    feedback = (strategy + "\nPreviously covered controls to preserve: "
                                                + json.dumps(fixed, ensure_ascii=False) + "\n" + feedback)
                                reviewed = self._review_generated_test(
                                    task, attempts, restart, generated_base, test_tree, candidate,
                                    paths_to_review, feedback,
                                )
                                if not reviewed:
                                    return False
                                repair_checkpoint = reviewed
                                check, evidence = self._validate_review(
                                    validation_task, attempts, restart, candidate, candidate_paths, first_failure,
                                    criteria_results, internal=internal, ending_pair=ending_pair,
                                )
                                preserved_implementation = evidence.tree
                                if check.timed_out or check.failed_stage not in {"weak_acceptance", "acceptance"}:
                                    break
                                if review_number == len(strategies):
                                    self._report(tr("Limite de revisões atingido. Candidata preservada.",
                                                    "Review limit reached. Candidate preserved."))
                                    return False
                                test_tree, candidate = reviewed, evidence.tree
                                feedback = check.error
                                if check.failed_stage == "acceptance":
                                    failed_review = next((
                                        c for c in check.criteria
                                        if c.status == "FAILED" and c.criterion_id == first_failure.criterion_id
                                    ), None)
                                    if not failed_review or self._missing_evidence(validation_task, check.criteria):
                                        return False
                                    if not self.config.planning_agent_cmd:
                                        # A stronger test may expose a new functional failure.
                                        # Otherwise require a human decision before another edit.
                                        if (weak or channel) and attempt_num < max_attempts:
                                            break
                                        self._report(tr("Sem investigador configurado para confirmar a origem. Candidata preservada.",
                                                        "No investigator configured to confirm the cause. Candidate preserved."))
                                        return False
                                    feedback = "\n".join([*failed_review.failed_cases, failed_review.output])
                                    origin = self._investigate_recurring_failure(
                                        task, attempts, restart, generated_base, reviewed, candidate, feedback,
                                    )
                                    if not origin:
                                        return False
                                    if origin["origin"] == "product":
                                        product_finding = origin
                                        break
                                    finding = origin
                                    feedback = (strategies[review_number] + "\n"
                                                + json.dumps(origin, ensure_ascii=False) + "\n" + feedback)
                                    first_failure, criteria_results = failed_review, check.criteria
                                    weak = False
                                if sum(a.phase == "test_first" and a.task_id == task.id for a in attempts) >= max_attempts:
                                    return False
                            reused_test = reviewed
                            if check.passed or check.timed_out or check.failed_stage not in {"acceptance", "verify_suite"}:
                                return check.passed
                            if channel and attempt_num < max_attempts and check.failed_stage == "acceptance":
                                failed = [c for c in check.criteria if c.status == "FAILED"]
                                context = "\n".join(
                                    f"[{c.criterion_id}] " + (", ".join(c.failed_cases) or tr(
                                        "Falhou sem identificação do caso.", "Failed without a case name."))
                                    for c in failed
                                )
                                detail = review_decision(task, check.criteria, finding,
                                                         self.config.max_envelope_text_chars,
                                                         before=criteria_results)
                                channel.publish(
                                    task.id, phase, len(attempts) + 1,
                                    tr("Após a revisão, o teste de aceite ainda falhou. Que resultado deve ser aceito nos casos abaixo?",
                                       "The acceptance test still failed after review. Which outcome should be accepted for the cases below?"),
                                    redact(context)[:self.config.max_envelope_text_chars], task.objective,
                                    decision=detail,
                                )
                            best = evidence
                            recent_failures.clear()
                            failures.clear()
                            investigated_products.clear()
                            known_sites.clear()
                            next_hint = ""
                            if product_finding:
                                next_hint = json.dumps(product_finding, ensure_ascii=False)
                            if check.failed_stage == "acceptance":
                                investigated_products.add(("acceptance", _failed_cases(check.criteria, known_sites)))
                            previous_error = ("Continue from the preserved implementation. Keep tests unchanged. "
                                              "Declare all paths in the existing diff.\n" + check.error)
                            continue
                    if weak:
                        return False
                    if current.recovery_reason:
                        self._report(tr("Mesma candidata e asserção em três tentativas. Revise a evidência antes de editar.",
                                        "Same candidate and assertion three times. Review evidence before editing."))
                        return False
                    if candidate in failed_implementation_trees:
                        self._report(self._activity(task.id, tr(
                            "A validação voltou a falhar em uma candidata já verificada.",
                            "Validation failed again on a previously checked candidate.",
                        )))
                    failed_implementation_trees.add(candidate)
                    paths = ", ".join(sorted(candidate_paths or ()))
                    previous_error = (
                        f"Continue from the preserved implementation. Current changed paths: {paths}.\n"
                        + (f"Fix only the first failing criterion [{first_failure.criterion_id}] below. "
                           if first_failure else "Fix the project regression reported by verify_suite below. ")
                        + "Keep existing tests unchanged. Declare all paths in the existing diff.\n"
                        + ((first_failure.output if first_failure else "") or error_out)
                    )
                    self._report(self._activity(task.id, tr(
                        "Implementação parcial preservada para corrigir a validação.",
                        "Partial implementation preserved for validation repair.",
                    )))
                    continue
            if failed_stage == "agent_format":
                self._report(tr(f"Tentativa {attempt_num}/{max_attempts}: {error_out}",
                                f"Attempt {attempt_num}/{max_attempts}: {error_out}"))
            repair_checkpoint = tree if preserved_implementation or review_paths else ""
            if tree:
                target = before_call if review_paths else preserved_implementation or tree
                if self.on_state:
                    self.on_state("restoring_step", checkpoint=target)
                self.verifier.restore_tree(target)
                if recover_scope and attempt_num < max_attempts:
                    remaining = max_attempts - attempt_num
                    self._report(self._activity(task.id, tr(
                        f"Alterações do aceite restauradas. Restam {remaining} tentativa(s). {error_out}",
                        f"Acceptance changes rolled back. {remaining} attempt(s) left. {error_out}",
                    )))
                    previous_error = self.verifier.sanitize_output(
                        "The rejected changes were rolled back. Write only the requested acceptance test. "
                        "Use the real project target. Do not create a product copy, helper runner or script. "
                        "Return control to EvoHarness for validation.\n" + error_out
                    )
                    previous_scope_paths = scope_paths
                    continue
                if repeated_scope:
                    self._report(tr(
                        "A criação do aceite voltou a alterar os mesmos arquivos de produção. " + error_out,
                        "Acceptance authoring changed the same production files again. " + error_out,
                    ))
                    return False
                if diff_limit and not diagnostic and not review_paths:
                    return self._subdivide(task, attempts, restart, depth, "diff_limit", error_out, test_first)
            if failed_stage not in {"agent", "agent_timeout", "agent_format"}:
                self._report(tr(f"Tentativa {attempt_num}/{max_attempts} falhou na validação ({failed_stage}).", f"Attempt {attempt_num}/{max_attempts} failed validation ({failed_stage})."))
            if not tree and not test_first and failed_stage == "acceptance" and self._missing_evidence(task, criteria_results):
                return False
            if tree and timed_out and candidate != tree and failed_stage in {"fast_check", "acceptance", "verify_suite"}:
                diff = self.verifier.git_output("diff", "--no-ext-diff", tree, candidate)
                error_out += "\nDiff da tentativa restaurada:\n" + diff
            previous_error = self.verifier.sanitize_output(
                "\n".join(filter(None, (initial_diagnostic, error_out))),
            )
            if tree and phase == "implementation" and agent_stage == "agent_scope" and not scope_errors:
                retained = sorted(self.verifier.changed_paths(tree, target))
                previous_error += (
                    "\nThe rejected edit was rolled back. Current changed paths: "
                    + redact(json.dumps(retained)) + ". Recheck edits and declare the resulting cumulative diff."
                )
            if failed_stage == "acceptance_not_delivered":
                previous_error += (
                    "\nNo acceptance test was delivered. Save one minimal test under tests/ that calls "
                    "the real project operation and reaches a native assertion of the missing behavior. "
                    "Leave production files unchanged and return control to EvoHarness for validation."
                )
            if denials:
                previous_error = "Permission denied: edit. Write only the requested test under tests/. " + previous_error
            previous_scope_paths = scope_paths if tree and test_first else ()

        return False

    def _prepare_internal_task(
        self, parent: Task, proposal: InternalTaskProposal, used: int,
    ) -> tuple[Task, dict[str, str]]:
        if used >= self.config.max_internal_tasks:
            raise _InternalTaskBlocked(
                f"Limite max_internal_tasks ({self.config.max_internal_tasks}) atingido pela tarefa original."
            )
        criteria = {item.id: item for item in parent.acceptance_criteria() if item.required and not item.human_review}
        criterion = criteria.get(proposal.criterion_id)
        if criterion is None:
            raise _InternalTaskBlocked(f"Critério obrigatório desconhecido na proposta: {proposal.criterion_id}.")
        parent_commands = {parent.acceptance_cmd.strip(), self.config.verify_suite.strip()}
        parent_commands.update(item.acceptance_cmd.strip() for item in parent.acceptance_criteria())
        if proposal.acceptance_cmd in parent_commands:
            raise _InternalTaskBlocked("A atividade interna precisa de um comando de aceite próprio.")
        if not self.verifier.permits_command(proposal.acceptance_cmd):
            raise _InternalTaskBlocked("Comando de aceite da atividade interna ausente de allowed_commands.")
        child_id = f"{parent.id}-I{used + 1}"
        child = replace(
            parent, id=child_id, title=proposal.title, objective=proposal.objective,
            acceptance_cmd=proposal.acceptance_cmd, auto_acceptance=False, criteria=[], dependencies=[],
            origin=criterion.origin, source_format="", original_text="",
        )
        return child, {**asdict(proposal), "id": child_id, "parent_id": parent.id}

    def _run_internal_task(self, child: Task, metadata: dict[str, str], attempts: list[AttemptRecord]) -> None:
        self._report(f"[{metadata['parent_id']}] Executando atividade interna [{child.id}] {child.title}.")
        result = self._execute_with_followups(child, attempts, internal=True)
        passed = result.status == "PASSED"
        evidence = AttemptRecord(
            len(attempts) + 1, passed, "" if passed else "internal_task_failed",
            "" if passed else result.diagnosis, phase="internal_task", task_id=child.id, internal_task=metadata,
            criteria_results=result.criteria_results or result.preflight_criteria_results, agent_called=False,
        )
        attempts.append(evidence)
        command_log.decision(evidence)
        if self.on_state:
            self.on_state("recording_evidence", attempt=evidence)
        if not passed:
            raise _InternalTaskBlocked(f"Atividade interna [{child.id}] {result.status}. {result.diagnosis}")

    def _subdivide(
        self, task: Task, attempts: list[AttemptRecord], restart: int, depth: int,
        cause: str, reason: str, test_first: bool,
    ) -> bool:
        if test_first or depth >= self.config.max_subdivisions or len(task.criteria) < 2:
            attempts.append(AttemptRecord(
                len(attempts) + 1, False, cause, reason, restart=restart,
                phase="test_first" if test_first else "implementation",
                task_id=task.id, agent_called=False,
                diff_limit=attempts[-1].diff_limit if cause == "diff_limit" else None,
            ))
            return False
        midpoint = len(task.criteria) // 2
        criteria_groups = (task.criteria[:midpoint], task.criteria[midpoint:])
        plan = [[criterion.id for criterion in group] for group in criteria_groups]
        if self.on_state:
                self.on_state("subdividing", plan=plan, subdivision_depth=depth + 1, reason=reason)
        self._report(f"Subdivisão {depth + 1}: " + ", ".join(" / ".join(ids) for ids in plan))
        for criteria in criteria_groups:
            step = replace(task, criteria=criteria, acceptance_cmd="")
            before = self.verifier.snapshot_tree()
            validation = self._run_validation_stages(step, step_only=True)
            if self.verifier.snapshot_tree() != before:
                self.verifier.restore_tree(before)
                attempts.append(AttemptRecord(
                    len(attempts) + 1, False, "agent_scope", "A verificação alterou o passo.", agent_called=False,
                ))
                return False
            if not validation.passed and not self._attempt_round(step, attempts, restart, "", depth=depth + 1):
                return False
        before = self.verifier.snapshot_tree()
        validation = self._run_validation_stages(task, step_only=depth > 0)
        if self.verifier.snapshot_tree() != before:
            self.verifier.restore_tree(before)
            validation.failed_stage = "agent_scope"
            validation.error = "A verificação alterou a árvore consolidada."
        attempts.append(AttemptRecord(
            len(attempts) + 1, validation.passed, validation.failed_stage, validation.error,
            restart=restart, criteria_results=validation.criteria, agent_called=False,
        ))
        return validation.passed

    def _confirm_red(
        self, task: Task, *, has_test_assertion: bool = True, changed_paths: set[str] | None = None,
        candidate_tree: str = "", deliveries: list[dict] | None = None,
    ) -> tuple[bool, str, dict[str, float], str, str | None]:
        if not task.acceptance_cmd:
            hint = discovery_hint(self.repo_path, task.id, changed_paths) if changed_paths else ""
            return False, tr(
                f"Nenhum teste de aceite encontrado para {task.id}. Confira o caminho e o título. ",
                f"No acceptance test discovered for {task.id}. Check the path and title. ",
            ) + hint, {}, "discovery", None
        activity = self._activity(task.id, tr(
            "Verificando o teste de aceite antes da implementação", "Checking acceptance before implementation",
        ))
        context = dict(deliveries=deliveries, tests=changed_paths) if deliveries else {}
        with self.command_guard(), self._report_stage(activity):
            check = (
                self.verifier.run_command_in_tree(task.acceptance_cmd, candidate_tree, **context)
                if candidate_tree else self.verifier.run_command(task.acceptance_cmd, **context)
            )
        durations = {"red_check": check.duration_sec}
        failures = terminal_acceptance_failures(self.repo_path, changed_paths or set(), task.id)
        outcome = classify_validation(check, invalid_test=bool(failures))
        if failures:
            message = tr(
                "O teste contém uma falha incondicional ou espera uma exceção de uma função vazia.",
                "The test contains an unconditional failure or expects an empty callback to throw.",
            )
            return False, message + "\n" + "\n".join(failures), durations, "terminal_failure", outcome
        if deliveries and outcome in {"BEHAVIOR_FAILURE", "CONTRACT_MISSING", "PASSED"}:
            requirements = " ".join([task.objective, *(c.description for c in task.criteria)])
            operation = next((item["name"] for item in deliveries
                              if item.get("kind") in {"value", "both"} and item.get("name")
                              and re.search(rf"(?<!\w){re.escape(item['name'])}\s*\(", requirements)), None)
            if operation and (path := source_only_test(self.repo_path, changed_paths or set(), task.id)):
                message = tr(
                    f"{path} verifica texto, sem demonstrar a execução de {operation}. "
                    "Exercite a operação pública e confira o resultado observável.",
                    f"{path} checks text without demonstrating execution of {operation}. "
                    "Exercise the public operation and check its observable result.",
                )
                return False, message, durations, "source_only", "INVALID_TEST"
        if outcome == "CONTRACT_MISSING":
            self._report(tr(
                "O teste confirmou a ausência do contrato planejado. Iniciando a implementação.",
                "The test confirmed the planned contract is missing. Starting implementation.",
            ))
            return True, check.output, durations, "", outcome
        if check.functional_failure and not check.test_execution_error:
            if not has_test_assertion:
                return False, f"Nenhuma asserção funcional reconhecida no teste.\n{check.output}", durations, "", "INCONCLUSIVE"
            self._report(tr("Teste reproduziu uma falha funcional. Iniciando a implementação.", "The test reproduced a functional failure. Starting implementation."))
            return True, check.output, durations, "", outcome
        if check.passed:
            if candidate_tree and has_test_assertion and self.config.isolated:
                controls = entry_controls(self.repo_path, task.objective or task.title)
                if controls:
                    for index, control in enumerate(controls):
                        with self.command_guard():
                            probe = self.verifier.run_command_in_tree(
                                task.acceptance_cmd, candidate_tree, control=control,
                            )
                        if index == 0:
                            durations["positive_control"] = probe.duration_sec
                            if not probe.passed:
                                return False, tr(
                                    "O teste falhou com as entradas preservadas e uma linha em branco adicional.",
                                    "The test failed with all entries preserved and one additional blank line.",
                                ) + "\n" + probe.output, durations, "weak_control", outcome
                            continue
                        durations[f"negative_control_{index}"] = probe.duration_sec
                        if not probe.functional_failure or probe.test_execution_error:
                            return False, tr(
                                f"O teste não comprovou a entrada {index} de {control[0]} em cópia temporária.",
                                f"The test did not prove entry {index} of {control[0]} in a temporary copy.",
                            ) + "\n" + probe.output, durations, "weak_control", outcome
                    self._report(tr(
                        "O teste detectou cada entrada removida. Validando a entrega existente sem chamar o agente.",
                        "The test detected each removed entry. Validating existing work without calling the agent.",
                    ))
                    return True, "", durations, "existing_behavior", outcome
            return False, (
                "O novo teste já passou. Confirme se ele exercita o requisito descrito. "
                "Não altere a expectativa apenas para forçar uma falha."
            ), durations, "already_passed", outcome
        if not has_test_assertion and changed_paths and check.exit_code != 124:
            hint = discovery_hint(self.repo_path, task.id, changed_paths)
            return False, tr(
                "Teste localizado sem asserção nativa reconhecida. ",
                "Test found without a recognized native assertion. ",
            ) + hint + "\n" + check.output, durations, "execution_error", outcome
        repair = "" if check.exit_code == 124 else "execution_error"
        return False, f"O teste não conseguiu executar corretamente:\n{check.output}", durations, repair, outcome

    def run_all(
        self, tasks: list[Task], *, stop_on_failure: bool = False, skip_dependents: bool = False,
    ) -> list[TaskResult]:
        """
        <summary>
        Processa sequencialmente a lista de tarefas e persiste a telemetria final da rodada.
        </summary>
        <param name="tasks">Lista ordenada de tarefas canônicas.</param>
        <returns>Lista com os resultados individuais de cada tarefa executada.</returns>
        """
        results: list[TaskResult] = []
        approved: set[str] = set()
        started = False
        for index, task in enumerate(tasks, start=1):
            self._report(tr(f"Tarefa {index}/{len(tasks)} [{task.id}] {task.title}", f"Task {index}/{len(tasks)} [{task.id}] {task.title}"))
            missing = set(task.dependencies) - approved
            if missing:
                result = TaskResult(
                    task.id, task.title, "SKIPPED" if skip_dependents else "BLOCKED",
                    diagnosis=f"Dependências pendentes: {', '.join(sorted(missing))}", contract=task,
                )
                self._report(result.diagnosis)
            else:
                try:
                    delay = self.config.task_delay_sec
                    if started and delay:
                        self._report(tr(f"Aguardando {delay} s antes de iniciar {task.id}. Ctrl+C interrompe o lote.",
                                        f"Waiting {delay} s before starting {task.id}. Ctrl+C stops the batch."))
                        time.sleep(delay)
                    started = True
                    result = self.execute_task(task)
                except KeyboardInterrupt:
                    result = self._interrupted_task(task)
            if result.status == "PASSED":
                approved.add(task.id)
            results.append(result)
            statuses = {
                "PASSED": tr("aprovada", "passed"), "FAILED": tr("falhou", "failed"),
                "BLOCKED": tr("bloqueada", "blocked"), "SKIPPED": tr("pulada", "skipped"),
                "PARTIAL": tr("parcial", "partial"), "INTERRUPTED": tr("interrompida pelo usuário", "interrupted by user"),
            }
            if result.attempts and result.attempts[-1].stage_failed == "context_limit":
                self._report(result.attempts[-1].error_output)
                self._report(tr("Registro da execução em ", "Run log at ") + str(self.repo_path/".harness/run_log.json"))
            status = statuses[result.status]
            self._report(tr(f"Tarefa {index}/{len(tasks)} [{task.id}] {status}.", f"Task {index}/{len(tasks)} [{task.id}] {status}."))
            verdicts = {
                "PASSED": tr("aprovado", "passed"), "FAILED": tr("reprovado", "failed"),
                "INCONCLUSIVE": tr("inconclusivo", "inconclusive"),
            }
            for evidence in result.criteria_results:
                self._report(f"  [{evidence.criterion_id}] {verdicts[evidence.status]}")
            if result.diagnosis == ORIGINAL_CHECKOUT_CHANGED or result.status == "INTERRUPTED" or not skip_dependents and (
                result.status == "BLOCKED" or stop_on_failure and result.status != "PASSED"
            ):
                break

        self.telemetry_store.save_run(self.config, results)
        return results
