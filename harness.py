"""
<summary>
Ponto de entrada CLI unificado do EvoHarness.
Expõe os subcomandos 'init', 'run' e 'audit', mesclando configurações padrão
com .harness/config.yaml do repositório alvo e parâmetros explícitos de linha de comando.
</summary>
"""

import argparse
import json
import os
import re
import signal
import sys
from io import TextIOWrapper
from pathlib import Path
from threading import current_thread, main_thread
from typing import Any
from uuid import UUID
import yaml
from statistics import mean

from adapters.runner import AgentRunner
from adapters.sandbox import sandbox_launcher
from adapters.source import from_cli, from_yaml, resolve_speckit_tasks, speckit_tasks_file
from adapters.speckit_batch import SpecKitProgress, plan_speckit_batch
from core.terminal import run_log
from core.auditor import HarnessAuditor
from core.benchmark import evaluate_benchmark
from core.config_schema import CONFIG_SCHEMA_VERSION, SCHEMA_KEY, validate_config_schema
from core.harness_files import cleanup_candidates, project_run_lock
from core.installer import HARNESS_DIR, init_repository, sync_project_version
from core.isolated import DirtyWorktreeError, IsolatedLoop, original_state, resume_execution
from core.locale import agent_languages, DEFAULT_LOCALE, execution_status, select_locale, tr, user_locale
from core.learning import RULES, ProjectLearning, compare_runs
from core.loop import OrchestratorLoop
from core.models import RunConfig
from core.redaction import redact
from core.telemetry import TelemetryStore
from core.validation_defaults import detect_verify_suite


def _load_repo_config(repo: Path, config_path: Path | None = None) -> dict[str, Any]:
    """
    <summary>
    Carrega .harness/config.yaml do repositório alvo caso exista.
    </summary>
    <param name="repo">Diretório raiz do repositório alvo.</param>
    <returns>Dicionário com as configurações carregadas ou vazio se o arquivo não existir.</returns>
    """
    cfg_path = config_path if config_path is not None else repo / HARNESS_DIR / "config.yaml"
    if not cfg_path.exists():
        return {}
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return {}
    validate_config_schema(raw)
    return raw


def _use_repo_locale_if_available(repo: Path) -> None:
    """Apply presentation settings without making optional configuration a prerequisite."""
    try:
        user_locale.set(select_locale(_load_repo_config(repo).get("locale", DEFAULT_LOCALE)))
    except (OSError, ValueError, yaml.YAMLError):
        pass


def _isolated_requested(args: argparse.Namespace, config: dict) -> bool:
    profile = args.execution_profile or config.get("execution_profile", "host")
    isolated = args.isolated if args.isolated is not None else config.get("isolated", False)
    non_interactive = args.non_interactive if args.non_interactive is not None else config.get("non_interactive", False)
    return isolated or non_interactive or profile == "sandbox"


def _resolve_run_options(args: argparse.Namespace, config: dict) -> argparse.Namespace:
    defaults = {
        "batch_policy": config.get("batch_policy"),
        "context": config.get("context_files", []),
        "non_interactive": config.get("non_interactive", False),
        "reuse_candidate": config.get("reuse_candidate", True),
        "decompose": config.get("decompose", True),
        "tdd": config.get("tdd"),
        "verify": config.get("verify", ""),
    }
    if args.speckit is not None:
        defaults.update(batch_size=config.get("batch_size"), plan_only=config.get("plan_only", False))
    options = vars(args).copy()
    options.update((key, value) for key, value in defaults.items() if options[key] is None)
    if options["batch_policy"] not in (None, "fail-fast", "skip-dependents"):
        raise ValueError(tr("batch_policy deve ser fail-fast ou skip-dependents.", "batch_policy must be fail-fast or skip-dependents."))
    if options["batch_size"] is not None and type(options["batch_size"]) is not int:
        raise ValueError(tr("batch_size deve ser um número inteiro.", "batch_size must be an integer."))
    return argparse.Namespace(**options)


def _build_run_config(args: argparse.Namespace, repo: Path, file_cfg: dict | None = None) -> RunConfig:
    """
    <summary>
    Constrói o objeto RunConfig combinando valores padrão, .harness/config.yaml e flags CLI.
    </summary>
    <param name="args">Argumentos parseados da linha de comando.</param>
    <param name="repo">Diretório raiz do repositório alvo.</param>
    <returns>Instância validada de RunConfig.</returns>
    """
    if file_cfg is None:
        file_cfg = _load_repo_config(repo, args.config)

    agent_cmd = args.agent_cmd if args.agent_cmd is not None else file_cfg.get("agent_cmd")
    if not agent_cmd:
        raise ValueError(
            "Nenhum 'agent_cmd' definido. Informe --agent-cmd ou configure .harness/config.yaml."
        )
    test_agent_cmd = file_cfg.get("test_agent_cmd")
    if test_agent_cmd is not None and (not isinstance(test_agent_cmd, str) or not test_agent_cmd.strip()):
        raise ValueError("test_agent_cmd deve ser um comando não vazio ou null.")
    planning_agent_cmd = file_cfg.get("planning_agent_cmd")
    if planning_agent_cmd is not None and (not isinstance(planning_agent_cmd, str) or not planning_agent_cmd.strip()):
        raise ValueError("planning_agent_cmd deve ser um comando não vazio ou null.")

    fast_check = args.fast_check if args.fast_check is not None else file_cfg.get("fast_check", "")
    verify_suite = args.verify_suite if args.verify_suite is not None else file_cfg.get("verify_suite", "")
    verify = args.verify if args.verify is not None else file_cfg.get("verify", "")
    max_retries = _retry_limit(args.max_retries, file_cfg.get("max_retries"), RunConfig.max_retries)
    max_restarts = _retry_limit(args.max_restarts, file_cfg.get("max_restarts"), RunConfig.max_restarts)
    max_context_chars = (
        args.max_context_chars
        if args.max_context_chars is not None
        else int(file_cfg.get("max_context_chars", 16000))
    )
    max_log_lines = args.max_log_lines if args.max_log_lines is not None else int(file_cfg.get("max_log_lines", 120))
    max_envelope_text_chars = file_cfg.get("max_envelope_text_chars", RunConfig.max_envelope_text_chars)
    if type(max_envelope_text_chars) is not int or max_envelope_text_chars < 1:
        raise ValueError(tr("max_envelope_text_chars deve ser um inteiro positivo.", "max_envelope_text_chars must be a positive integer."))
    delay = getattr(args, "task_delay", None)
    if delay is None:
        delay = file_cfg.get("task_delay_sec", 30)
    if type(delay) is not int or not 0 <= delay <= 999999:
        raise ValueError("task_delay_sec / --task-delay exige um inteiro de 0 a 999999.")
    active_limit = getattr(args, "active_limit", None)
    if active_limit is not None and not 1 <= active_limit <= 999999:
        raise ValueError("--active-limit exige de 1 a 999999 segundos.")
    timeout_sec = args.timeout if args.timeout is not None else int(file_cfg.get("timeout_sec", 180))
    extra_timeout = args.extend_timeout if args.extend_timeout is not None else file_cfg.get("extend_timeout_sec", 0)
    if type(extra_timeout) is not int or extra_timeout < 0:
        raise ValueError(tr("--extend-timeout e extend_timeout_sec exigem um número inteiro de segundos maior ou igual a zero.", "--extend-timeout and extend_timeout_sec require a non-negative integer number of seconds."))
    timeout_sec += extra_timeout
    validation_timeout = args.validation_timeout
    if validation_timeout is None:
        validation_timeout = file_cfg.get("validation_timeout_sec")
    if validation_timeout is not None and (type(validation_timeout) is not int or validation_timeout <= 0):
        raise ValueError(tr("O timeout de validação deve ser um inteiro positivo em segundos.", "The validation timeout must be a positive integer number of seconds."))
    agent_restart = file_cfg.get("agent_restart", file_cfg.get("agent_restart_once", False))
    if type(agent_restart) is not bool:
        raise ValueError(tr("agent_restart deve ser true ou false.", "agent_restart must be true or false."))
    max_agent_restarts = file_cfg.get("max_agent_restarts", RunConfig.max_agent_restarts)
    if type(max_agent_restarts) is not int or max_agent_restarts < 0:
        raise ValueError(tr("max_agent_restarts deve ser um número inteiro maior ou igual a zero.", "max_agent_restarts must be a non-negative integer."))
    max_internal_tasks = file_cfg.get("max_internal_tasks", RunConfig.max_internal_tasks)
    if type(max_internal_tasks) is not int or max_internal_tasks < 0:
        raise ValueError(tr("max_internal_tasks deve ser um número inteiro maior ou igual a zero.", "max_internal_tasks must be a non-negative integer."))
    auto_commit = args.commit if args.commit is not None else bool(file_cfg.get("auto_commit", True))
    rollback_on_fail = args.rollback if args.rollback is not None else bool(file_cfg.get("rollback_on_fail", True))
    rules_files = file_cfg.get("rules_files", ["AGENTS.md", "CLAUDE.md", "constitution.md"])
    if args.rules is not None:
        rules_files = [rule.strip() for rule in args.rules.split(",") if rule.strip()]
    allowed_commands = file_cfg.get("allowed_commands", [])
    if not isinstance(allowed_commands, list) or not all(isinstance(cmd, str) for cmd in allowed_commands):
        raise ValueError(tr("allowed_commands deve ser uma lista de comandos.", "allowed_commands must be a list of commands."))
    profile = args.execution_profile or file_cfg.get("execution_profile", "host")
    if profile not in ("host", "sandbox"):
        raise ValueError(tr("execution_profile deve ser host ou sandbox.", "execution_profile must be host or sandbox."))

    from core.skill_policy import validate_policy
    calibration = getattr(args, "auto_calibration", None)
    if calibration is None:
        calibration = file_cfg.get("auto_calibration", False)
    if type(calibration) is not bool:
        raise ValueError("auto_calibration exige true ou false.")
    return RunConfig(
        auto_calibration=calibration,
        explicit_timeout=args.timeout is not None or args.extend_timeout is not None,
        skill_policy=validate_policy(file_cfg.get("skill_policy",{})),
        investigate_acceptance=args.investigate_acceptance,
        agent_language=agent_languages(file_cfg.get("agent_language", {})),
        agent_cmd=agent_cmd,
        test_agent_cmd=test_agent_cmd or "",
        planning_agent_cmd=planning_agent_cmd or "",
        fast_check=fast_check,
        verify_suite=verify_suite,
        max_retries=max_retries,
        max_restarts=max_restarts,
        keep_runs=_keep_runs(args.keep_runs, file_cfg),
        isolated=_isolated_requested(args, file_cfg),
        max_changed_files=_retry_limit(None, file_cfg.get("max_changed_files"), RunConfig.max_changed_files),
        max_changed_lines=_retry_limit(None, file_cfg.get("max_changed_lines"), RunConfig.max_changed_lines),
        max_subdivisions=_retry_limit(None, file_cfg.get("max_subdivisions"), RunConfig.max_subdivisions),
        allowed_commands=[command.strip() for command in (*allowed_commands, verify or "") if command.strip()],
        execution_profile=profile,
        sandbox_launcher=sandbox_launcher() if profile == "sandbox" else "",
        max_context_chars=max_context_chars,
        max_log_lines=max_log_lines,
        max_envelope_text_chars=max_envelope_text_chars,
        timeout_sec=timeout_sec,
        validation_timeout_sec=validation_timeout,
        task_delay_sec=delay,
        active_limit_sec=active_limit,
        agent_restart=agent_restart,
        max_agent_restarts=max_agent_restarts,
        max_internal_tasks=max_internal_tasks,
        auto_commit=auto_commit,
        rollback_on_fail=rollback_on_fail,
        rules_files=list(rules_files),
    )


def _retry_limit(cli_value: int | None, yaml_value: Any, default: int) -> int:
    if cli_value is not None:
        return cli_value
    if yaml_value is None or yaml_value == "":
        return default
    return int(yaml_value)


def _keep_runs(value: int | None, config: dict[str, Any]) -> int:
    limit = _retry_limit(value, config.get("keep_runs"), RunConfig.keep_runs)
    if limit < 0:
        raise ValueError(tr("keep_runs deve ser zero ou maior.", "keep_runs must be zero or greater."))
    return limit


def _cmd_clean(args: argparse.Namespace) -> int:
    repo = args.repo.resolve()
    if not repo.is_dir():
        raise ValueError(tr(f"Repositório não encontrado: {repo}.", f"Repository not found: {repo}."))
    config = _load_repo_config(repo)
    user_locale.set(select_locale(config.get("locale", DEFAULT_LOCALE)))
    limit = _keep_runs(args.keep_runs, config)
    paths = cleanup_candidates(repo / HARNESS_DIR, limit)
    action = tr("Removido", "Removed") if args.apply else tr("Pode remover", "Eligible for removal")
    for path in paths:
        if args.apply:
            path.unlink(missing_ok=True)
        print(f"[EvoHarness] {action} {path.relative_to(repo)}")
    if not paths:
        print(tr("[EvoHarness] Nenhum arquivo elegível para limpeza.", "[EvoHarness] No files to clean up."))
    elif not args.apply:
        print(tr("[EvoHarness] Para efetuar a limpeza, repita o comando com --apply.",
                 "[EvoHarness] Run again with --apply to remove these files."))
    return 0


def _cmd_learn(args: argparse.Namespace) -> int:
    repo = args.repo.resolve()
    if not repo.is_dir():
        raise ValueError(tr(f"Repositório não encontrado: {repo}.", f"Repository not found: {repo}."))
    _use_repo_locale_if_available(repo)
    learning = ProjectLearning(repo)
    if args.revoke is not None:
        learning.revoke(args.revoke)
        print(tr(f"[EvoHarness] Orientação desativada: {args.revoke}.", f"[EvoHarness] Guidance revoked: {args.revoke}."))
        return 0

    logs = learning.history()
    findings = learning.findings(logs)
    if args.approve is not None:
        if args.approve not in findings and args.approve not in learning.approved:
            raise ValueError(tr("A orientação exige evidências em pelo menos duas rodadas. Execute learn para revisar.", "Guidance requires evidence from at least two runs. Run learn to review it."))
        learning.approve(args.approve, findings.get(args.approve, []))
        print(tr(f"[EvoHarness] Orientação aprovada: {args.approve}.", f"[EvoHarness] Guidance approved: {args.approve}."))
        return 0

    if not findings and not learning.approved:
        print(tr("[EvoHarness] Nenhum padrão conhecido confirmado em duas rodadas.",
                 "[EvoHarness] No known pattern has been confirmed in two runs."))
        return 0
    for rule_id, rule in RULES.items():
        evidence = findings.get(rule_id, [])
        approved = learning.approved.get(rule_id)
        if not evidence and approved is None:
            continue
        state = tr("aprovada", "approved") if learning.is_approved(rule_id) else tr("proposta", "proposed")
        print(f"[EvoHarness] {rule_id} ({state}) — {tr(rule.title, rule.english_title)}")
        print(f"  {tr(rule.instruction, rule.english_instruction)}")
        for run_id, task_id, attempt in (evidence or approved["evidence"]):
            print(tr(f"  Rodada {run_id}, tarefa {task_id}, tentativa {attempt}",
                     f"  Run {run_id}, task {task_id}, attempt {attempt}"))
        if not learning.is_approved(rule_id):
            continue
        before, after = compare_runs(logs, rule_id, approved["approved_at"])
        if not before:
            print(tr("  Ainda sem execuções comparáveis com a orientação ativa.",
                     "  No comparable runs with the guidance active yet."))
            continue
        print(tr("  Comparação descritiva para as mesmas tarefas, modelos e verificações:",
                 "  Comparison for the same tasks, models, and checks:"))
        for label, results in ((tr("Antes", "Before"), before), (tr("Depois", "After"), after)):
            passed = sum(task["status"] == "PASSED" for task in results)
            calls = mean(len(task["attempts"]) for task in results)
            duration = mean(sum(attempt.get("duration_sec", 0) for attempt in task["attempts"]) for task in results)
            print(tr(f"  {label}: {passed}/{len(results)} aprovadas, {calls:.1f} chamadas e {duration:.1f}s por execução da tarefa.",
                     f"  {label}: {passed}/{len(results)} passed, {calls:.1f} calls and {duration:.1f}s per task run."))
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    """
    <summary>
    Executa o subcomando 'init' para detectar agentes e instalar a skill no repositório alvo.
    </summary>
    <param name="args">Argumentos parseados do subcomando init.</param>
    <returns>Código de saída do processo.</returns>
    """
    _use_repo_locale_if_available(args.repo)
    res = init_repository(
        repo=args.repo, agent=args.agent, force=args.force,
        verify_suite=args.verify_suite, migrate=args.migrate_config,
    )
    print(tr(f"[EvoHarness] Agentes detectados: {', '.join(res.detected_agents)}",
             f"[EvoHarness] Detected agents: {', '.join(res.detected_agents)}"))
    for skill_path in res.installed_skills:
        print(tr(f"[EvoHarness] Skill instalada em: {skill_path}", f"[EvoHarness] Skill installed at: {skill_path}"))
    config_path = res.repo / HARNESS_DIR / "config.yaml"
    if res.config_created:
        print(tr(f"[EvoHarness] Configuração criada em: {config_path}", f"[EvoHarness] Configuration created at: {config_path}"))
    elif args.migrate_config:
        action = (
            tr("Configuração migrada", "Configuration migrated")
            if res.config_migrated else tr("Configuração já atualizada", "Configuration already current")
        )
        print(f"[EvoHarness] {action}: {config_path}")
        labels = (tr("Adicionadas", "Added"), tr("Alteradas", "Changed"), tr("Removidas", "Removed"))
        for label, rows in zip(labels, res.migration_changes):
            print(f"[EvoHarness] {label}: " + (", ".join(rows) or tr("nenhuma", "none")))
    if res.verify_suite:
        print(tr(f"[EvoHarness] Validação: {res.verify_suite}", f"[EvoHarness] Validation: {res.verify_suite}"))
    if res.validation_notice:
        print(f"[EvoHarness] {res.validation_notice}", file=sys.stderr)
    if res.gitignore_updated:
        print(tr("[EvoHarness] .gitignore atualizado com '.harness/'", "[EvoHarness] Added '.harness/' to .gitignore"))
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    """
    <summary>
    Executa o subcomando 'run' orquestrando tarefas a partir de --task, --tasks-file ou --speckit.
    </summary>
    <param name="args">Argumentos parseados do subcomando run.</param>
    <returns>0 se todas as tarefas passaram, 130 se interrompida, 1 nos demais casos.</returns>
    """
    repo = args.repo.resolve()
    if not repo.exists() or not repo.is_dir():
        run_log(tr(f"[EvoHarness] Erro: repositório não encontrado: {repo}", f"[EvoHarness] Error: repository not found: {repo}"), file=sys.stderr)
        return 1

    project_config = repo / HARNESS_DIR / "config.yaml"
    config_path = args.config if args.config is not None else project_config
    file_cfg = {} if args.resume else _load_repo_config(repo, config_path)
    if args.resume:
        _use_repo_locale_if_available(repo)
    else:
        user_locale.set(select_locale(file_cfg.get("locale", DEFAULT_LOCALE)))
    if not args.resume:
        if config_path.is_file() and file_cfg.get(SCHEMA_KEY, 0) < CONFIG_SCHEMA_VERSION:
            guidance = (
                tr("Para atualizar, execute evoharness init --migrate-config no diretório do projeto.",
                   "Run evoharness init --migrate-config from the project directory to update it.")
                if config_path.resolve() == project_config
                else tr("Consulte o YAML de referência para atualizar esse arquivo alternativo.",
                        "Consult the example YAML to update this alternate file.")
            )
            run_log(
                tr(f"[EvoHarness] Esquema YAML desatualizado em {config_path}. "
                   f"Esquema disponível: {CONFIG_SCHEMA_VERSION}. {guidance}",
                   f"[EvoHarness] Outdated YAML schema in {config_path}. "
                   f"Available schema: {CONFIG_SCHEMA_VERSION}. {guidance}"),
                file=sys.stderr, flush=True,
            )
        args = _resolve_run_options(args, file_cfg)

    if (args.batch_size is not None or args.plan_only) and args.speckit is None:
        raise ValueError(tr("--batch-size e --plan-only exigem --speckit.", "--batch-size and --plan-only require --speckit."))
    if args.plan_only and args.batch_size is None:
        raise ValueError(tr("--plan-only exige --batch-size.", "--plan-only requires --batch-size."))
    if args.restore_candidate is not None and (
        args.resume or args.non_interactive or args.plan_only or not sys.stdin.isatty()
        or not re.fullmatch(r"[0-9a-f]{32}(?::[1-9][0-9]{0,5})?", args.restore_candidate)
    ):
        raise ValueError("--restore-candidate exige ID de execução e uma nova rodada interativa.")
    if args.resume and args.auto_calibration is not None:
        raise ValueError("--resume preserva a política de calibração original.")
    if args.task_delay is not None and not (args.tasks_file or args.speckit):
        raise ValueError("--task-delay exige --tasks-file ou --speckit.")
    if args.resume and args.slice_context:
        raise ValueError("--resume preserva o contexto configurado.")
    if args.resume and args.active_limit is not None:
        raise ValueError("--resume preserva o orçamento original.")
    if args.continue_implementation and not args.resume:
        raise ValueError(tr("--continue-implementation exige --resume.", "--continue-implementation requires --resume."))
    if args.plan_only:
        return _run_tasks(args, repo, file_cfg)
    from core.questions import configured
    if args.questions and not (_isolated_requested(args, file_cfg) or args.resume):
        raise ValueError("--questions exige execução isolada.")
    from core.harness_files import machine_run_lock
    with machine_run_lock(), project_run_lock(repo), configured(args.questions, args.question_run, repo, args.question_hook):
        if args.resume:
            return resume_execution(
                repo, args.resume, validation_timeout=args.validation_timeout,
                continue_implementation=args.continue_implementation,
            )
        return _run_tasks(args, repo, file_cfg)


def _run_tasks(args: argparse.Namespace, repo: Path, file_cfg: dict[str, Any]) -> int:
    use_speckit_plan = args.speckit is not None
    use_tdd = args.tdd if args.tdd is not None else use_speckit_plan
    isolated = _isolated_requested(args, file_cfg)
    if type(args.reuse_candidate) is not bool:
        raise ValueError(tr("reuse_candidate deve ser booleano.", "reuse_candidate must be a boolean."))
    if type(args.decompose) is not bool:
        raise ValueError(tr("decompose deve ser booleano.", "decompose must be a boolean."))
    if args.investigate_acceptance and not (use_speckit_plan and isolated and use_tdd):
        raise ValueError(tr(
            "--investigate-acceptance exige Spec Kit com execução isolada e TDD.",
            "--investigate-acceptance requires isolated Spec Kit execution with TDD.",
        ))
    if args.task:
        context = args.context.split(",") if isinstance(args.context, str) else args.context
        if not isinstance(context, list) or not all(isinstance(path, str) for path in context):
            raise ValueError(tr("context_files deve ser uma lista de caminhos.", "context_files must be a list of paths."))
        context_files = [path.strip() for path in context if path.strip()]
        tasks = from_cli(args.task, files=context_files, verify_cmd=args.verify or "")
    elif args.tasks_file:
        tasks_path = Path(args.tasks_file)
        if not tasks_path.is_absolute():
            tasks_path = repo / tasks_path
        tasks = from_yaml(tasks_path, strict=args.non_interactive)
        if args.verify:
            for task in tasks:
                if not task.acceptance_cmd and not task.criteria:
                    task.acceptance_cmd = args.verify
    elif args.speckit is not None:
        speckit_path = (
            speckit_tasks_file(repo / args.speckit) if args.speckit else resolve_speckit_tasks(repo)
        )
        progress = SpecKitProgress(repo, speckit_path)
        tasks = plan_speckit_batch(
            speckit_path, args.batch_size, args.verify or "",
            completed=set() if isolated else progress.completed, strict=args.non_interactive,
            infer_criteria=isolated and use_tdd,
        )
        label = tr("selecionada(s)", "selected") if args.batch_size is not None else tr("pendente(s)", "pending")
        count = tr(f"{len(tasks)} tarefa(s) {label}", f"{len(tasks)} {label} task(s)")
        display = print if args.plan_only else run_log
        display(f"[EvoHarness] Spec Kit: {speckit_path} | {count}.", flush=True)
        for task in tasks:
            display(f"  [{task.id}] {task.title}", flush=True)
            if args.plan_only:
                for criterion in task.criteria:
                    display(f"    [{criterion.id}] {criterion.description}", flush=True)
        if args.plan_only:
            return 0
        if progress.completed and not isolated:
            progress.complete(progress.completed)
        for task in tasks:
            task.protected_files = [str(speckit_path)]
    else:
        run_log("[EvoHarness] Erro: informe --task, --tasks-file ou --speckit.", file=sys.stderr)
        return 1

    if not tasks:
        run_log(tr("[EvoHarness] Nenhuma tarefa pendente encontrada.", "[EvoHarness] No pending tasks found."))
        return 0

    config = _build_run_config(args, repo, file_cfg)
    config.progressive_recovery = args.progressive_recovery
    config.related_context = args.related_context
    config.slice_context = args.slice_context
    config.prompt_format = args.prompt_format
    config.reuse_candidate = args.reuse_candidate
    if args.restore_candidate and (len(tasks) != 1 or not config.isolated or not config.reuse_candidate):
        raise ValueError("--restore-candidate exige uma tarefa isolada com reuso habilitado.")
    if config.isolated:
        if not config.auto_commit:
            raise ValueError(tr("A execução isolada exige commits para integrar a tarefa.", "Isolated runs require commits to integrate the task."))
        if "{prompt_file}" not in config.agent_cmd:
            raise ValueError(tr("A execução isolada exige {prompt_file} no comando do agente.", "Isolated runs require {prompt_file} in the agent command."))
        if config.test_agent_cmd and "{prompt_file}" not in config.test_agent_cmd:
            raise ValueError("A execução isolada exige {prompt_file} em test_agent_cmd.")
        if config.planning_agent_cmd and "{prompt_file}" not in config.planning_agent_cmd:
            raise ValueError("A execução isolada exige {prompt_file} em planning_agent_cmd.")
        if min(
            config.max_retries, config.timeout_sec, config.max_context_chars,
            config.max_changed_files, config.max_changed_lines,
        ) < 1 or config.max_subdivisions < 0:
            raise ValueError(tr("Os limites de tentativas, tempo, contexto e diff devem ser positivos.", "Attempt, time, context, and diff limits must be positive."))
        original_state(repo)
        if any(criterion.human_review for task in tasks for criterion in task.criteria):
            if args.non_interactive or not sys.stdin.isatty():
                raise ValueError(tr("Critérios de revisão humana exigem um terminal interativo.", "Human-review criteria require an interactive terminal."))
        if args.non_interactive:
            authorized = {*config.allowed_commands, config.fast_check.strip(), config.verify_suite.strip()}
            for task in tasks:
                if not task.objective.strip() or (
                    not task.criteria and not task.acceptance_cmd.strip()
                    and not use_tdd
                ):
                    raise ValueError(tr(f"{task.id}: informe objetivo e aceite executável para --non-interactive.", f"{task.id}: --non-interactive requires an objective and runnable acceptance."))
                declared = [task.acceptance_cmd, *(criterion.acceptance_cmd for criterion in task.criteria)]
                if any(command.strip() and command.strip() not in authorized for command in declared):
                    raise ValueError(tr(f"{task.id}: existe um comando de aceite fora de allowed_commands.", f"{task.id}: an acceptance command is missing from allowed_commands."))
        sync_project_version(repo, update_skills=False)
    else:
        for skill_path in sync_project_version(repo):
            run_log(tr(f"[EvoHarness] Skill atualizada: {skill_path}", f"[EvoHarness] Updated skill: {skill_path}"), flush=True)
    if use_speckit_plan:
        config.rules_files.insert(0, ".specify/memory/constitution.md")
    if use_tdd:
        config.decompose = config.isolated and args.decompose
        for task in tasks:
            task.auto_acceptance = not task.acceptance_cmd.strip() or bool(task.criteria and config.isolated)
        if args.verify_suite is None and not config.verify_suite.strip():
            config.verify_suite, _ = detect_verify_suite(repo)

    from core.calibration import decide, explanation
    history = ProjectLearning(repo).history() if config.auto_calibration and not config.explicit_timeout else []
    decide(config, tasks, history)
    if config.auto_calibration:
        for phase, evidence in config.calibration.items():
            if isinstance(evidence, dict):
                p90 = str(evidence["p90"]) + "s" if evidence["p90"] is not None else "—"
                run_log(f"[EvoHarness] {phase} | {evidence['previous']}s → {evidence['effective']}s | "
                        f"{explanation(evidence)} | n={evidence['sample']} P90={p90}")

    def complete_speckit_task(task):
        progress.complete({task.id}, allow_other_edits=config.isolated)
        run_log(tr(f"[EvoHarness] [{task.id}] marcada como concluída em {progress.checklist}.", f"[EvoHarness] [{task.id}] marked complete in {progress.checklist}."), flush=True)

    loop_class = IsolatedLoop if config.isolated else OrchestratorLoop
    loop_options = {}
    if args.restore_candidate:
        loop_options["selected_candidate"] = args.restore_candidate
    desktop_run_id = os.environ.pop("EVOHARNESS_DESKTOP_RUN_ID", "")
    if desktop_run_id:
        try:
            desktop_run_id = str(UUID(desktop_run_id))
        except ValueError:
            desktop_run_id = ""
        if desktop_run_id:
            loop_options["telemetry_store"] = TelemetryStore(repo, desktop_run_id=desktop_run_id)
    if config.isolated and not args.non_interactive and sys.stdin.isatty():
        loop_options["review"] = lambda question: input(f"{question}\nAprovar? [s/N] ").strip().lower() == "s"
    if config.isolated and use_speckit_plan:
        loop_options["prepare_source"] = lambda task: progress.publication(task.id)
        loop_options["publish_source"] = lambda task, publication: progress.recover_publication(task.id, publication)
    loop = loop_class(
        repo, config,
        progress=lambda message: run_log(f"[EvoHarness] {message}", flush=True),
        on_task_passed=complete_speckit_task if use_speckit_plan else None,
        **loop_options,
    )
    results = loop.run_all(
        tasks, stop_on_failure=use_speckit_plan or config.isolated or args.batch_policy == "fail-fast",
        skip_dependents=args.batch_policy == "skip-dependents",
    )

    from core.command_log import outcomes
    outcomes(results)
    passed = sum(1 for r in results if r.status == "PASSED")
    failed = sum(1 for r in results if r.status == "FAILED")
    blocked = sum(1 for r in results if r.status == "BLOCKED")
    partial = sum(1 for r in results if r.status == "PARTIAL")
    skipped = sum(1 for r in results if r.status == "SKIPPED")
    interrupted = sum(1 for r in results if r.status == "INTERRUPTED")
    if len(results) < len(tasks):
        run_log(tr(f"[EvoHarness] Lote interrompido. {len(tasks) - len(results)} tarefa(s) ainda não executada(s).", f"[EvoHarness] Batch interrupted. {len(tasks) - len(results)} task(s) were not run."))
    blocking = tr(f", {blocked} bloqueadas", f", {blocked} blocked") if blocked else ""
    blocking += tr(f", {partial} parciais", f", {partial} partial") if partial else ""
    blocking += tr(f", {skipped} puladas por dependências", f", {skipped} skipped due to dependencies") if skipped else ""
    if interrupted:
        run_log(tr(
            f"\n[EvoHarness] Execução interrompida pelo usuário. "
            f"{passed}/{len(tasks)} tarefas aprovadas ({failed} falhas{blocking}, {interrupted} interrompida).",
            f"\n[EvoHarness] Run interrupted by the user. "
            f"{passed}/{len(tasks)} tasks passed ({failed} failures{blocking}, {interrupted} interrupted).",
        ))
        run_log(tr(f"[EvoHarness] Registro da execução: {repo / '.harness' / 'run_log.json'}", f"[EvoHarness] Run log: {repo / '.harness' / 'run_log.json'}"))
        return 130
    run_log(tr(f"\n[EvoHarness] Concluído: {passed}/{len(results)} tarefas aprovadas ({failed} falhas{blocking}).", f"\n[EvoHarness] Complete: {passed}/{len(results)} tasks passed ({failed} failures{blocking})."))
    return 0 if passed == len(results) else 1


def _cmd_audit(args: argparse.Namespace) -> int:
    """
    <summary>
    Executa o subcomando 'audit' analisando .harness/run_log.json e gerando improvements.md.
    </summary>
    <param name="args">Argumentos parseados do subcomando audit.</param>
    <returns>Código de saída do processo.</returns>
    """
    repo = args.repo.resolve()
    _use_repo_locale_if_available(repo)
    if args.benchmark:
        baseline, candidate, chaos = (repo / name for name in args.benchmark)
        path, passed = evaluate_benchmark(repo, baseline, candidate, chaos)
        print(f"[EvoHarness] Benchmark {'aprovado' if passed else 'reprovado'}. Evidência em {path}.")
        return 0 if passed else 1
    if args.history:
        path = HarnessAuditor(repo).generate_history_report()
        print(tr(f"[EvoHarness] Relatório de auditoria salvo em: {path}", f"[EvoHarness] Audit report saved to: {path}"))
        return 0
    file_cfg = _load_repo_config(repo)
    user_locale.set(select_locale(file_cfg.get("locale", DEFAULT_LOCALE)))
    llm_cmd = args.agent_cmd
    if args.use_llm and not llm_cmd:
        llm_cmd = file_cfg.get("agent_cmd")
        if not llm_cmd:
            raise ValueError(tr("Informe --agent-cmd ou configure agent_cmd em .harness/config.yaml.", "Pass --agent-cmd or configure agent_cmd in .harness/config.yaml."))

    auditor = HarnessAuditor(repo, log_rel_path=args.run_log)
    if llm_cmd:
        timeout = args.timeout if args.timeout is not None else int(file_cfg.get("timeout_sec", 180))
        runner = AgentRunner(repo_path=repo, command_template=llm_cmd, timeout_sec=timeout)
        report_path = auditor.run_llm_audit(runner)
    else:
        report_path = auditor.generate_heuristic_report()
    print(tr(f"[EvoHarness] Relatório de auditoria salvo em: {report_path}", f"[EvoHarness] Audit report saved to: {report_path}"))
    return 0


def web_common(p):
    p.add_argument("--home", type=Path, default=Path.home() / ".evoharness-web")
    p.add_argument("--origin", help="Origem HTTPS do proxy ou HTTP local")


def web_address(parser):
    parser.add_argument(
        "--bind",
        default=argparse.SUPPRESS,
        help="IPv4 de escuta. Padrão 0.0.0.0 (todas as interfaces).",
    )
    parser.add_argument(
        "--port",
        default=argparse.SUPPRESS,
        type=int,
        help="Porta HTTP de 1 a 65535 (padrão 7443).",
    )


def web_hook(serve):
    serve.add_argument(
        "--question-hook",
        help="Notificador local adicional. Lista JSON de argumentos, evento v1 pela entrada padrão.",
    )


def web_admin(sub):
    for command in ("user", "reset-password"):
        sub.add_parser(command).add_argument("name", nargs="?")
    for name in ("grant", "revoke"):
        reg = sub.add_parser(name)
        reg.add_argument("user")
        reg.add_argument("project")
        if name == "grant":
            reg.add_argument("root", type=Path)
            reg.add_argument(
                "sources", type=Path, help="Catálogo JSON de fontes permitidas"
            )
    backup = sub.add_parser("backup")
    backup.add_argument("output", type=Path)
    retention = sub.add_parser("retention", help="Revise quanto histórico e quantas cópias de perfil manter no servidor.")
    retention.add_argument("--days", type=int, help="Dias de histórico concluído. Recomendado 90. Zero desativa a limpeza.")
    retention.add_argument("--backups", type=int, help="Cópias por perfil. Recomendado 10. Zero mantém todas.")
    retention.add_argument("--apply", metavar="REVISAO", help="Aplica somente a proposta revisada.")
    clear = sub.add_parser("reconcile")
    clear.add_argument("run")
    clear.add_argument("--confirmed-inactive", required=True, action="store_true")


def build_parser() -> argparse.ArgumentParser:
    """
    <summary>
    Constrói o parser principal da CLI do EvoHarness com os subcomandos init, run e audit.
    </summary>
    <returns>Instância configurada de ArgumentParser.</returns>
    """
    from core.release import package_version

    parser = argparse.ArgumentParser(
        prog="evoharness",
        description="EvoHarness — Orquestrador agnóstico e auto-evolutivo para engenharia de software local.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {package_version()}",
        help="Mostra a versão do EvoHarness e encerra.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser("serve", allow_abbrev=False, help="Inicia a Web em 0.0.0.0:7443.")
    web_common(serve)
    web_address(serve)
    web_hook(serve)
    serve.set_defaults(cmd="serve")
    admin = subparsers.add_parser("web", allow_abbrev=False, help="Administra contas, projetos e backups locais.")
    admin.add_argument("--home", type=Path, default=Path.home() / ".evoharness-web")
    admin.set_defaults(origin=None)
    web_admin(admin.add_subparsers(dest="cmd", required=True))

    setup = subparsers.add_parser("configure", allow_abbrev=False, help="Configura perfis por etapa.")
    setup.add_argument("--repo", type=Path, default=Path.cwd())
    setup.add_argument("--non-interactive", action="store_true")
    setup.add_argument("--locale", choices=["pt-BR", "en"])
    setup.add_argument("--json", action="store_true")
    setup.add_argument("--revision")
    setup.add_argument("--skills", action="store_true", help="Seleciona skills por etapa e orçamento estimado.")
    setup.add_argument("--languages", action="store_true", help="Configura o idioma da CLI, do trabalho, dos comentários e de novos nomes.")
    setup.add_argument("--metrics", action="store_true")
    setup.add_argument("--check", action="store_true")
    setup.add_argument("--apply", action="store_true")
    setup.add_argument("--answers", help="Arquivo de respostas JSON ou - para stdin.")
    commands = subparsers.add_parser("commands", allow_abbrev=False, help="Consulta o diário de comandos e resultados.")
    commands.add_argument("--repo", type=Path, default=Path.cwd())
    commands.add_argument("--simulate", metavar="ID", help="Simula decisões no histórico de .harness/runs, sem executar.")
    commands.add_argument("--active-limit", type=int, metavar="SEGUNDOS", help="Simula limite de tempo ativo por tarefa.")
    commands.add_argument("--events", action="store_true", help="Exibe os eventos de --run em ordem de captura.")
    commands.add_argument("--run", help="Identificador da execução")
    commands.add_argument("--task")
    commands.add_argument("--phase")
    selection = commands.add_mutually_exclusive_group()
    selection.add_argument("--attempt", type=int)
    selection.add_argument("--compare", type=int, nargs=2, metavar=("ANTES", "DEPOIS"))

    questions = subparsers.add_parser("questions", allow_abbrev=False, help="Lista pendências ou lê uma resposta pela entrada padrão.")
    questions.add_argument("--db", required=True, type=Path)
    questions.add_argument("--answer", metavar="ID", help="Responde uma vez. Forneça o texto pela entrada padrão.")

    capabilities_parser = subparsers.add_parser(
        "capabilities", help="Informa a identidade e as capacidades da CLI sem alterar o projeto."
    )
    capabilities_parser.add_argument("--preview-options", choices=("task", "tasks-file", "speckit", "resume"),
                                     help="Lê opções JSON da entrada padrão e explica a prévia sem executar.")
    capabilities_parser.add_argument("--repo", type=Path, default=Path.cwd())
    capabilities_parser.add_argument("--run-options", action="store_true",
                                     help="Inclui o catálogo de opções de execução.")
    capabilities_parser.add_argument("--json", action="store_true", required=True)

    # Subcomando: init
    init_parser = subparsers.add_parser(
        "init",
        help="Detecta o agente CLI no repositório alvo, instala a skill e cria .harness/config.yaml.",
    )
    init_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Caminho do repositório alvo (padrão: diretório atual).",
    )
    init_parser.add_argument(
        "--agent",
        choices=["auto", "opencode", "claude", "codex", "all"],
        default="auto",
        help="Agente alvo para instalar a skill (padrão: auto).",
    )
    config_action = init_parser.add_mutually_exclusive_group()
    config_action.add_argument(
        "--force",
        action="store_true",
        help="Sobrescreve SKILL.md e .harness/config.yaml caso já existam.",
    )
    config_action.add_argument(
        "--migrate-config", action="store_true",
        help="Atualiza o esquema do YAML local, preservando comentários e valores existentes.",
    )
    init_parser.add_argument("--verify-suite", help="Define o comando de validação ao gerar o YAML.")

    # Subcomando: run
    run_parser = subparsers.add_parser(
        "run",
        help="Executa tarefas atômicas com validação determinística.",
    )
    run_parser.add_argument("--repo", type=Path, default=Path("."), help="Caminho do repositório alvo.")
    run_parser.add_argument("--config", type=Path, help="Caminho para um YAML de configuração alternativo.")
    source_group = run_parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--task", type=str, help="Objetivo de uma tarefa única direta.")
    source_group.add_argument("--tasks-file", type=str, help="Caminho para backlog.yaml.")
    source_group.add_argument("--resume", metavar="ID", help="Retoma validação, publicação ou rollback registrados.")
    run_parser.add_argument(
        "--continue-implementation", action="store_true",
        help="Com --resume, continua a implementação isolada por critério a partir da candidata verificada.",
    )
    source_group.add_argument(
        "--speckit", nargs="?", const="", metavar="CAMINHO",
        help="Arquivo ou diretório do Spec Kit. Sem caminho, usa a feature ativa.",
    )
    run_parser.add_argument("--restore-candidate", metavar="ID[:N]",
                            help="Revise o checkpoint da execução ou a posição N em attempts (começa em 1) antes de restaurar e revalidar.")
    run_parser.add_argument("--batch-size", type=int, help="Seleciona até N tarefas do Spec Kit por dependência.")
    run_parser.add_argument("--plan-only", action=argparse.BooleanOptionalAction, help="Exibe a seleção do lote sem executar agentes.")
    run_parser.add_argument("--require-readiness", action="store_true", help=argparse.SUPPRESS)
    run_parser.add_argument(
        "--reuse-candidate", action=argparse.BooleanOptionalAction,
        help="Revalida a candidata isolada compatível antes de chamar o agente (padrão ativo).",
    )
    run_parser.add_argument(
        "--decompose", action=argparse.BooleanOptionalAction,
        help="Planeja cada tarefa em TDD isolado antes de executar suas unidades (padrão ativo).",
    )
    run_parser.add_argument(
        "--investigate-acceptance", action="store_true",
        help="Investiga o ponto de entrada e registra evidências antes de criar o teste por critério.",
    )

    run_parser.add_argument("--agent-cmd", type=str, default=None, help="Comando template do agente CLI.")
    run_parser.add_argument("--fast-check", type=str, default=None, help="Comando rápido de lint/compilação.")
    run_parser.add_argument("--verify", type=str, default=None, help="Comando de validação/testes.")
    run_parser.add_argument(
        "--tdd", action=argparse.BooleanOptionalAction,
        help="Descobre ou cria o aceite antes da implementação. Ativo por padrão no modo Spec Kit.",
    )
    run_parser.add_argument("--verify-suite", help="Suíte global de validação.")
    run_parser.add_argument("--context", type=str, help="Arquivos de contexto separados por vírgula.")
    run_parser.add_argument("--rules", help="Arquivos de regras separados por vírgula.")
    run_parser.add_argument("--max-log-lines", type=int, help="Limite de linhas de log por falha.")
    run_parser.add_argument("--max-retries", type=int, default=None, help="Tentativas por rodada, incluindo a inicial (padrão: 9).")
    run_parser.add_argument("--max-restarts", type=int, help="Recomeços após rollback por tarefa (padrão: 3).")
    run_parser.add_argument("--keep-runs", type=int, help="Limite de rodadas arquivadas (padrão: 20).")
    run_parser.add_argument("--max-context-chars", type=int, default=None, help="Orçamento máximo de caracteres no prompt.")
    run_parser.add_argument("--auto-calibration", action=argparse.BooleanOptionalAction, default=None,
                            help="Calibra o tempo do agente por fase. --timeout ou --extend-timeout suspende o ajuste.")
    run_parser.add_argument("--task-delay", type=int, metavar="SEGUNDOS",
                            help="Pausa entre tarefas do lote (padrão 30 s, 0 desativa).")
    run_parser.add_argument("--active-limit", type=int, metavar="SEGUNDOS",
                            help="Tempo ativo por tarefa. Sem limite por padrão. Um valor positivo impede nova chamada após consumir o saldo.")
    run_parser.add_argument("--timeout", "--timeout-sec", type=int, default=None, help="Timeout por execução em segundos.")
    run_parser.add_argument("--validation-timeout", type=int, help="Timeout independente por comando de validação.")
    run_parser.add_argument(
        "--extend-timeout", type=int, metavar="SEGUNDOS",
        help="Acrescenta segundos ao limite do agente e às verificações que herdam esse limite.",
    )
    run_parser.add_argument("--commit", action=argparse.BooleanOptionalAction, help="Controla commits automáticos ao passar.")
    run_parser.add_argument("--rollback", action=argparse.BooleanOptionalAction, help="Controla rollback automático ao falhar.")
    run_parser.add_argument("--isolated", action=argparse.BooleanOptionalAction, help="Usa uma branch e worktree dedicadas por tarefa.")
    run_parser.add_argument("--execution-profile", choices=("host", "sandbox"), help="Perfil de execução do agente e aceites.")
    interaction = run_parser.add_mutually_exclusive_group()
    interaction.add_argument("--non-interactive", action="store_true", default=None, help="Ativa a execução isolada sem diálogo.")
    interaction.add_argument("--interactive", dest="non_interactive", action="store_false", help="Permite diálogos em um terminal interativo.")
    run_parser.add_argument("--batch-policy", choices=("fail-fast", "skip-dependents"), help="Política após falha no lote.")

    # Subcomando: audit
    run_parser.add_argument("--questions", type=Path, metavar="DB", help="Aguarda decisões de implementação neste banco local. Sem a opção, conserva o fluxo normal.")
    run_parser.add_argument("--question-run", metavar="ID", help="Identifica a rodada de dúvidas. O padrão gera um identificador novo.")
    run_parser.add_argument("--question-hook", metavar="JSON", help="Lista de argumentos do notificador local. Recebe o evento v1 pela entrada padrão.")

    run_parser.add_argument("--progressive-recovery", action="store_true", help="Orienta diagnóstico, foco e revisão do plano nas falhas repetidas. Desativado por padrão.")
    run_parser.add_argument("--slice-context", action="store_true", help="Prioriza janelas numeradas de arquivos da tarefa dentro do orçamento de contexto.")
    run_parser.add_argument("--related-context", action="store_true", help="Usa pistas locais de tarefas semelhantes com revisões compatíveis.")
    run_parser.add_argument("--prompt-format", choices=("standard","compact"), default="standard", help="Usa o modelo padrão ou compacto de prompt. Mantém critérios e validação.")
    audit_parser = subparsers.add_parser(
        "audit",
        help="Audita .harness/run_log.json e propõe melhorias.",
    )
    audit_parser.add_argument("--repo", type=Path, default=Path("."), help="Caminho do repositório alvo.")
    audit_parser.add_argument(
        "--run-log", default=".harness/run_log.json", metavar="JSON",
        help="Arquivo de telemetria da rodada a auditar, relativo ao repositório.",
    )
    audit_parser.add_argument("--agent-cmd", type=str, default=None, help="Comando do agente LLM para auditoria profunda.")
    audit_parser.add_argument("--timeout", "--timeout-sec", type=int, help="Timeout do agente auditor em segundos.")
    audit_parser.add_argument("--use-llm", action="store_true", help="Usa o agent_cmd de .harness/config.yaml na auditoria.")
    audit_parser.add_argument("--history", action="store_true", help="Audita as execuções arquivadas sem chamar o agente.")
    audit_parser.add_argument(
        "--benchmark", nargs=3, metavar=("BASE", "CANDIDATO", "CAOS"),
        help="Compara duas rodadas JSON e um relatório JUnit de caos.",
    )

    reset_parser = subparsers.add_parser("reset", allow_abbrev=False, help="Mostra o que será descartado ao reinicializar o EvoHarness.")
    reset_parser.add_argument("--repo", type=Path, default=Path("."), help="Raiz do projeto.")
    reset_parser.add_argument("--agent", choices=["auto", "opencode", "claude", "codex", "all"], default="auto")
    reset_parser.add_argument("--apply", action="store_true", help="Descarta .harness/ e recria a instalação padrão.")

    clean_parser = subparsers.add_parser("clean", help="Mostra os arquivos antigos que podem ser limpos de .harness/.")
    clean_parser.add_argument("--repo", type=Path, default=Path("."), help="Caminho do repositório alvo.")
    clean_parser.add_argument("--keep-runs", type=int, help="Quantidade de rodadas arquivadas a manter.")
    clean_parser.add_argument("--apply", action="store_true", help="Remove os arquivos identificados pela limpeza.")

    learn_parser = subparsers.add_parser("learn", help="Revisa orientações propostas a partir do histórico.")
    learn_parser.add_argument("--repo", type=Path, default=Path("."), help="Caminho do repositório alvo.")
    review = learn_parser.add_mutually_exclusive_group()
    review.add_argument("--approve", choices=RULES, help="Aprova uma orientação para próximas execuções.")
    review.add_argument("--revoke", choices=RULES, help="Desativa uma orientação anteriormente aprovada.")

    return parser


def _run_with_interrupt_handler(args: argparse.Namespace) -> int:
    if current_thread() is not main_thread():
        return _cmd_run(args)

    def request_stop(_signum, _frame):
        # Um segundo Ctrl+C não deve interromper a limpeza e a gravação do resumo.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGINT, request_stop)
    try:
        return _cmd_run(args)
    finally:
        signal.signal(signal.SIGINT, previous)


def main(argv: list[str] | None = None) -> int:
    """
    <summary>
    Função principal da CLI do EvoHarness.
    </summary>
    <param name="argv">Lista opcional de argumentos CLI (padrão: sys.argv[1:]).</param>
    <returns>Código de saída inteiro.</returns>
    """
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, TextIOWrapper) and stream.errors != "backslashreplace":
            stream.reconfigure(errors="backslashreplace")

    parser = build_parser()
    args = parser.parse_args(argv)

    locale_token = user_locale.set(DEFAULT_LOCALE)
    try:
        if args.command in ("serve", "web"):
            from apps.web.__main__ import execute
            execute(parser, args)
            return 0
        if args.command == "commands":
            from core.command_log import command
            return command(args)
        if args.command == "questions":
            from core.questions import command
            return command(args)
        if args.command == "configure":
            from core.profiles import configure
            _use_repo_locale_if_available(args.repo)
            if args.locale:
                user_locale.set(args.locale)
            return configure(args)
        if args.command == "capabilities":


            from core.release import cli_capabilities

            result = cli_capabilities()
            if args.run_options or args.preview_options:
                from core.run_options import catalog
                result["run_options"] = catalog(parser)
            if args.preview_options:
                from core.run_options import resolve
                flags, rows = resolve(result.pop("run_options"), args.preview_options,
                                      _load_repo_config(args.repo), {}, json.load(sys.stdin))
                result["preview"] = {"version": 1, "flags": flags, "options": rows}
            print(json.dumps(result))
            return 0
        if args.command == "reset":
            from core.reset import reset_repository

            reset_repository(args.repo, apply=args.apply, agent=args.agent)
            return 0
        handlers = {
            "init": _cmd_init,
            "run": _run_with_interrupt_handler,
            "audit": _cmd_audit,
            "clean": _cmd_clean,
            "learn": _cmd_learn,
        }
        if args.command == "run":
            from core import command_log
            return command_log.cli(args.repo, argv if argv is not None else sys.argv[1:],
                                   lambda: handlers["run"](args))
        return handlers[args.command](args)
    except KeyboardInterrupt:
        run_log(tr("\n[EvoHarness] Execução interrompida pelo usuário.", "\n[EvoHarness] Run interrupted by the user."), file=sys.stderr)
        return 130
    except DirtyWorktreeError as exc:
        limit = 20
        entries = "\n".join(f"  {line}" for line in exc.changes[:limit])
        if len(exc.changes) > limit:
            entries += tr(f"\n  ... e mais {len(exc.changes) - limit} caminho(s).",
                          f"\n  ... and {len(exc.changes) - limit} more path(s).")
        run_log(
            redact(execution_status(
                tr("Bloqueada", "Blocked"), str(exc), f"{exc.branch}; {args.repo.resolve()}",
                f"git status --short\n{entries}",
                tr("Revise git status --short, faça commit ou stash das alterações e execute novamente.",
                   "Review git status --short, commit or stash your changes, and run again."),
            )),
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        if args.command == "configure" and args.json:
            print(json.dumps({"contract_version": 1, "error": redact(str(exc)) if type(exc) is ValueError else "Confira o projeto e o formato das respostas."}))
            return 1
        if args.command == "run" and (
            args.isolated or args.non_interactive or args.resume or args.execution_profile == "sandbox"
        ):
            run_log(
                execution_status(
                    tr("Bloqueada", "Blocked"), redact(str(exc)), str(args.repo.resolve()),
                    tr("Consulte a causa registrada.", "See the reported reason."),
                    tr("Resolva a pendência e execute novamente.", "Resolve the issue and run again."),
                ),
                file=sys.stderr,
            )
        else:
            run_log(tr(f"[EvoHarness] Erro: {redact(str(exc))}", f"[EvoHarness] Error: {redact(str(exc))}"), file=sys.stderr)
        return 1
    finally:
        user_locale.reset(locale_token)


if __name__ == "__main__":
    raise SystemExit(main())
