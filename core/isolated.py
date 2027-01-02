"""Execução de tarefas em worktrees Git e integração por fast-forward."""

from core import command_log
import json
import re
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from getpass import getuser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from adapters.protected_paths import PROTECTED_DIRECTORIES
from adapters.verifier import Verifier
from core.terminal import run_log
from core.candidate_controls import check_sensitivity, unexpected_artifacts
from core.candidates import previous_runs, recover_budget_tests, restore_candidate
from core.decomposition import planned_criteria
from core.harness_files import write_snapshot
from adapters.speckit_batch import SpecKitProgress
from core.suite_recovery import EXTERNAL_FAILURES
from core.loop import ORIGINAL_CHECKOUT_CHANGED, OriginalCheckoutChanged, OrchestratorLoop
from core.locale import execution_status, tr
from core.models import AcceptanceCriterion, AttemptRecord, CriterionEvidence, RunConfig, SourceReference, Task, TaskResult
from core.redaction import redact, redact_fields
from core.release import package_version


def git(repo: Path, *args: str) -> str:
    result = command_log.git(
        ["git", *args], cwd=repo, capture_output=True, encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"Falha em git {args[0]}.")
    return result.stdout


def _checkout_hashes(root, paths):
    hashes = {}
    for name in paths:
        path = root / name
        if not path.is_relative_to(root) or ".." in path.parts or path.parent.resolve() != path.parent:
            raise ValueError("Invalid checkout path.")
        if path.is_symlink():
            hashes[name] = "link:" + str(path.readlink())
        elif path.is_file():
            with path.open("rb") as stream:
                digest = sha256()
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
                hashes[name] = digest.hexdigest()
        else:
            hashes[name] = None
    return hashes


def _prepare_checkout(verifier, root, tree, paths):
    before = _checkout_hashes(root, paths)
    files = [name for name, value in before.items() if value and not value.startswith("link:")]
    if files:
        # Índice novo evita que o Git reutilize o stat dos arquivos escritos pelo agente.
        with TemporaryDirectory() as directory:
            index = Path(directory) / "index"
            verifier.git_output("read-tree", tree, index=index)
            verifier.git_output("checkout-index", "--force", "-z", "--stdin", index=index,
                                path_input="\0".join(files) + "\0")
    after = _checkout_hashes(root, paths)
    return after, [name for name in paths if before[name] != after[name]]


def _verify_checkout(root, expected):
    if expected and _checkout_hashes(root, expected) != expected:
        raise ValueError(tr("O checkout divergiu dos arquivos validados. Revise os arquivos antes de retomar.",
                            "The checkout differs from the validated files. Review them before resuming."))


class DirtyWorktreeError(ValueError):
    def __init__(self, branch: str, changes: list[str]):
        super().__init__(tr("A árvore de trabalho do Git está suja (há alterações locais).",
                            "The Git worktree has local changes."))
        self.branch = branch
        self.changes = changes


def original_state(repo: Path, *, source: str = "") -> tuple[str, str]:
    root = Path(git(repo, "rev-parse", "--show-toplevel").strip()).resolve()
    if root != repo.resolve():
        raise ValueError(tr("A execução isolada exige a raiz do repositório Git.", "Isolated runs require the Git repository root."))
    branch = git(repo, "symbolic-ref", "--short", "HEAD").strip()
    head = git(repo, "rev-parse", "HEAD").strip()
    exclusions = [":(exclude,top).harness"]
    if source:
        exclusions.append(f":(exclude,top,literal){source}")
    changes = git(
        repo, "-c", "core.quotePath=false", "status", "--porcelain", "--untracked-files=all", "--", ".", *exclusions,
    ).splitlines()
    if changes:
        raise DirtyWorktreeError(branch, changes)
    return branch, head


def _previous_attempt_feedback(journal: Path, current: dict) -> dict[tuple[str, str], str]:
    for execution_id, previous in previous_runs(journal, current):
        if previous.get("decomposition") != current.get("decomposition"):
            continue
        if previous.get("transition") == "completed":
            return {}
        feedback = {}
        seen = set()
        attempts = previous.get("attempts", [])
        if not isinstance(attempts, list):
            continue
        for attempt in reversed(attempts):
            if not isinstance(attempt, dict):
                continue
            key = (attempt.get("task_id"), attempt.get("phase"))
            if not isinstance(key[0], str) or key[1] not in ("test_first", "diagnostic", "implementation"):
                continue
            if key in seen:
                continue
            seen.add(key)
            error = attempt.get("error_output")
            if not attempt.get("passed") and attempt.get("stage_failed") and isinstance(error, str) and error.strip():
                if (
                    key[1] == "test_first" and attempt.get("agent_exit_code") == 124
                    and error.strip() == "O novo teste está inconclusivo. Nenhuma asserção reconhecida no diff."
                ):
                    error = (
                        "Acceptance test authoring timed out before producing a recognized assertion. "
                        "Start with the smallest runnable scenario that fails on the required behavior."
                    )
                feedback[key] = (
                    f"Evidence from the previous isolated run ({execution_id}). "
                    "The new worktree starts at the base commit without the previous diff. "
                    "Use the diagnostic below to address the cause before retrying.\n"
                    f"{redact(error).strip()[:1600]}"
                )
        if seen:
            return feedback
    return {}


class IsolatedLoop(OrchestratorLoop):
    def __init__(
        self, repo: Path, config: RunConfig, *, prepare_source=None, publish_source=None, review=None,
        budget_pause: bool = False, selected_candidate: str | None = None,
        source: str = "", recovered: tuple[str, dict] | None = None,
        implementation_history: list[AttemptRecord] | None = None, **kwargs,
    ):
        super().__init__(repo, config, **kwargs)
        self.prepare_source = prepare_source
        self.publish_source = publish_source
        self.budget_pause = budget_pause
        self.selected_candidate = selected_candidate
        self.review = review
        self.original_branch, self.expected_head = original_state(repo, source=source)
        self.recovered = recovered
        self.implementation_history = implementation_history

    def execute_task(self, task: Task) -> TaskResult:
        repo = self.repo_path
        branch = git(repo, "symbolic-ref", "--short", "HEAD").strip()
        base = git(repo, "rev-parse", "HEAD").strip()
        if (branch, base) != (self.original_branch, self.expected_head):
            return TaskResult(task.id, task.title, "BLOCKED", diagnosis="A branch original mudou durante o lote.")
        execution_id = self.recovered[0] if self.recovered else uuid4().hex
        task_branch = f"evoharness/{execution_id}"
        worktree = repo / ".harness" / "worktrees" / execution_id
        journal = repo / ".harness" / "state" / f"{execution_id}.json"
        for directory in (journal.parent, worktree.parent):
            if directory.resolve() != directory:
                raise ValueError(tr(f"Diretório de execução fora de .harness: {directory}", f"Execution directory is outside .harness: {directory}"))
        journal.parent.mkdir(parents=True, exist_ok=True)
        worktree.parent.mkdir(parents=True, exist_ok=True)
        task_source = Path(task.origin.path) if task.origin and not self.prepare_source else None
        source_digest = sha256(task_source.read_bytes()).hexdigest() if task_source and task_source.is_file() else ""
        checklist = Path(task.protected_files[0]) if self.prepare_source else None
        checklist_path = checklist.relative_to(repo).as_posix() if checklist else ""
        checklist_contents = checklist.read_bytes() if checklist else None
        state = self.recovered[1] if self.recovered else {
            "schema_version": 1, "policy_version": 1, "prompt_version": 1,
            "evoharness_version": package_version(),
            "task": asdict(task), "original_branch": branch, "base": base,
            "task_branch": task_branch, "worktree": str(worktree), "source_sha256": source_digest,
            "config": asdict(self.config),
            "input_publication": self.prepare_source(task) if self.prepare_source else None,
        }
        if not self.recovered:
            state["config_sha256"] = sha256(json.dumps(state["config"], sort_keys=True).encode()).hexdigest()
            state["task_sha256"] = sha256(json.dumps(state["task"], sort_keys=True).encode()).hexdigest()
        previous_feedback = {} if self.recovered or self.config.decompose else _previous_attempt_feedback(journal, state)

        def save_execution_plan():
            state["execution_plan"] = [
                {"id": f"P{i:02}", "objective": redact(c.description), "obligations": [c.id],
                 "expected_paths": task.allowed_paths or task.context_files,
                 "verification": [{"id": c.id, "command": c.acceptance_cmd,
                                   "mechanism": "human" if c.human_review else "executable"}]}
                for i, c in enumerate(isolated_task.acceptance_criteria(), 1)
            ]

        def record(transition: str, **fields) -> None:
            attempt = fields.pop("attempt", None)
            if attempt is not None:
                state.setdefault("attempts", []).append(asdict(attempt))
                if attempt.decomposition is not None:
                    state["decomposition"] = attempt.decomposition
                    state["plan_sha256"] = sha256(json.dumps(attempt.decomposition, sort_keys=True).encode()).hexdigest()
                    worker.previous_feedback = _previous_attempt_feedback(journal, state)
                    save_execution_plan()
            cancellation = fields.pop("agent_cancellation", None)
            if cancellation is not None:
                state.setdefault("agent_cancellations", []).append({
                    "attempt": state.get("attempt_number"),
                    "phase": state.get("phase"),
                    "status": cancellation,
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                })
            state.update(fields, transition=transition)
            persisted = {**state, "task": redact_fields(state["task"]), "config": redact_fields(state["config"])}
            for key in ("result", "reason", "attempts", "decisions", "question"):
                if key in persisted:
                    persisted[key] = redact_fields(persisted[key])
            write_snapshot(journal, json.dumps(persisted, ensure_ascii=False, indent=2))
            command_log.transition(state)

        def publish_status(status: str, reason: str, action: str, evidence: str) -> None:
            self._report(redact(execution_status(
                status, reason, tr(f"{branch}; tarefa {task_branch}; {worktree}", f"{branch}; task {task_branch}; {worktree}"),
                evidence, action,
            )))

        def blocked(result: TaskResult, reason: str) -> TaskResult:
            result = replace(result, status="BLOCKED", diagnosis=reason)
            record(state["transition"], blocked=True, reason=reason, result=asdict(result))
            publish_status(tr("Bloqueada", "Blocked"), reason, tr("Inspecione a árvore da tarefa preservada.", "Inspect the preserved task worktree."), str(journal))
            return result

        def check_checkout() -> None:
            changes = []
            try:
                if original_state(repo, source=checklist_path) != (branch, base):
                    changes.append(tr("A branch ou o commit mudou.", "The branch or commit changed."))
            except DirtyWorktreeError as error:
                changes.extend(error.changes)
            except (OSError, RuntimeError, ValueError) as error:
                changes.append(tr(f"Git não conseguiu verificar o checkout: {error}",
                                  f"Git could not verify the checkout: {error}"))
            if checklist and (not checklist.is_file() or checklist.read_bytes() != checklist_contents):
                changes.append(f" M {checklist_path}")
            if changes:
                raise OriginalCheckoutChanged(changes)

        @contextmanager
        def guard_checkout():
            check_checkout()
            try:
                yield
            finally:
                check_checkout()

        def checkout_blocked(error: OriginalCheckoutChanged, result: TaskResult) -> TaskResult:
            reason = redact(f"{error}\n" + "\n".join(error.changes))
            result = replace(result, status="BLOCKED", diagnosis=ORIGINAL_CHECKOUT_CHANGED)
            record("blocked", reason=reason, result=asdict(result),
                   original_checkout_changes=redact_fields(error.changes), validation_pending=False)
            publish_status(tr("Bloqueada", "Blocked"), reason,
                           tr("Revise as alterações no checkout principal antes de executar novamente.",
                              "Review the original checkout changes before running again."), str(journal))
            return result

        if not self.recovered:
            record("creating_worktree")
            self._report(self._activity(task.id, tr("Criando a worktree da tarefa", "Creating the task worktree")))
            git(repo, "worktree", "add", "-b", task_branch, str(worktree), base)
        record("executing")

        def relocate(name: str) -> str:
            path = Path(name)
            if path.is_absolute() and path.is_relative_to(repo):
                return str(worktree / path.relative_to(repo))
            return name

        isolated_task = replace(
            task, context_files=[relocate(name) for name in task.context_files],
            protected_files=[relocate(name) for name in task.protected_files],
        )
        used_agent_restarts = sum(
            attempt.get("stage_failed") == "agent_restart" for attempt in state.get("attempts", [])
        )
        worker_config = replace(
            self.config, auto_commit=False,
            rules_files=[relocate(name) for name in self.config.rules_files],
            max_agent_restarts=max(0, self.config.max_agent_restarts - used_agent_restarts),
        )
        used_internal_tasks = sum(
            attempt.get("stage_failed") == "internal_task_requested" for attempt in state.get("attempts", [])
        )
        worker = OrchestratorLoop(
            worktree, worker_config, progress=self.progress, on_state=record,
            command_guard=guard_checkout,
            used_internal_tasks=used_internal_tasks, previous_feedback=previous_feedback,
        )
        worker.skill_root = repo
        worker.learning = self.learning
        tracked = git(worktree, "ls-files", "-z").split("\0")[:-1]
        record(
            "planning",
            inventory={"tracked_files": len(tracked), "context_files": task.context_files},
            execution_plan=state.get("execution_plan") or [{
                "id": "P01", "objective": task.objective,
                "obligations": [criterion.id for criterion in task.acceptance_criteria()],
                "expected_paths": task.allowed_paths or task.context_files,
                "verification": [
                    {"id": criterion.id, "command": criterion.acceptance_cmd,
                     "mechanism": "human" if criterion.human_review else "executable"}
                    for criterion in task.acceptance_criteria()
                ],
            }],
        )
        try:
            validation_only = bool(self.recovered and state.get("validation_pending"))
            suite_pending = validation_only and state.get("result", {}).get("diagnosis") in EXTERNAL_FAILURES
            authorized = worker.verifier.allowed_commands
            if self.review and authorized is not None:
                requested = {
                    command.strip() for command in (
                        task.acceptance_cmd, *(criterion.acceptance_cmd for criterion in task.criteria),
                    ) if command.strip()
                }
                for command in sorted(requested - authorized):
                    question = "Autorizar este comando de aceite para a tarefa atual? " + command
                    record("awaiting_exception", question=question)
                    publish_status(tr("Pausada", "Paused"), tr("Comando ausente da allowlist.", "Command is missing from the allowlist."), tr("Aprove ou recuse o comando.", "Approve or deny the command."), command)
                    accepted = self.review(redact(question))
                    state.setdefault("decisions", []).append({
                        "command": command, "question": question, "accepted": accepted,
                        "responsible": getuser(), "at": datetime.now(timezone.utc).isoformat(),
                    })
                    record("exception_reviewed")
                    if accepted:
                        authorized.add(command)
            if validation_only:
                paths = (
                    worker.verifier.changed_paths(base, worker.verifier.snapshot_tree())
                    if isolated_task.source_format == "speckit" else None
                )
                if isolated_task.auto_acceptance and not isolated_task.acceptance_cmd and not isolated_task.criteria:
                    isolated_task.acceptance_cmd = worker._discover_acceptance(task.id, paths=paths)
                isolated_task.criteria = [
                    replace(criterion, acceptance_cmd=worker._discover_acceptance(f"{task.id}-{criterion.id}", paths=paths))
                    if not criterion.human_review and not criterion.acceptance_cmd else criterion
                    for criterion in isolated_task.criteria
                ]
                result = TaskResult(task.id, task.title, "PASSED", contract=isolated_task)
            elif self.implementation_history is not None:
                result = worker.execute_task(isolated_task, implementation_history=self.implementation_history)
            else:
                candidate = None
                if self.budget_pause:
                    with guard_checkout():
                        recover_budget_tests(worker, isolated_task, state)
                if not self.recovered and self.config.reuse_candidate:
                    manual = {}
                    if self.selected_candidate:
                        manual = dict(selected=self.selected_candidate, review=self.review)
                    candidate = restore_candidate(worker, isolated_task, journal, state, **manual)
                if candidate:
                    isolated_task = candidate.task
                    worker.reused_from = candidate.execution_id
                    worker.previous_feedback = {}
                    save_execution_plan()
                    worker.reused_commands = candidate.commands
                    worker.reused_acceptance = {
                        key: (state["base"], red_tree) for key, red_tree in candidate.tests.items()
                        if key in candidate.commands
                    }
                    if task.id in candidate.commands:
                        isolated_task.acceptance_cmd = candidate.commands[task.id]
                    self._report(self._activity(task.id, tr(
                        f"Revalidando candidata da execução {candidate.execution_id}",
                        f"Revalidating candidate from run {candidate.execution_id}",
                    )))
                    if candidate.plan is not None:
                        state["decomposition"] = candidate.plan
                        state["plan_sha256"] = sha256(json.dumps(candidate.plan, sort_keys=True).encode()).hexdigest()
                    record("revalidating", reused_from=candidate.execution_id, checkpoint=candidate.tree,
                           selected_candidate=self.selected_candidate,
                           reused_tests=candidate.tests)
                if self.recovered and state.get("plan_sha256"):
                    result = worker.execute_task(isolated_task, plan_validated=True)
                else:
                    result = worker.execute_task(isolated_task)
                if candidate:
                    result.reused_from = candidate.execution_id
            check_checkout()
        except KeyboardInterrupt:
            result = self._interrupted_task(task)
        except OriginalCheckoutChanged as error:
            return checkout_blocked(error, TaskResult(task.id, task.title, "BLOCKED", error.attempts, contract=task))
        except (OSError, ValueError, RuntimeError) as error:
            return blocked(TaskResult(task.id, task.title, "BLOCKED", contract=task), str(error))
        if result.status == "INTERRUPTED":
            result = replace(result, contract=task)
            record("interrupted", reason=result.diagnosis, result=asdict(result))
            publish_status(tr("Interrompida", "Interrupted"), result.diagnosis, tr("Inspecione a árvore da tarefa preservada.", "Inspect the preserved task worktree."), str(journal))
            return result
        record("validating", result=asdict(result))
        if result.status != "PASSED":
            reason = result.diagnosis or "As verificações da tarefa ficaram pendentes."
            if reason == "ACTIVE_LIMIT" or git(worktree, "status", "--porcelain"):
                result = replace(result, status="PARTIAL", diagnosis=reason)
                pending = reason == "VALIDATION_TIMEOUT" or reason in EXTERNAL_FAILURES
                record("partial", reason=reason, result=asdict(result),
                       checkpoint=worker.verifier.snapshot_tree(), validation_pending=pending)
                action = tr(f"Repita o aceite com evoharness run --resume {execution_id}.",
                            f"Retry acceptance with evoharness run --resume {execution_id}.") if pending else (
                    tr("Inspecione o trabalho preservado.", "Inspect the preserved work.")
                )
                if reason == "ACTIVE_LIMIT":
                    action = tr(f"Abra outra janela com evoharness run --resume {execution_id}.",
                                f"Start another time window with evoharness run --resume {execution_id}.")
                publish_status(tr("Parcial", "Partial"), reason, action, str(journal))
                return result
            record("discarding_empty_worktree", reason=reason)
            git(repo, "worktree", "remove", str(worktree))
            git(repo, "branch", "-d", task_branch)
            record("blocked", reason=reason)
            publish_status(tr("Bloqueada", "Blocked"), reason, tr("Resolva a pendência registrada e execute novamente.", "Resolve the reported issue and run again."), str(journal))
            return replace(result, status="BLOCKED", diagnosis=reason)

        try:
            if git(worktree, "rev-parse", "HEAD").strip() != base:
                raise ValueError(tr("O agente alterou o commit base da tarefa.", "The agent changed the task base commit."))
            expected_tree = worker.verifier.snapshot_tree()
            paths = sorted(worker.verifier.changed_paths(base, expected_tree))
            if any(
                any(part.casefold() in (*PROTECTED_DIRECTORIES, ".harness") for part in Path(path).parts)
                for path in paths
            ):
                raise ValueError(tr("O diff altera documentos ou estado reservado.", "The diff changes protected documents or state."))
            if task.allowed_paths:
                outside = [
                    path for path in paths
                    if not any(fnmatchcase(path, pattern) for pattern in task.allowed_paths)
                ]
                if outside:
                    raise ValueError(f"Arquivos fora do escopo autorizado: {', '.join(outside)}.")
            artifacts = unexpected_artifacts(task, worker.verifier, base, paths)
            if artifacts:
                raise ValueError("Arquivos temporários não solicitados: " + ", ".join(artifacts))
            hashes, converted = _prepare_checkout(worker.verifier, worktree, expected_tree, paths)
            record("validating_checkout", checkout_hashes=hashes, checkout_changed=converted)
            verification = worker._run_validation_stages(isolated_task)
            if converted and not verification.passed:
                verification.error = tr(
                    f"Falha após checkout do Git. Confira a formatação de {converted}. ",
                    f"Failure after Git checkout. Check formatting of {converted}. ",
                ) + verification.error
            _verify_checkout(worktree, hashes)
            generated = (validation_only and any(
                a.get("phase") == "test_first" and a.get("passed") for a in state.get("attempts", [])
            )) or task.id in worker.reused_acceptance or any(
                a.phase == "test_first" and a.passed and a.task_id == task.id for a in result.attempts
            )
            check_sensitivity(worktree, worker.verifier, worker.command_guard, isolated_task,
                              expected_tree, paths, verification, report=self._report, generated=generated)
            if verification.failed_stage in {"weak_acceptance", "control_error"}:
                result = replace(result, criteria_results=verification.criteria)
            unchanged = worker.verifier.snapshot_tree() == expected_tree
            if unchanged and suite_pending:
                origin = ""
                if verification.failed_stage == "verify_suite" and not verification.timed_out:
                    origin = worker._suite_origin(verification.suite_check, task.id)
                attempt = AttemptRecord(
                    attempt=len(state.get("attempts", [])) + 1, phase="revalidation", task_id=task.id,
                    tree=expected_tree, agent_called=False, passed=verification.passed,
                    stage_failed=verification.failed_stage, error_output=verification.error,
                    validation_durations_sec=verification.durations, criteria_results=verification.criteria,
                    duration_sec=sum(verification.durations.values()), timestamp_utc=datetime.now(timezone.utc).isoformat(),
                    suite_origin=origin,
                )
                record("recording_evidence", attempt=attempt)
                result = replace(result, attempts=[attempt], criteria_results=verification.criteria)
                if origin in EXTERNAL_FAILURES:
                    result = replace(result, status="PARTIAL", diagnosis=origin)
                    record("partial", reason=origin, result=asdict(result),
                           checkpoint=expected_tree, validation_pending=True)
                    publish_status(tr("Parcial", "Partial"), origin,
                                   tr(f"Após corrigir a causa, execute evoharness run --resume {execution_id}.",
                                      f"After resolving the cause, run evoharness run --resume {execution_id}."), str(journal))
                    return result
            if unchanged and verification.timed_out:
                result = replace(result, status="PARTIAL", diagnosis="VALIDATION_TIMEOUT",
                                 criteria_results=verification.criteria)
                record("partial", reason=verification.error, result=asdict(result),
                       checkpoint=expected_tree, validation_pending=True)
                publish_status(tr("Parcial", "Partial"), verification.error,
                               tr(f"Repita o aceite com evoharness run --resume {execution_id}.",
                                  f"Retry acceptance with evoharness run --resume {execution_id}."), str(journal))
                return result
            if unchanged and validation_only and not verification.passed:
                result = replace(result, status="PARTIAL", diagnosis="VALIDATION_FAILED",
                                 criteria_results=verification.criteria)
                record("partial", reason=verification.error, result=asdict(result),
                       checkpoint=expected_tree, validation_pending=False)
                publish_status(tr("Parcial", "Partial"), verification.error, tr("Revise a falha antes de retomar a implementação.", "Review the failure before resuming implementation."), str(journal))
                return result
            if not verification.passed or not unchanged:
                raise ValueError(verification.error or "A validação modificou a árvore candidata.")
            for criterion in isolated_task.criteria:
                if not criterion.human_review:
                    continue
                question = f"[{criterion.id}] {criterion.description}"
                record("awaiting_review", tree=expected_tree, question=question)
                publish_status(tr("Pausada", "Paused"), question, tr("Revise a árvore candidata e registre a decisão.", "Review the candidate and record your decision."), expected_tree)
                accepted = self.review(redact(question)) if self.review else False
                decision = {
                    "criterion": criterion.id, "question": question, "accepted": accepted,
                    "responsible": getuser(), "tree": expected_tree, "at": datetime.now(timezone.utc).isoformat(),
                }
                state.setdefault("decisions", []).append(decision)
                record("reviewed")
                if not accepted and criterion.required:
                    raise ValueError(tr(f"Revisão humana não aprovada para {criterion.id}.", f"Human review did not approve {criterion.id}."))
                verification.criteria = [
                    CriterionEvidence(
                        evidence.criterion_id, "PASSED" if accepted else "FAILED",
                        output=f"Decisão humana registrada em {journal}.",
                    ) if evidence.criterion_id == criterion.id else evidence
                    for evidence in verification.criteria
                ]
            if worker.verifier.snapshot_tree() != expected_tree:
                raise ValueError(tr("A árvore candidata mudou durante a revisão.", "The candidate tree changed during review."))
            check_checkout()
            publication = self.prepare_source(task) if self.prepare_source else None
            if publication and checklist:
                git(worktree, "--literal-pathspecs", "ls-files", "--error-unmatch", "--", checklist_path)
                SpecKitProgress.prepare_commit(worktree / checklist_path, task.id, checklist_contents, publication)
                git(worktree, "--literal-pathspecs", "add", "--", checklist_path)
                marked_tree = git(worktree, "write-tree").strip()
                if worker.verifier.changed_paths(expected_tree, marked_tree) != {checklist_path}:
                    raise ValueError("O commit deve acrescentar somente a marcação da tarefa aprovada.")
                expected_tree = marked_tree
                paths = sorted([*paths, checklist_path])
            if paths:
                record("committing", files=paths)
                self._report(self._activity(task.id, tr("Criando commit da tarefa", "Creating the task commit")))
                git(worktree, "commit", "-m", f"feat(harness): [{task.id}] {task.title}")
                if git(worktree, "rev-parse", "HEAD^{tree}").strip() != expected_tree:
                    raise ValueError(tr("O commit divergiu da árvore verificada.", "The commit differs from the verified tree."))
            candidate = git(worktree, "rev-parse", "HEAD").strip()
            check_checkout()
            if source_digest and (
                not task_source.is_file() or sha256(task_source.read_bytes()).hexdigest() != source_digest
            ):
                raise ValueError(tr("A fonte da tarefa mudou durante a execução.", "The task source changed during execution."))
            _verify_checkout(worktree, hashes)
            result = replace(
                result, criteria_results=verification.criteria,
                contract=replace(task, criteria=isolated_task.criteria, acceptance_cmd=isolated_task.acceptance_cmd),
            )
            record("integrating", candidate=candidate, files=paths, publication=publication,
                   result=asdict(result), validated_diagnosis=redact_fields(result.diagnosis))
            if candidate != base:
                self._report(self._activity(task.id, tr("Integrando no checkout principal", "Integrating into the original checkout")))
                git(repo, "merge", "--ff-only", candidate)
            _verify_checkout(repo, hashes)
            self.expected_head = candidate
            record("updating_source")
            if self.publish_source or self.on_task_passed:
                self._report(self._activity(task.id, tr("Atualizando a fonte de tarefas", "Updating the task source")))
            if self.publish_source:
                self.publish_source(task, publication)
            elif self.on_task_passed:
                self.on_task_passed(task)
            record("cleaning", result=asdict(result))
            self._report(self._activity(task.id, tr("Removendo a worktree concluída", "Removing the completed worktree")))
            git(repo, "worktree", "remove", str(worktree))
            git(repo, "branch", "-d", task_branch)
        except KeyboardInterrupt:
            interrupted = self._interrupted_task(task, result.attempts)
            transition = state["transition"]
            record(transition, reason=interrupted.diagnosis)
            action = (
                f"Execute evoharness run --resume {execution_id} para concluir a publicação."
                if transition in {"integrating", "updating_source", "cleaning"}
                else tr("Inspecione a árvore da tarefa preservada.", "Inspect the preserved task worktree.")
            )
            publish_status(tr("Interrompida", "Interrupted"), interrupted.diagnosis, action, str(journal))
            return interrupted
        except OriginalCheckoutChanged as error:
            return checkout_blocked(error, result)
        except (ValueError, RuntimeError, OSError) as error:
            return blocked(result, str(error))

        record("completed")
        publish_status(
            tr("Concluída", "Completed"), tr(f"Commit {candidate} integrado.", f"Integrated commit {candidate}."),
            tr("Nenhuma", "None"), str(journal),
        )
        return result


def resume_execution(
    repo: Path, execution_id: str, *, validation_timeout: int | None = None,
    continue_implementation: bool = False,
) -> int:
    """Retoma uma validação, publicação verificada ou rollback iniciado."""

    if not re.fullmatch(r"[0-9a-f]{32}", execution_id):
        raise ValueError(tr("Informe o identificador de 32 caracteres do registro de execução.", "Provide the 32-character execution record ID."))
    journal = repo / ".harness" / "state" / f"{execution_id}.json"
    if journal.resolve() != journal:
        raise ValueError(tr("O registro deve estar dentro de .harness/state.", "The execution record must be inside .harness/state."))
    state = json.loads(journal.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or type(state.get("schema_version")) is not int
            or state["schema_version"] != 1 or not isinstance(state.get("transition"), str)
            or (state["transition"] == "partial" and
                any(not isinstance(state.get(key), dict) for key in ("config", "task")))):
        raise ValueError(tr("Versão do registro de execução incompatível.", "Incompatible execution record version."))
    budget_resume = (
        state["transition"] == "partial" and state.get("reason") == "ACTIVE_LIMIT"
        and state.get("phase") == "implementation" and state.get("attempts")
        and state["attempts"][-1].get("stage_failed") in {"acceptance", "verify_suite"}
        and state.get("task", {}).get("auto_acceptance")
    )
    if continue_implementation or budget_resume:
        if state["transition"] not in {"blocked", "partial", "interrupted"} or state.get("phase") != "implementation":
            raise ValueError("O registro não contém uma implementação por critério que possa continuar.")
        return _resume_partial(
            repo, execution_id, state, validation_timeout=validation_timeout, continue_implementation=True,
        )
    if state["transition"] == "completed":
        return 0
    if state["transition"] == "interrupted":
        phase = state.get("phase", "?")
        raise ValueError(tr(
            f"A execução parou em {phase}. Confira a árvore preservada e o último teste no diário {journal} antes de iniciar outra rodada.",
            f"Run stopped in {phase}. Inspect the preserved tree and last test in {journal} before starting another round.",
        ))
    if state["transition"] == "partial":
        return _resume_partial(repo, execution_id, state, validation_timeout=validation_timeout)
    if state["transition"] == "restoring_step":
        worktree = repo / ".harness" / "worktrees" / execution_id
        branch = f"evoharness/{execution_id}"
        source_paths = state["task"]["protected_files"]
        source = Path(source_paths[0]).relative_to(repo).as_posix() if source_paths else ""
        if original_state(repo, source=source) != (state["original_branch"], state["base"]):
            raise ValueError("A branch original mudou antes da conclusão do rollback.")
        if git(worktree, "symbolic-ref", "--short", "HEAD").strip() != branch:
            raise ValueError("A branch da tarefa mudou antes da conclusão do rollback.")
        if git(worktree, "rev-parse", "HEAD").strip() != state["base"]:
            raise ValueError("O commit da tarefa mudou antes da conclusão do rollback.")
        verifier = Verifier(worktree)
        checkpoint = state["checkpoint"]
        changed_tree = state["attempts"][-1]["tree"]
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", checkpoint):
            raise ValueError("O checkpoint do passo não é válido.")
        if verifier.snapshot_tree() not in {checkpoint, changed_tree}:
            raise ValueError("A worktree divergiu do estado registrado para rollback.")
        verifier.restore_tree(checkpoint)
        state.update(transition="partial", blocked=False)
        write_snapshot(journal, json.dumps(state, ensure_ascii=False, indent=2))
        run_log(execution_status(
            tr("Parcial", "Partial"), tr("Rollback do passo recuperado.", "Step rollback recovered."),
            f"{state['original_branch']}; {branch}; {worktree}", str(journal),
            tr("Revise o checkpoint preservado.", "Review the preserved checkpoint."),
        ))
        return 1
    if state["transition"] not in {"integrating", "updating_source", "cleaning"}:
        raise ValueError(tr(f"A execução parou em {state['transition']}. Inspecione a worktree registrada em {journal}.", f"The run stopped in {state['transition']}. Inspect the worktree recorded in {journal}."))
    base, candidate = state["base"], state["candidate"]
    if not all(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", item) for item in (base, candidate)):
        raise ValueError(tr("O registro contém referências Git inválidas.", "The execution record contains invalid Git references."))
    worktree = repo / ".harness" / "worktrees" / execution_id
    branch = f"evoharness/{execution_id}"
    publication = state["publication"]
    progress = SpecKitProgress(repo, Path(publication["path"])) if publication else None
    source = progress.checklist.relative_to(repo).as_posix() if progress else ""
    actual_branch, head = original_state(repo, source=source)
    if actual_branch != state["original_branch"] or head not in {base, candidate}:
        raise ValueError("A branch original divergiu do registro de integração.")
    if head != candidate:
        if progress and progress.publication(state["task"]["id"]) != publication:
            raise ValueError("O checklist divergiu do registro de integração.")
        if git(repo, "rev-parse", f"refs/heads/{branch}").strip() != candidate:
            raise ValueError("A branch da tarefa divergiu do candidato validado.")
        git(repo, "merge", "--ff-only", candidate)
    _verify_checkout(repo, state.get("checkout_hashes"))
    if progress:
        progress.recover_publication(state["task"]["id"], publication)
    if worktree.exists():
        git(repo, "worktree", "remove", str(worktree))
    if git(repo, "branch", "--list", branch).strip():
        git(repo, "branch", "-d", branch)
    if "validated_diagnosis" in state and state.get("blocked"):
        state["result"].update(status="PASSED", diagnosis=state["validated_diagnosis"])
        state.pop("reason", None)
    state.update(transition="completed", blocked=False)
    write_snapshot(journal, json.dumps(state, ensure_ascii=False, indent=2))
    run_log(execution_status(
        tr("Concluída", "Completed"), tr(f"Commit {candidate} integrado.", f"Integrated commit {candidate}."),
        actual_branch, str(journal), tr("Nenhuma", "None"),
    ))
    return 0


def _resume_partial(
    repo: Path, execution_id: str, state: dict, *, validation_timeout: int | None = None,
    continue_implementation: bool = False,
) -> int:

    for key in ("task", "config"):
        saved = json.dumps(state[key], sort_keys=True).encode()
        if sha256(saved).hexdigest() != state.get(f"{key}_sha256"):
            raise ValueError(f"O campo {key} foi redigido ou alterado. A retomada precisa do contrato original.")
    details = dict(state["task"])
    details["origin"] = SourceReference(**details["origin"]) if details["origin"] else None
    details["criteria"] = [
        AcceptanceCriterion(**{
            **criterion, "origin": SourceReference(**criterion["origin"]) if criterion["origin"] else None,
        })
        for criterion in details["criteria"]
    ]
    task = Task(**details)
    config_values = dict(state["config"])
    legacy_agent_restart = config_values.pop("agent_restart_once", False)
    config_values.setdefault("agent_restart", legacy_agent_restart)
    config = RunConfig(**config_values)
    paused = state.get("reason") == "ACTIVE_LIMIT"
    if paused:
        state = {**state, "budget_start": len(state.get("attempts", [])), "reason": ""}
    pending_plan = (paused and not state.get("plan_sha256") and not state.get("decomposition")
                    and all(a.get("phase") == "planning" and not a.get("passed")
                            for a in state.get("attempts", [])))
    if config.decompose and not pending_plan:
        plan = state.get("decomposition")
        if sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest() != state.get("plan_sha256"):
            raise ValueError("O plano de execução divergiu do registro original.")
        task.criteria = planned_criteria(task, plan)
        if task.criteria:
            task.auto_acceptance = True
    if validation_timeout is not None:
        if validation_timeout <= 0:
            raise ValueError(tr("O timeout de validação deve ser positivo.", "The validation timeout must be positive."))
        config = replace(config, validation_timeout_sec=validation_timeout)
    options = {}
    if sys.stdin.isatty():
        options["review"] = lambda question: input(f"{question}\nAprovar? [s/N] ").strip().lower() == "s"
    elif any(criterion.human_review for criterion in task.criteria):
        raise ValueError("A tarefa retomada exige um terminal interativo para revisão humana.")
    publication = state["input_publication"]
    source = ""
    if publication:
        progress = SpecKitProgress(repo, Path(publication["path"]))
        source = progress.checklist.relative_to(repo).as_posix()
        if progress.publication(task.id) != publication:
            raise ValueError("A fonte do Spec Kit divergiu do contrato registrado.")
        options["prepare_source"] = lambda current: progress.publication(current.id)
        options["publish_source"] = lambda current, prepared: progress.recover_publication(current.id, prepared)
    elif state["source_sha256"]:
        if sha256(Path(task.origin.path).read_bytes()).hexdigest() != state["source_sha256"]:
            raise ValueError("A fonte da tarefa divergiu do contrato registrado.")
    if original_state(repo, source=source) != (state["original_branch"], state["base"]):
        raise ValueError("A branch original divergiu do contrato registrado.")
    worktree = repo / ".harness" / "worktrees" / execution_id
    if worktree.resolve() != worktree or git(worktree, "rev-parse", "HEAD").strip() != state["base"]:
        raise ValueError("A worktree da tarefa divergiu do checkpoint registrado.")
    if git(worktree, "symbolic-ref", "--short", "HEAD").strip() != f"evoharness/{execution_id}":
        raise ValueError("A branch da tarefa divergiu do checkpoint registrado.")
    checkpoint = state["checkpoint"]
    last = (state.get("attempts") or [{}])[-1]
    retry_review = (
        state.get("phase") == "test_first" and last.get("phase") == "revalidation"
        and last.get("acceptance_review") and last.get("stage_failed") == "agent_scope"
        and last.get("tree") == checkpoint
    )
    if continue_implementation or retry_review:
        current = state.get("attempts", [])[-1:]
        current_id = current[0].get("task_id") if current else None
        candidates = [
            attempt for attempt in state["attempts"]
            if attempt.get("task_id") == current_id and attempt.get("phase") == "implementation"
            and attempt.get("stage_failed") in {"acceptance", "verify_suite"} and attempt.get("tree")
        ] if current_id else []
        if (
            not config.isolated or not task.auto_acceptance or not task.criteria
            or (not config.decompose and (task.acceptance_cmd or task.source_format != "speckit")) or not candidates
        ):
            raise ValueError("Falta uma candidata com falha de validação registrada para continuar a implementação.")
        if retry_review and candidates[-1]["tree"] != checkpoint:
            raise ValueError("O teste recusado não corresponde à implementação preservada.")
        checkpoint = candidates[-1].get("restored_tree") or candidates[-1]["tree"]
        if not any(
            a.get("tree") == checkpoint and a.get("task_id") == current_id
            and a.get("stage_failed") in {"acceptance", "verify_suite"}
            and (a.get("phase") == "implementation" or
                 (a.get("phase") == "revalidation" and a.get("acceptance_review")))
            for a in state["attempts"]
        ):
            raise ValueError("Falta a evidência da candidata restaurada.")
        history = [
            AttemptRecord(**{
                **attempt, "criteria_results": [CriterionEvidence(**item) for item in attempt.get("criteria_results", [])],
            })
            for attempt in state["attempts"]
        ]
        options["implementation_history"] = history
        state = {**state, "validation_pending": False, "budget_start": len(history), "reason": ""}
    if Verifier(worktree).snapshot_tree() != checkpoint:
        raise ValueError("Os arquivos da tarefa divergiram do checkpoint registrado.")
    loop = IsolatedLoop(
        repo, config, source=source, recovered=(execution_id, state), progress=run_log, budget_pause=paused, **options,
    )
    results = loop.run_all([replace(task, dependencies=[])], stop_on_failure=True)
    if results[0].status == "INTERRUPTED":
        run_log(tr("Execução interrompida. Diário em ", "Execution interrupted. Journal at ") + str(repo / ".harness/state" / f"{execution_id}.json"))
        return 130
    return 0 if results[0].status == "PASSED" else 1
