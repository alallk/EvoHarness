"""Execução de tarefas em worktrees Git e integração por fast-forward."""

import json
import re
import subprocess
import sys
from dataclasses import asdict, replace
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from getpass import getuser
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from adapters.protected_paths import PROTECTED_DIRECTORIES
from adapters.verifier import Verifier
from core.harness_files import write_snapshot
from core.loop import OrchestratorLoop
from core.models import AcceptanceCriterion, CriterionEvidence, RunConfig, SourceReference, Task, TaskResult
from core.redaction import redact, redact_fields


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"Falha em git {args[0]}.")
    return result.stdout


class DirtyWorktreeError(ValueError):
    def __init__(self, branch: str, changes: list[str]):
        super().__init__("A árvore de trabalho do Git está suja (há alterações locais).")
        self.branch = branch
        self.changes = changes


def original_state(repo: Path, *, source: str = "") -> tuple[str, str]:
    root = Path(git(repo, "rev-parse", "--show-toplevel").strip()).resolve()
    if root != repo.resolve():
        raise ValueError("A execução isolada exige a raiz do repositório Git.")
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
    candidates = sorted(
        (path for path in journal.parent.glob("*.json") if path != journal and not path.is_symlink()),
        key=lambda path: (path.stat().st_mtime_ns, path.name), reverse=True,
    )
    identity = ("task_sha256", "original_branch", "base", "source_sha256", "input_publication")
    for path in candidates:
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(previous, dict) or previous.get("schema_version") != 1:
            continue
        if any(previous.get(key) != current[key] for key in identity):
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
                        "A criação do aceite anterior atingiu o timeout do agente sem deixar uma asserção reconhecida. "
                        "Priorize um cenário mínimo que execute e falhe numa asserção do requisito."
                    )
                feedback[key] = (
                    f"Evidência da rodada isolada anterior ({path.stem}). "
                    "A nova worktree começa no commit base. O diff anterior não foi reaplicado. "
                    "Use o diagnóstico para corrigir a causa antes de repetir a tentativa.\n"
                    f"{redact(error).strip()[:1600]}"
                )
        if seen:
            return feedback
    return {}


class IsolatedLoop(OrchestratorLoop):
    def __init__(
        self, repo: Path, config: RunConfig, *, prepare_source=None, publish_source=None, review=None,
        source: str = "", recovered: tuple[str, dict] | None = None, **kwargs,
    ):
        super().__init__(repo, config, **kwargs)
        self.prepare_source = prepare_source
        self.publish_source = publish_source
        self.review = review
        self.original_branch, self.expected_head = original_state(repo, source=source)
        self.recovered = recovered

    def execute_task(self, task: Task) -> TaskResult:
        repo = self.repo_path
        # Checkboxes atualizados pelo próprio lote podem sujar apenas sua fonte.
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
                raise ValueError(f"Diretório de execução fora de .harness: {directory}")
        journal.parent.mkdir(parents=True, exist_ok=True)
        worktree.parent.mkdir(parents=True, exist_ok=True)
        task_source = Path(task.origin.path) if task.origin and not self.prepare_source else None
        source_digest = sha256(task_source.read_bytes()).hexdigest() if task_source and task_source.is_file() else ""
        state = self.recovered[1] if self.recovered else {
            "schema_version": 1, "policy_version": 1, "prompt_version": 1,
            "task": asdict(task), "original_branch": branch, "base": base,
            "task_branch": task_branch, "worktree": str(worktree), "source_sha256": source_digest,
            "config": asdict(self.config),
            "input_publication": self.prepare_source(task) if self.prepare_source else None,
        }
        if not self.recovered:
            state["config_sha256"] = sha256(json.dumps(state["config"], sort_keys=True).encode()).hexdigest()
            state["task_sha256"] = sha256(json.dumps(state["task"], sort_keys=True).encode()).hexdigest()
        previous_feedback = {} if self.recovered else _previous_attempt_feedback(journal, state)

        def record(transition: str, **fields) -> None:
            attempt = fields.pop("attempt", None)
            if attempt is not None:
                state.setdefault("attempts", []).append(asdict(attempt))
            state.update(fields, transition=transition)
            persisted = {**state, "task": redact_fields(state["task"]), "config": redact_fields(state["config"])}
            for key in ("result", "reason", "attempts", "decisions", "question"):
                if key in persisted:
                    persisted[key] = redact_fields(persisted[key])
            write_snapshot(journal, json.dumps(persisted, ensure_ascii=False, indent=2))

        def publish_status(status: str, reason: str, action: str, evidence: str) -> None:
            self._report(redact(
                f"Estado: {status}\nCausa / Resumo: {reason}\n"
                f"Branch / Arquivos: {branch}; tarefa {task_branch}; {worktree}\n"
                f"Evidências / Pendências: {evidence}\nPróxima ação: {action}"
            ))

        def blocked(result: TaskResult, reason: str) -> TaskResult:
            record(state["transition"], blocked=True, reason=reason, result=asdict(result))
            publish_status("Bloqueada", reason, "Inspecione a árvore da tarefa preservada.", str(journal))
            return replace(result, status="BLOCKED", diagnosis=reason)

        if not self.recovered:
            record("creating_worktree")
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
            max_agent_restarts=max(0, self.config.max_agent_restarts - used_agent_restarts),
        )
        used_internal_tasks = sum(
            attempt.get("stage_failed") == "internal_task_requested" for attempt in state.get("attempts", [])
        )
        worker = OrchestratorLoop(
            worktree, worker_config, progress=self.progress, on_state=record,
            used_internal_tasks=used_internal_tasks, previous_feedback=previous_feedback,
        )
        worker.learning = self.learning
        tracked = git(worktree, "ls-files", "-z").split("\0")[:-1]
        record(
            "planning",
            inventory={"tracked_files": len(tracked), "context_files": task.context_files},
            execution_plan=[{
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
                    publish_status("Pausada", "Comando ausente da allowlist.", "Aprove ou recuse o comando.", command)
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
            else:
                result = worker.execute_task(isolated_task)
        except KeyboardInterrupt:
            result = self._interrupted_task(task)
        except (OSError, ValueError, RuntimeError) as error:
            return blocked(TaskResult(task.id, task.title, "BLOCKED", contract=task), str(error))
        if result.status == "INTERRUPTED":
            result = replace(result, contract=task)
            record("interrupted", reason=result.diagnosis, result=asdict(result))
            publish_status("Interrompida", result.diagnosis, "Inspecione a árvore da tarefa preservada.", str(journal))
            return result
        record("validating", result=asdict(result))
        if result.status != "PASSED":
            reason = result.diagnosis or "As verificações da tarefa ficaram pendentes."
            if git(worktree, "status", "--porcelain"):
                result = replace(result, status="PARTIAL", diagnosis=reason)
                pending = reason == "VALIDATION_TIMEOUT"
                record("partial", reason=reason, result=asdict(result),
                       checkpoint=worker.verifier.snapshot_tree(), validation_pending=pending)
                action = f"Repita o aceite com evoharness run --resume {execution_id}." if pending else (
                    "Inspecione o trabalho preservado."
                )
                publish_status("Parcial", reason, action, str(journal))
                return result
            record("discarding_empty_worktree", reason=reason)
            git(repo, "worktree", "remove", str(worktree))
            git(repo, "branch", "-d", task_branch)
            record("blocked", reason=reason)
            publish_status("Bloqueada", reason, "Resolva a pendência registrada e execute novamente.", str(journal))
            return replace(result, status="BLOCKED", diagnosis=reason)

        try:
            if git(worktree, "rev-parse", "HEAD").strip() != base:
                raise ValueError("O agente alterou o commit base da tarefa.")
            expected_tree = worker.verifier.snapshot_tree()
            paths = sorted(worker.verifier.changed_paths(base, expected_tree))
            if any(
                any(part.casefold() in (*PROTECTED_DIRECTORIES, ".harness") for part in Path(path).parts)
                for path in paths
            ):
                raise ValueError("O diff altera documentos ou estado reservado.")
            if task.allowed_paths:
                outside = [
                    path for path in paths
                    if not any(fnmatchcase(path, pattern) for pattern in task.allowed_paths)
                ]
                if outside:
                    raise ValueError(f"Arquivos fora do escopo autorizado: {', '.join(outside)}.")
            verification = worker._run_validation_stages(isolated_task)
            unchanged = worker.verifier.snapshot_tree() == expected_tree
            if unchanged and verification.timed_out:
                result = replace(result, status="PARTIAL", diagnosis="VALIDATION_TIMEOUT",
                                 criteria_results=verification.criteria)
                record("partial", reason=verification.error, result=asdict(result),
                       checkpoint=expected_tree, validation_pending=True)
                publish_status("Parcial", verification.error,
                               f"Repita o aceite com evoharness run --resume {execution_id}.", str(journal))
                return result
            if unchanged and validation_only and not verification.passed:
                result = replace(result, status="PARTIAL", diagnosis="VALIDATION_FAILED",
                                 criteria_results=verification.criteria)
                record("partial", reason=verification.error, result=asdict(result),
                       checkpoint=expected_tree, validation_pending=False)
                publish_status("Parcial", verification.error, "Revise a falha antes de retomar a implementação.", str(journal))
                return result
            if not verification.passed or not unchanged:
                raise ValueError(verification.error or "A validação modificou a árvore candidata.")
            for criterion in isolated_task.criteria:
                if not criterion.human_review:
                    continue
                question = f"[{criterion.id}] {criterion.description}"
                record("awaiting_review", tree=expected_tree, question=question)
                publish_status("Pausada", question, "Revise a árvore candidata e registre a decisão.", expected_tree)
                accepted = self.review(redact(question)) if self.review else False
                decision = {
                    "criterion": criterion.id, "question": question, "accepted": accepted,
                    "responsible": getuser(), "tree": expected_tree, "at": datetime.now(timezone.utc).isoformat(),
                }
                state.setdefault("decisions", []).append(decision)
                record("reviewed")
                if not accepted and criterion.required:
                    raise ValueError(f"Revisão humana não aprovada para {criterion.id}.")
                verification.criteria = [
                    CriterionEvidence(
                        evidence.criterion_id, "PASSED" if accepted else "FAILED",
                        output=f"Decisão humana registrada em {journal}.",
                    ) if evidence.criterion_id == criterion.id else evidence
                    for evidence in verification.criteria
                ]
            if worker.verifier.snapshot_tree() != expected_tree:
                raise ValueError("A árvore candidata mudou durante a revisão.")
            if paths:
                record("committing", files=paths)
                git(worktree, "commit", "-m", f"feat(harness): [{task.id}] {task.title}")
                if git(worktree, "rev-parse", "HEAD^{tree}").strip() != expected_tree:
                    raise ValueError("O commit divergiu da árvore verificada.")
            candidate = git(worktree, "rev-parse", "HEAD").strip()
            source = Path(task.protected_files[0]).relative_to(repo).as_posix() if self.prepare_source else ""
            actual_branch, original_head = original_state(repo, source=source)
            if actual_branch != branch:
                raise ValueError("A branch original mudou durante a execução.")
            if original_head != base:
                raise ValueError("O commit da branch original mudou durante a execução.")
            publication = self.prepare_source(task) if self.prepare_source else None
            if source_digest and (
                not task_source.is_file() or sha256(task_source.read_bytes()).hexdigest() != source_digest
            ):
                raise ValueError("A fonte da tarefa mudou durante a execução.")
            record("integrating", candidate=candidate, files=paths, publication=publication)
            if candidate != base:
                git(repo, "merge", "--ff-only", candidate)
            self.expected_head = candidate
            record("updating_source")
            if self.publish_source:
                self.publish_source(task, publication)
            elif self.on_task_passed:
                self.on_task_passed(task)
            result = replace(
                result, criteria_results=verification.criteria,
                contract=replace(task, criteria=isolated_task.criteria, acceptance_cmd=isolated_task.acceptance_cmd),
            )
            record("cleaning", result=asdict(result))
            git(repo, "worktree", "remove", str(worktree))
            git(repo, "branch", "-d", task_branch)
        except KeyboardInterrupt:
            interrupted = self._interrupted_task(task, result.attempts)
            transition = state["transition"]
            record(transition, reason=interrupted.diagnosis)
            action = (
                f"Execute evoharness run --resume {execution_id} para concluir a publicação."
                if transition in {"integrating", "updating_source", "cleaning"}
                else "Inspecione a árvore da tarefa preservada."
            )
            publish_status("Interrompida", interrupted.diagnosis, action, str(journal))
            return interrupted
        except (ValueError, RuntimeError) as error:
            return blocked(result, str(error))

        record("completed")
        publish_status("Concluída", f"Commit {candidate} integrado.", "Nenhuma", str(journal))
        return result


def resume_execution(repo: Path, execution_id: str, *, validation_timeout: int | None = None) -> int:
    """Retoma uma validação, publicação verificada ou rollback iniciado."""
    from adapters.speckit_batch import SpecKitProgress

    if not re.fullmatch(r"[0-9a-f]{32}", execution_id):
        raise ValueError("Informe o identificador de 32 caracteres do registro de execução.")
    journal = repo / ".harness" / "state" / f"{execution_id}.json"
    if journal.resolve() != journal:
        raise ValueError("O registro deve estar dentro de .harness/state.")
    state = json.loads(journal.read_text(encoding="utf-8"))
    if state["schema_version"] != 1:
        raise ValueError("Versão do registro de execução incompatível.")
    if state["transition"] == "completed":
        return 0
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
        print(
            f"Estado: Parcial\nCausa / Resumo: Rollback do passo recuperado.\n"
            f"Branch / Arquivos: {state['original_branch']}; tarefa {branch}; {worktree}\n"
            f"Evidências / Pendências: {journal}\nPróxima ação: Revise o checkpoint preservado."
        )
        return 1
    if state["transition"] not in {"integrating", "updating_source", "cleaning"}:
        raise ValueError(f"A execução parou em {state['transition']}. Inspecione a worktree registrada em {journal}.")
    base, candidate = state["base"], state["candidate"]
    if not all(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", item) for item in (base, candidate)):
        raise ValueError("O registro contém referências Git inválidas.")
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
    if progress:
        progress.recover_publication(state["task"]["id"], publication)
    if worktree.exists():
        git(repo, "worktree", "remove", str(worktree))
    if git(repo, "branch", "--list", branch).strip():
        git(repo, "branch", "-d", branch)
    state.update(transition="completed", blocked=False)
    write_snapshot(journal, json.dumps(state, ensure_ascii=False, indent=2))
    print(
        f"Estado: Concluída\nCausa / Resumo: Commit {candidate} integrado.\n"
        f"Branch / Arquivos: {actual_branch}\nEvidências / Pendências: {journal}\nPróxima ação: Nenhuma"
    )
    return 0


def _resume_partial(
    repo: Path, execution_id: str, state: dict, *, validation_timeout: int | None = None,
) -> int:
    from adapters.speckit_batch import SpecKitProgress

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
    if validation_timeout is not None:
        if validation_timeout <= 0:
            raise ValueError("O timeout de validação deve ser positivo.")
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
    if Verifier(worktree).snapshot_tree() != state["checkpoint"]:
        raise ValueError("Os arquivos da tarefa divergiram do checkpoint registrado.")
    loop = IsolatedLoop(
        repo, config, source=source, recovered=(execution_id, state), progress=print, **options,
    )
    results = loop.run_all([replace(task, dependencies=[])], stop_on_failure=True)
    if results[0].status == "INTERRUPTED":
        print(f"[EvoHarness] Execução interrompida pelo usuário. Registro: {journal}")
        return 130
    return 0 if results[0].status == "PASSED" else 1
