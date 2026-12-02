"""
<summary>
Ponto de entrada CLI unificado do EvoHarness.
Orquestra a execução autônoma de tarefas atômicas a partir de múltiplas fontes
(CLI direta, arquivo YAML genérico ou tasks.md do Spec Kit) e fornece auditoria
empírica da telemetria para evolução contínua das regras e prompts do projeto.
</summary>
"""

import argparse
import sys
from pathlib import Path
import yaml
from adapters.runner import AgentRunner
from adapters.source import from_cli, from_speckit, from_yaml
from core.auditor import HarnessAuditor
from core.loop import OrchestratorLoop
from core.models import RunConfig, Task


def _load_run_config(repo_path: Path, args: argparse.Namespace) -> RunConfig:
    """
    <summary>
    Carrega a configuração base a partir de .harness/config.yaml (se existir)
    e sobrescreve com os argumentos explícitos passados na linha de comando.
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="args">Namespace parseado pelo argparse.</param>
    <returns>Instância consolidada de RunConfig.</returns>
    """
    raw_cfg: dict = {}
    config_file = Path(args.config) if args.config else (repo_path / ".harness" / "config.yaml")
    if config_file.exists() and config_file.is_file():
        loaded = yaml.safe_load(config_file.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            raw_cfg = loaded

    rules_files = raw_cfg.get("rules_files", ["AGENTS.md", "CLAUDE.md", "constitution.md"])
    if args.rules:
        rules_files = [item.strip() for item in args.rules.split(",") if item.strip()]

    return RunConfig(
        agent_cmd=args.agent_cmd or raw_cfg.get("agent_cmd", 'opencode run "{prompt_file}"'),
        fast_check=args.fast_check if args.fast_check is not None else raw_cfg.get("fast_check", ""),
        verify_suite=args.verify_suite if args.verify_suite is not None else raw_cfg.get("verify_suite", ""),
        max_retries=args.max_retries if args.max_retries is not None else int(raw_cfg.get("max_retries", 3)),
        max_context_chars=(
            args.max_context_chars
            if args.max_context_chars is not None
            else int(raw_cfg.get("max_context_chars", 32000))
        ),
        max_log_lines=(
            args.max_log_lines
            if args.max_log_lines is not None
            else int(raw_cfg.get("max_log_lines", 120))
        ),
        timeout_sec=args.timeout_sec if args.timeout_sec is not None else int(raw_cfg.get("timeout_sec", 180)),
        auto_commit=not args.no_commit if args.no_commit else bool(raw_cfg.get("auto_commit", True)),
        rollback_on_fail=not args.no_rollback if args.no_rollback else bool(raw_cfg.get("rollback_on_fail", True)),
        rules_files=rules_files,
    )


def _resolve_tasks(repo_path: Path, args: argparse.Namespace) -> list[Task]:
    """
    <summary>
    Carrega a lista de tarefas canônicas de acordo com a fonte selecionada
    (--task, --tasks-file ou --speckit).
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="args">Namespace parseado pelo argparse.</param>
    <returns>Lista ordenada de tarefas prontas para execução.</returns>
    """
    if args.task:
        tasks = from_cli(objective=args.task, verify_cmd=args.verify or "")
        if args.context and tasks:
            tasks[0].context_files = [c.strip() for c in args.context.split(",") if c.strip()]
        return tasks

    if args.tasks_file:
        target = Path(args.tasks_file)
        resolved = target if target.is_absolute() else (repo_path / target)
        return from_yaml(resolved)

    if args.speckit:
        target = Path(args.speckit)
        resolved = target if target.is_absolute() else (repo_path / target)
        return from_speckit(resolved, verify_cmd=args.verify or "")

    raise ValueError("Informe uma fonte de tarefas: --task, --tasks-file ou --speckit.")


def _cmd_run(args: argparse.Namespace) -> int:
    """
    <summary>
    Executa o fluxo completo de orquestração das tarefas no repositório alvo
    e imprime o resumo consolidado ao final.
    </summary>
    <param name="args">Argumentos do subcomando run.</param>
    <returns>Código de saída 0 se todas as tarefas passaram; 1 caso contrário.</returns>
    """
    repo_path = Path(args.repo).resolve()
    if not repo_path.exists():
        print(f"[ERRO] Repositório não encontrado: {repo_path}", file=sys.stderr)
        return 2

    config = _load_run_config(repo_path, args)
    tasks = _resolve_tasks(repo_path, args)

    if not tasks:
        print("[INFO] Nenhuma tarefa pendente encontrada para execução.")
        return 0

    print(f"[EvoHarness] Repositório: {repo_path}")
    print(f"[EvoHarness] Tarefas carregadas: {len(tasks)} | Max retries: {config.max_retries} | Contexto: {config.max_context_chars} chars")

    loop = OrchestratorLoop(repo_path=repo_path, config=config)
    results = loop.run_all(tasks)

    passed = sum(1 for r in results if r.status == "PASSED")
    failed = len(results) - passed

    print("\n=== Resumo da Execução ===")
    for res in results:
        diag = f" ({res.diagnosis})" if res.diagnosis else ""
        print(f"- [{res.task_id}] {res.title}: {res.status} em {len(res.attempts)} tentativa(s){diag}")

    print(f"\nTotal: {passed}/{len(results)} aprovadas | Telemetria salva em {repo_path / '.harness' / 'run_log.json'}")
    return 0 if failed == 0 else 1


def _cmd_audit(args: argparse.Namespace) -> int:
    """
    <summary>
    Executa a auditoria sobre o arquivo .harness/run_log.json e grava
    as recomendações acionáveis em .harness/improvements.md.
    </summary>
    <param name="args">Argumentos do subcomando audit.</param>
    <returns>Código de saída 0 em caso de sucesso ou 1 se a telemetria não existir.</returns>
    """
    repo_path = Path(args.repo).resolve()
    auditor = HarnessAuditor(repo_path=repo_path)

    try:
        if args.agent_cmd:
            runner = AgentRunner(repo_path=repo_path, command_template=args.agent_cmd, timeout_sec=args.timeout_sec)
            report_path = auditor.run_llm_audit(runner=runner)
        else:
            report_path = auditor.generate_heuristic_report()
    except FileNotFoundError as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1

    print(f"[EvoHarness] Relatório de auditoria gerado em: {report_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """
    <summary>
    Constrói o parser CLI principal do EvoHarness com os subcomandos run e audit.
    </summary>
    <returns>Instância configurada de ArgumentParser.</returns>
    """
    parser = argparse.ArgumentParser(
        prog="evoharness",
        description="EvoHarness — Orquestrador agnóstico e auto-evolutivo para engenharia de software local.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Executa tarefas atômicas com validação determinística.")
    run_parser.add_argument("--repo", default=".", help="Caminho do repositório Git alvo (padrão: diretório atual).")
    run_parser.add_argument("--config", default="", help="Caminho opcional para arquivo config.yaml.")

    source_group = run_parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--task", help="Objetivo de uma tarefa única direta via CLI.")
    source_group.add_argument("--tasks-file", help="Caminho para arquivo YAML com lista de tarefas.")
    source_group.add_argument("--speckit", help="Caminho para arquivo tasks.md gerado pelo GitHub Spec Kit.")

    run_parser.add_argument("--verify", default="", help="Comando de aceitação da tarefa (usado com --task ou --speckit).")
    run_parser.add_argument("--context", default="", help="Arquivos de contexto separados por vírgula (usado com --task).")
    run_parser.add_argument("--agent-cmd", default="", help='Template do comando do agente (ex: opencode run "{prompt_file}").')
    run_parser.add_argument("--fast-check", default=None, help="Comando rápido de lint/compilação antes dos testes.")
    run_parser.add_argument("--verify-suite", default=None, help="Suíte global de testes executada após cada tarefa.")
    run_parser.add_argument("--max-retries", type=int, default=None, help="Número máximo de tentativas por tarefa.")
    run_parser.add_argument("--max-context-chars", type=int, default=None, help="Orçamento máximo de caracteres do prompt.")
    run_parser.add_argument("--max-log-lines", type=int, default=None, help="Limite de linhas nos logs sanitizados de erro.")
    run_parser.add_argument("--timeout-sec", type=int, default=None, help="Timeout em segundos por chamada de agente/teste.")
    run_parser.add_argument("--rules", default="", help="Lista separada por vírgula de arquivos de regras do projeto.")
    run_parser.add_argument("--no-commit", action="store_true", help="Desativa commits automáticos a cada tarefa aprovada.")
    run_parser.add_argument("--no-rollback", action="store_true", help="Desativa rollback automático em caso de falha.")
    run_parser.set_defaults(func=_cmd_run)

    audit_parser = subparsers.add_parser("audit", help="Audita .harness/run_log.json e propõe melhorias.")
    audit_parser.add_argument("--repo", default=".", help="Caminho do repositório Git alvo (padrão: diretório atual).")
    audit_parser.add_argument("--agent-cmd", default="", help="Comando opcional de agente LLM para auditoria profunda.")
    audit_parser.add_argument("--timeout-sec", type=int, default=180, help="Timeout em segundos para o agente auditor.")
    audit_parser.set_defaults(func=_cmd_audit)

    return parser


def main(argv: list[str] | None = None) -> int:
    """
    <summary>
    Função principal de execução da CLI.
    </summary>
    <param name="argv">Lista opcional de argumentos para facilitar testes programáticos.</param>
    <returns>Código de status de saída do processo.</returns>
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())