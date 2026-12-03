"""
<summary>
Construtor de contexto isolado do EvoHarness.
Monta o prompt limpo a cada tentativa combinando o template worker.md,
regras do projeto, especificações da tarefa, arquivos de contexto relevantes
e o feedback de erro da tentativa anterior dentro do orçamento de caracteres.
</summary>
"""

import os
from pathlib import Path
from core.models import RunConfig, Task


SPECKIT_CONSTITUTION = ".specify/memory/constitution.md"


class ContextBuilder:
    """
    <summary>
    Responsável por ler os artefatos do repositório alvo e preencher o template
    de execução sem ultrapassar o limite configurado de caracteres.
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="template_path">Caminho para o arquivo de template worker.md.</param>
    """

    def __init__(self, repo_path: Path, template_path: Path | None = None):
        self.repo_path = Path(repo_path)
        default_template = Path(__file__).resolve().parent / "assets" / "prompts" / "worker.md"
        self.template_path = Path(template_path) if template_path else default_template

    def _read_repo_file(self, relative_path: str) -> str | None:
        """
        <summary>
        Lê um arquivo relativo à raiz do repositório alvo de forma segura.
        </summary>
        <param name="relative_path">Caminho relativo (ou absoluto dentro do repo) do arquivo.</param>
        <returns>Conteúdo textual do arquivo ou None caso não exista ou seja diretório.</returns>
        """
        candidate = Path(relative_path)
        target = candidate if candidate.is_absolute() else (self.repo_path / candidate)
        if not target.exists() or not target.is_file():
            return None
        return target.read_text(encoding="utf-8", errors="replace")

    def _collect_rules(self, rules_files: list[str]) -> str:
        """
        <summary>
        Carrega e concatena os arquivos de convenções e arquitetura do projeto.
        </summary>
        <param name="rules_files">Lista de caminhos de arquivos de regras configurados.</param>
        <returns>Texto formatado das regras ou aviso padrão caso não existam.</returns>
        """
        sections: list[str] = []
        for rel_path in dict.fromkeys([SPECKIT_CONSTITUTION, *rules_files]):
            content = self._read_repo_file(rel_path)
            if content and content.strip():
                sections.append(f"### Arquivo de Regra: {rel_path}\n{content.strip()}")
        return "\n\n".join(sections) if sections else "Nenhuma regra adicional especificada."

    def _collect_context_files(self, context_files: list[str], budget_chars: int) -> str:
        """
        <summary>
        Carrega os arquivos relevantes da tarefa respeitando o orçamento disponível de caracteres.
        </summary>
        <param name="context_files">Lista de arquivos indicados na tarefa.</param>
        <param name="budget_chars">Quantidade máxima de caracteres permitida para o bloco de contexto.</param>
        <returns>Blocos de código/texto formatados dentro do limite estipulado.</returns>
        """
        if not context_files:
            return "Nenhum arquivo de contexto pré-carregado. Explore apenas o estritamente necessário."

        sections: list[str] = []
        used_chars = 0

        for rel_path in context_files:
            content = self._read_repo_file(rel_path)
            if content is None:
                sections.append(f"### Arquivo: {rel_path}\n[Arquivo ainda não existe — será criado se necessário]")
                continue

            header = f"### Arquivo: {rel_path}\n```\n"
            footer = "\n```"
            remaining = budget_chars - used_chars - len(header) - len(footer)

            if remaining <= 100:
                sections.append(f"### Arquivo: {rel_path}\n[Omitido para preservar orçamento de contexto]")
                continue

            if len(content) > remaining:
                truncated = content[:remaining] + "\n... [conteúdo truncado pelo orçamento de contexto]"
                block = f"{header}{truncated}{footer}"
            else:
                block = f"{header}{content}{footer}"

            sections.append(block)
            used_chars += len(block)

        return "\n\n".join(sections)

    def build(self, task: Task, config: RunConfig, previous_error: str = "") -> str:
        """
        <summary>
        Constrói o prompt completo e enxuto para uma tentativa de execução da tarefa.
        </summary>
        <param name="task">Tarefa canônica a ser executada.</param>
        <param name="config">Configuração operacional contendo regras e orçamento de caracteres.</param>
        <param name="previous_error">Log sanitizado de erro da tentativa anterior, se houver.</param>
        <returns>Prompt final pronto para envio ao agente CLI.</returns>
        """
        template = self.template_path.read_text(encoding="utf-8")
        environment = (
            "Ambiente Windows. Use as ferramentas de leitura e edição do agente. "
            "Se o terminal usar PowerShell, use Get-ChildItem, Get-Content -Encoding utf8 "
            "e New-Item -ItemType Directory -Force no lugar de opções específicas do Bash."
            if os.name == "nt"
            else "Use a sintaxe do shell disponível para executar comandos."
        )
        template = template.replace("{execution_environment}", environment)
        rules_text = self._collect_rules(config.rules_files)
        constraints_text = (
            "\n".join(f"- {c}" for c in task.constraints)
            if task.constraints
            else "- Nenhuma restrição específica além das regras do projeto."
        )
        error_text = (
            f"A tentativa anterior falhou com o seguinte erro:\n```\n{previous_error.strip()}\n```"
            if previous_error.strip()
            else "Primeira tentativa (sem erros anteriores)."
        )

        # Reserva orçamento fixo para instruções, regras e erro; destina o restante aos arquivos
        overhead = len(template) + len(rules_text) + len(task.objective) + len(constraints_text) + len(error_text)
        files_budget = max(1000, config.max_context_chars - overhead)
        context_text = self._collect_context_files(task.context_files, files_budget)

        return (
            template.replace("{rules}", rules_text)
            .replace("{task_id}", task.id)
            .replace("{title}", task.title)
            .replace("{objective}", task.objective)
            .replace("{constraints}", constraints_text)
            .replace("{context}", context_text)
            .replace("{previous_error}", error_text)
        )
