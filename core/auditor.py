"""
<summary>
Módulo de auditoria e auto-evolução empírica do EvoHarness.
Analisa relatórios históricos em .harness/run_log.json para diagnosticar
gargalos de contexto, regras ambíguas ou tarefas superdimensionadas,
gerando recomendações acionáveis em .harness/improvements.md.
</summary>
"""

import json
from collections import Counter
from core.history_comparison import comparison
from pathlib import Path
from core.harness_files import write_snapshot
from core.learning import ProjectLearning
from core.locale import response_language, tr
from core.redaction import redact
from adapters.runner import AgentRunner


class HarnessAuditor:
    """
    <summary>
    Inspeciona logs de telemetria e produz diagnósticos determinísticos ou
    assistidos por LLM para evolução contínua das regras e prompts do projeto.
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="log_rel_path">Caminho relativo do arquivo JSON de telemetria.</param>
    <param name="audit_template_path">Caminho opcional para o template prompts/audit.md.</param>
    <param name="worker_template_path">Caminho opcional para o template prompts/worker.md.</param>
    """

    def __init__(
        self,
        repo_path: Path,
        log_rel_path: str = ".harness/run_log.json",
        audit_template_path: Path | None = None,
        worker_template_path: Path | None = None,
    ):
        self.repo_path = Path(repo_path)
        self.log_path = self.repo_path / log_rel_path
        prompts_dir = Path(__file__).resolve().parent / "assets" / "prompts"
        self.audit_template_path = Path(audit_template_path) if audit_template_path else (prompts_dir / "audit.md")
        self.worker_template_path = Path(worker_template_path) if worker_template_path else (prompts_dir / "worker.md")

    def _load_log(self) -> dict:
        """
        <summary>
        Lê e valida a existência do arquivo JSON de telemetria do repositório.
        </summary>
        <returns>Dicionário desserializado com o histórico da última execução.</returns>
        """
        if not self.log_path.exists():
            raise FileNotFoundError(f"Arquivo de telemetria não encontrado: {self.log_path}")
        return json.loads(self.log_path.read_text(encoding="utf-8"))

    def _extract_friction_tasks(self, log_data: dict) -> list[dict]:
        """
        <summary>
        Filtra tarefas que falharam ou exigiram mais de uma tentativa para passar.
        </summary>
        <param name="log_data">Conteúdo completo do arquivo run_log.json.</param>
        <returns>Lista de registros de tarefas com diagnóstico não vazio.</returns>
        """
        return [
            item
            for item in log_data.get("results", [])
            if item.get("status") != "PASSED" or len(item.get("attempts", [])) > 1
        ]

    def generate_history_report(self) -> Path:
        """Consolida padrões observados nas execuções arquivadas do projeto."""
        history = ProjectLearning(self.repo_path).history()
        if not history:
            raise ValueError("Não há execuções no histórico para auditar.")
        outcomes = Counter()
        signals = Counter()
        for run in history:
            for task in run.get("results", []):
                for attempt in task.get("attempts", []):
                    stage = attempt.get("stage_failed")
                    if stage:
                        outcomes[(attempt.get("phase", "implementation"), stage)] += 1
                    signals.update(attempt.get("learning_signals", []))
        lines = [tr("# Auditoria do histórico", "# Run history audit"), "", tr(f"Execuções analisadas: {len(history)}.", f"Runs analyzed: {len(history)}."), ""]
        lines.extend(tr(f"- `{phase}` / `{stage}`: {count} tentativas.", f"- `{phase}` / `{stage}`: {count} attempts.") for (phase, stage), count in outcomes.most_common())
        if signals:
            lines.extend(["", tr("## Hipóteses para validar", "## Hypotheses to validate"), ""])
            lines.extend(
                f"- `{signal}`: medir se a orientação correspondente reduz a frequência "
                f"do sinal (observado {count} vezes), mantendo os aceites e o modelo comparáveis."
                for signal, count in signals.most_common()
            )
        lines.extend(comparison(history))
        path = self.repo_path / ".harness" / "history-audit.md"
        write_snapshot(path, "\n".join(lines) + "\n")
        return path

    def build_audit_prompt(self) -> str:
        """
        <summary>
        Preenche o template prompts/audit.md com o resumo estatístico, detalhes
        das falhas e o conteúdo atual do prompt do worker.
        </summary>
        <returns>Prompt completo pronto para análise por um modelo auditor.</returns>
        """
        log_data = self._load_log()
        summary_json = json.dumps(log_data.get("summary", {}), indent=2, ensure_ascii=False)
        friction_tasks = self._extract_friction_tasks(log_data)

        if not friction_tasks:
            failed_text = "No task failed or required a retry in this run."
        else:
            blocks: list[str] = []
            for task in friction_tasks:
                attempts = task.get("attempts", [])
                last_err = ""
                for att in reversed(attempts):
                    if not att.get("passed"):
                        last_err = att.get("error_output", "")
                        break
                blocks.append(
                    f"### [{task.get('task_id')}] {task.get('title')}\n"
                    f"- Status: {task.get('status')}\n"
                    f"- Diagnosis: {task.get('diagnosis')}\n"
                    f"- Attempts: {len(attempts)}\n"
                    f"- Last error:\n```\n{last_err}\n```"
                )
            failed_text = "\n\n".join(blocks)

        audit_tpl = self.audit_template_path.read_text(encoding="utf-8")
        worker_tpl = (
            self.worker_template_path.read_text(encoding="utf-8")
            if self.worker_template_path.exists()
            else ""
        )

        return (
            audit_tpl.replace("{telemetry_summary}", summary_json)
            .replace("{failed_details}", failed_text)
            .replace("{worker_prompt}", worker_tpl)
            + f"\nWrite the user-facing report in {response_language()}.\n"
        )

    def generate_heuristic_report(self, output_rel_path: str = ".harness/improvements.md") -> Path:
        """
        <summary>
        Gera um relatório determinístico offline em Markdown com ações corretivas
        baseadas na frequência de diagnósticos registrados na telemetria.
        </summary>
        <param name="output_rel_path">Caminho relativo onde o relatório será gravado.</param>
        <returns>Caminho absoluto do arquivo improvements.md gerado.</returns>
        """
        log_data = self._load_log()
        summary = log_data.get("summary", {})
        friction = self._extract_friction_tasks(log_data)
        counts = Counter(item.get("diagnosis", "UNKNOWN") for item in friction)

        recommendations: list[str] = []
        if counts["MISSING_CONTEXT_OR_DEPENDENCY"] > 0:
            recommendations.append(
                tr("- **Contexto/Dependências Ausentes:** Adicione os arquivos de estrutura/imports "
                   "em `context_files` ou documente a árvore de módulos nos `rules_files`.",
                   "- **Missing Context or Dependencies:** Add relevant structure and import files to "
                   "`context_files` or document the module tree in `rules_files`.")
            )
        if counts["SYNTAX_OR_BUILD_ERROR"] > 0:
            recommendations.append(
                tr("- **Erros de Sintaxe/Compilação:** Configure um `fast_check` leve (ex: `py_compile`, "
                   "`tsc --noEmit` ou `dotnet build --no-restore`) para capturar falhas antes da suíte completa.",
                   "- **Syntax or Build Errors:** Configure a quick `fast_check` such as `py_compile`, "
                   "`tsc --noEmit`, or `dotnet build --no-restore` to catch failures before the full suite.")
            )
        if counts["TIMEOUT_EXCEEDED"] > 0:
            recommendations.append(
                tr("- **Estouro de Tempo (`TIMEOUT_EXCEEDED`):** Aumente `timeout_sec` ou divida "
                   "a tarefa em unidades menores com testes mais direcionados.",
                   "- **Timeout (`TIMEOUT_EXCEEDED`):** Increase `timeout_sec` or split the task into smaller units with focused tests.")
            )
        if counts["TEST_ASSERTION_FAILURE"] > 0:
            recommendations.append(
                tr("- **Falhas de Asserção:** Verifique se `constraints` explícitas ou exemplos de "
                   "entrada/saída estão claros no objetivo da tarefa.",
                   "- **Assertion Failures:** Check whether the objective states explicit `constraints` or clear input and output examples.")
            )
        plan_failures = {"PLANNING_FORMAT", "PLANNING_CYCLE"}
        if any(counts[reason] for reason in plan_failures):
            recommendations.append(tr(
                "- **Planejamento bloqueado.** Compare `planning_rejection` nas tentativas de `planning`. "
                "Em registros antigos, consulte `error_output`. Revise a estrutura do plano e as referências "
                "aos trechos antes de repetir a tarefa.",
                "- **Planning blocked.** Compare `planning_rejection` across `planning` attempts. "
                "For older records, check `error_output`. Review the plan layout and source rows before retrying.",
            ))
        planning_blocks = sum(
            item.get("status") == "BLOCKED" and item.get("diagnosis") in plan_failures for item in friction
        )
        if summary.get("blocked_tasks", 0) > planning_blocks:
            recommendations.append(
                tr("- **Aceites inconclusivos:** Consulte os critérios bloqueados e associe ou repare seus validadores "
                   "antes de retomar.",
                   "- **Inconclusive Acceptance:** Review the blocked criteria and attach or repair their checks before resuming.")
            )
        interrupted = summary.get("interrupted_tasks", 0) or sum(
            item.get("status") == "INTERRUPTED" for item in friction
        )
        if interrupted:
            recommendations.append(tr(
                "- **Rodada interrompida.** Confira a última tentativa antes de retomar.",
                "- **Interrupted run.** Review the last attempt before resuming.",
            ))
        if not recommendations and (not summary.get("total_tasks") or
                                    summary.get("first_try_passed") != summary.get("total_tasks")):
            recommendations.append(tr(
                "- Confira os resultados e as tentativas de cada tarefa.",
                "- Review each task's results and attempts.",
            ))
        if not recommendations:
            recommendations.append(
                tr("- **Execução Limpa:** Todas as tarefas passaram de primeira. Nenhuma alteração estrutural necessária.",
                   "- **Clean Run:** All tasks passed on the first attempt. No structural changes are needed.")
            )

        lines = [
            tr("# Relatório de Auditoria do EvoHarness", "# EvoHarness audit report"),
            "",
            tr("## Métricas da Rodada", "## Run metrics"),
            tr(f"- Interrompidas: **{interrupted}**", f"- Interrupted: **{interrupted}**"),
            tr(f"- Total de tarefas: **{summary.get('total_tasks', 0)}**", f"- Total tasks: **{summary.get('total_tasks', 0)}**"),
            tr(f"- Aprovadas: **{summary.get('passed_tasks', 0)}** (de primeira: **{summary.get('first_try_passed', 0)}**)", f"- Passed: **{summary.get('passed_tasks', 0)}** (first attempt: **{summary.get('first_try_passed', 0)}**)"),
            tr(f"- Falhas: **{summary.get('failed_tasks', 0)}**", f"- Failed: **{summary.get('failed_tasks', 0)}**"),
            tr(f"- Bloqueadas: **{summary.get('blocked_tasks', 0)}**", f"- Blocked: **{summary.get('blocked_tasks', 0)}**"),
            tr(f"- Taxa de sucesso: **{round(summary.get('success_rate', 0.0) * 100, 1)}%**", f"- Success rate: **{round(summary.get('success_rate', 0.0) * 100, 1)}%**"),
        ]

        if "passed_by" in summary:
            modes = summary["passed_by"]
            lines.extend([
                tr(f"- Aprovadas no aceite inicial: **{modes.get('preflight', 0)}**", f"- Passed at preflight: **{modes.get('preflight', 0)}**"),
                tr(f"- Aprovadas após a primeira chamada ao agente: **{modes.get('agent', 0)}**", f"- Passed after the first agent call: **{modes.get('agent', 0)}**"),
                tr(f"- Aprovadas após nova tentativa: **{modes.get('after_retry', 0)}**", f"- Passed after a retry: **{modes.get('after_retry', 0)}**"),
                tr(f"- Aprovadas ao validar o trabalho após timeout: **{modes.get('after_timeout', 0)}**", f"- Passed when validating work after a timeout: **{modes.get('after_timeout', 0)}**"),
            ])
        lines.extend(["", tr("## Diagnósticos Detectados", "## Recorded diagnoses")])

        if counts:
            for diag, qty in counts.items():
                lines.append(tr(f"- `{diag}`: {qty} ocorrência(s)", f"- `{diag}`: {qty} occurrence(s)"))
        else:
            lines.append(tr("- Nenhum atrito registrado.", "- No issues recorded."))

        for result in log_data.get("results", []):
            for attempt in result.get("attempts", []):
                if attempt.get("phase") != "test_first":
                    continue
                durations = attempt.get("validation_durations_sec") or {}
                validation = sum(durations.values()) if durations else None
                def seconds(value):
                    return f"{value:.3f}s" if isinstance(value, (float, int)) else "—"
                lines.append(
                    f"- {result.get('task_id')} / test_first #{attempt.get('attempt', '?')} · "
                    f"total {seconds(attempt.get('duration_sec'))} · "
                    f"{tr('agente', 'agent')} {seconds(attempt.get('agent_duration_sec'))} · "
                    f"{tr('validação', 'validation')} {seconds(validation)}"
                )

        lines.extend(["", tr("## Ações Recomendadas", "## Recommended actions"), *recommendations, ""])

        out_path = self.repo_path / output_rel_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text("\n".join(lines), encoding="utf-8")
        return out_path

    def run_llm_audit(
        self,
        runner: AgentRunner,
        output_rel_path: str = ".harness/improvements.md",
    ) -> Path:
        """
        <summary>
        Envia o prompt de auditoria para um agente LLM externo e salva a análise gerada.
        Caso o agente falhe, realiza fallback automático para o relatório heurístico offline.
        </summary>
        <param name="runner">Instância de AgentRunner configurada para o modelo auditor.</param>
        <param name="output_rel_path">Caminho relativo de saída do relatório.</param>
        <returns>Caminho absoluto do relatório salvo.</returns>
        """
        prompt = self.build_audit_prompt()
        res = runner.run(prompt)
        if not res.success or not res.output.strip():
            return self.generate_heuristic_report(output_rel_path=output_rel_path)

        out_path = self.repo_path / output_rel_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(redact(res.output.strip()) + "\n", encoding="utf-8")
        return out_path
