"""
<summary>
Construtor de contexto isolado do EvoHarness.
Monta o prompt limpo a cada tentativa combinando o template worker.md,
regras do projeto, especificações da tarefa, arquivos de contexto relevantes
e o feedback de erro da tentativa anterior dentro do orçamento de caracteres.
</summary>
"""

import os
import re
from pathlib import Path
from adapters.task_acceptance import test_authoring_instructions
from core.internal_tasks import PREFIX, STATUS
from core.models import RunConfig, Task
from core.redaction import redact


class ContextBudgetExceeded(ValueError):
    """O conteúdo obrigatório não cabe na chamada ao agente."""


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
        for rel_path in dict.fromkeys(rules_files):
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

    def _criterion_spec_excerpt(self, task: Task) -> str:
        references = re.findall(r"\b(?:[A-Z]{2,4}-\d{2,}|Regra \d+)\b", task.objective)
        if not references or task.origin is None:
            return ""
        origin = self.repo_path / (task.protected_files[0] if task.protected_files else task.origin.path)
        spec = origin.with_name("spec.md").resolve()
        if not spec.is_relative_to(self.repo_path.resolve()):
            return ""
        content = self._read_repo_file(str(spec))
        if not content:
            return ""
        lines = content.splitlines()
        excerpts = []
        for index, line in enumerate(lines):
            if any(re.search(rf"^(?:#+ |[-*] (?:\*\*)?){re.escape(ref)}\b", line) for ref in references):
                excerpt = line
                if line.startswith("#") and index + 1 < len(lines) and lines[index + 1].startswith("- "):
                    excerpt += "\n" + lines[index + 1]
                excerpts.append(f"Linha {index + 1}: {excerpt}")
        return redact("\n".join(excerpts))[:1200]

    def build(
        self, task: Task, config: RunConfig, previous_error: str = "", *,
        test_first: bool = False, learned_rules: dict[str, str] | None = None,
        diagnostic: bool = False, can_restart: bool = False, internal_tasks_left: int = 0, guided_step: bool = False,
    ) -> str:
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
            "e New-Item -ItemType Directory -Force. Execute comandos separadamente, sem &&."
            if os.name == "nt"
            else "Use a sintaxe do shell disponível para executar comandos."
        )
        template = template.replace("{execution_environment}", environment)
        rules_text = self._collect_rules(config.rules_files)
        if learned_rules:
            guidance = "\n".join(f"- {instruction}" for instruction in learned_rules.values())
            rules_text += f"\n\n### Orientações aprovadas para este projeto\n{guidance}"
        constraints = list(task.constraints)
        constraints.extend(f"Preservar: {item}" for item in task.preserve)
        constraints.extend(f"Fora do escopo: {item}" for item in task.out_of_scope)
        if task.allowed_paths:
            constraints.append("Caminhos permitidos no diff: " + ", ".join(task.allowed_paths))
        constraints.append("Leia specs/, .specs/ e .specify/ como referência. Preserve todos os arquivos dessas pastas.")
        constraints.extend(f"Preserve o arquivo reservado ao orquestrador: {path}" for path in task.protected_files)
        constraints_text = "\n".join(f"- {constraint}" for constraint in constraints)
        if not constraints_text:
            constraints_text = "- Nenhuma restrição específica além das regras do projeto."
        error_text = (
            f"A validação identificou o seguinte problema:\n```\n{previous_error.strip()}\n```"
            if previous_error.strip()
            else "Primeira tentativa (sem erros anteriores)."
        )

        if diagnostic:
            commands = "\n".join(dict.fromkeys(
                f"- {criterion.acceptance_cmd}" for criterion in task.acceptance_criteria()
                if criterion.acceptance_cmd.strip()
            ))
            instructions = (
                "Diagnostique por que o aceite não conseguiu executar. Corrija apenas a preparação "
                "do ambiente, dependências ou fixtures necessárias para executar o teste existente. "
                "Faça a preparação funcionar no próprio comando de aceite, inclusive a limpeza de "
                "recursos temporários. Preserve as asserções, os comandos e os requisitos do produto. "
                "Se houver um impedimento externo, informe a causa. O EvoHarness repetirá o aceite.\n"
                f"Comandos de aceite:\n{commands}"
            )
        elif test_first:
            instructions = (
                "Etapa de teste primeiro. Edite apenas o teste de aceite e suas fixtures em tests/. "
                "Reproduza o requisito ou defeito por uma interface normal do projeto. "
                "O requisito do produto abaixo descreve o que o teste deve verificar. "
                "Se houver um erro da tentativa anterior, corrija primeiro o problema do teste apontado abaixo. "
                "O teste precisa executar e chegar à asserção do comportamento esperado. "
                "Deixe a implementação como está. O EvoHarness executará o teste antes de pedir o reparo. "
                + test_authoring_instructions(self.repo_path, task.id)
            )
        else:
            instructions = (
                "Implemente apenas o comportamento pedido, mantendo os testes de aceite e corrigindo "
                "a causa da falha. Use os padrões e ferramentas da tecnologia do projeto."
            )
            if task.acceptance_cmd.strip():
                instructions += f" O EvoHarness validará com: {task.acceptance_cmd}"
        if can_restart:
            reply = (
                'Responda pelo envelope JSON com status_proposto "reiniciar_tarefa" e arquivos_alterados vazio.'
                if config.isolated
                else "Termine com a linha exata EVOHARNESS_RESTART_TASK como resposta final."
            )
            instructions += (
                "\nAntes de editar, avalie se faz sentido reiniciar a execução desta tarefa "
                "com uma nova validação inicial. Se a resposta for sim, preserve os arquivos. "
                f"{reply} Se a resposta for não, prossiga com a etapa. "
                "O EvoHarness controla quantos reinícios ainda estão disponíveis para a tarefa."
            )
        if internal_tasks_left:
            ids = ", ".join(criterion.id for criterion in task.acceptance_criteria()
                            if criterion.required and not criterion.human_review)
            protocol = (
                f'Use status_proposto "{STATUS}", arquivos_alterados vazio e o campo "{STATUS}" com um objeto.'
                if config.isolated else f"Encerre com uma linha iniciada por {PREFIX}seguida por um objeto JSON."
            )
            instructions += (
                f"\nRestam {internal_tasks_left} atividades internas para a tarefa original. "
                f"Se descobrir um pré-requisito indispensável para um critério ({ids}), "
                "termine a chamada antes de editar e proponha uma atividade com aceite executável próprio. "
                f"{protocol} Use title, objective, reason, criterion_id e acceptance_cmd, todos textuais. "
                "O EvoHarness executará o pré-requisito antes de recomeçar esta atividade."
            )
        template = template.replace("{work_instructions}", instructions)
        criteria = "\n".join(f"- [{criterion.id}] {criterion.description}" for criterion in task.criteria)
        template = template.replace("{criteria}", criteria or "O aceite se refere ao objetivo da tarefa.")

        # Reserva orçamento fixo para instruções, regras e erro; destina o restante aos arquivos
        overhead = len(template) + len(rules_text) + len(task.objective) + len(constraints_text) + len(error_text)
        files_budget = max(1000, config.max_context_chars - overhead)
        spec_excerpt = self._criterion_spec_excerpt(task) if guided_step else ""
        context_text = self._collect_context_files(task.context_files, max(0, files_budget - len(spec_excerpt)))
        if spec_excerpt:
            context_text = f"### Referências do critério em spec.md\n\n```\n{spec_excerpt}\n```\n\n{context_text}"

        rendered = (
            template.replace("{rules}", rules_text)
            .replace("{task_id}", task.id)
            .replace("{title}", task.title)
            .replace("{objective}", task.objective)
            .replace("{constraints}", constraints_text)
            .replace("{context}", context_text)
            .replace("{previous_error}", error_text)
        )
        if not config.isolated:
            return rendered
        restart_status = " ou reiniciar_tarefa" if can_restart else ""
        internal_status = f" ou {STATUS}" if internal_tasks_left else ""
        envelope = (
            '\nTermine com o envelope JSON como sua última mensagem, com os campos status_proposto '
            f'(alteracao_aplicada, bloqueio_encontrado, informacao_insuficiente{restart_status}{internal_status}), '
            'arquivos_alterados (lista de caminhos relativos), resumo_alteracao '
            '(texto de até 500 caracteres) e hipotese_ou_duvida (texto de até 500 caracteres ou null).\n'
        )
        if len(rendered) + len(envelope) > config.max_context_chars:
            rendered = rendered.replace(context_text, "Consulte arquivos relevantes no workspace.", 1)
        if len(rendered) + len(envelope) > config.max_context_chars:
            raise ContextBudgetExceeded("O contexto obrigatório excede max_context_chars.")
        return rendered + envelope
