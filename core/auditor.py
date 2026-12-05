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
from collections import Counter
from pathlib import Path
from core.harness_files import write_snapshot
from core.learning import ProjectLearning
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
        lines = ["# Auditoria do histórico", "", f"Execuções analisadas: {len(history)}.", ""]
        lines.extend(f"- `{phase}` / `{stage}`: {count} tentativas." for (phase, stage), count in outcomes.most_common())
        if signals:
            lines.extend(["", "## Hipóteses para validar", ""])
            lines.extend(
                f"- `{signal}`: medir se a orientação correspondente reduz a frequência "
                f"do sinal (observado {count} vezes), mantendo os aceites e o modelo comparáveis."
                for signal, count in signals.most_common()
            )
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
            failed_text = "Nenhuma tarefa apresentou falha ou retentativa nesta execução."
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
                    f"- Diagnóstico: {task.get('diagnosis')}\n"
                    f"- Tentativas: {len(attempts)}\n"
                    f"- Último Erro:\n```\n{last_err}\n```"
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
                "- **Contexto/Dependências Ausentes:** Adicione os arquivos de estrutura/imports "
                "em `context_files` ou documente a árvore de módulos nos `rules_files`."
            )
        if counts["SYNTAX_OR_BUILD_ERROR"] > 0:
            recommendations.append(
                "- **Erros de Sintaxe/Compilação:** Configure um `fast_check` leve (ex: `py_compile`, "
                "`tsc --noEmit` ou `dotnet build --no-restore`) para capturar falhas antes da suíte completa."
            )
        if counts["TIMEOUT_EXCEEDED"] > 0:
            recommendations.append(
                "- **Estouro de Tempo (`TIMEOUT_EXCEEDED`):** Aumente `timeout_sec` ou divida "
                "a tarefa em unidades menores com testes mais direcionados."
            )
        if counts["TEST_ASSERTION_FAILURE"] > 0:
            recommendations.append(
                "- **Falhas de Asserção:** Verifique se `constraints` explícitas ou exemplos de "
                "entrada/saída estão claros no objetivo da tarefa."
            )
        if summary.get("blocked_tasks", 0):
            recommendations.append(
                "- **Aceites inconclusivos:** Consulte os critérios bloqueados e associe ou repare seus validadores "
                "antes de retomar."
            )
        if not recommendations:
            recommendations.append(
                "- **Execução Limpa:** Todas as tarefas passaram de primeira. Nenhuma alteração estrutural necessária."
            )

        lines = [
            "# Relatório de Auditoria do EvoHarness",
            "",
            "## Métricas da Rodada",
            f"- Total de tarefas: **{summary.get('total_tasks', 0)}**",
            f"- Aprovadas: **{summary.get('passed_tasks', 0)}** (de primeira: **{summary.get('first_try_passed', 0)}**)",
            f"- Falhas: **{summary.get('failed_tasks', 0)}**",
            f"- Bloqueadas: **{summary.get('blocked_tasks', 0)}**",
            f"- Taxa de sucesso: **{round(summary.get('success_rate', 0.0) * 100, 1)}%**",
        ]

        if "passed_by" in summary:
            modes = summary["passed_by"]
            lines.extend([
                f"- Aprovadas no aceite inicial: **{modes.get('preflight', 0)}**",
                f"- Aprovadas após a primeira chamada ao agente: **{modes.get('agent', 0)}**",
                f"- Aprovadas após nova tentativa: **{modes.get('after_retry', 0)}**",
                f"- Aprovadas ao validar o trabalho após timeout: **{modes.get('after_timeout', 0)}**",
            ])
        lines.extend(["", "## Diagnósticos Detectados"])

        if counts:
            for diag, qty in counts.items():
                lines.append(f"- `{diag}`: {qty} ocorrência(s)")
        else:
            lines.append("- Nenhum atrito registrado.")

        lines.extend(["", "## Ações Recomendadas", *recommendations, ""])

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
