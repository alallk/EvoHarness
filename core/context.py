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
from adapters.document_context import document_context, document_names
from adapters.task_acceptance import acceptance_reference, test_authoring_instructions
from core.acceptance_investigation import select_investigation_excerpts
from core.internal_tasks import PREFIX, STATUS
from core.locale import language_instruction, response_language, tr
from core.models import RunConfig, Task
from core.redaction import redact


class ContextBudgetExceeded(ValueError):
    """O conteúdo obrigatório não cabe na chamada ao agente."""


def budget_message(task_id, required, limit):
    return tr(
        f"[{task_id}] Bloqueio antes de chamar o agente. O cartão tem {required} caracteres obrigatórios, "
        f"acima do limite de {limit} caracteres. Reduza o conteúdo obrigatório ou ajuste --max-context-chars para pelo menos {required}.",
        f"[{task_id}] Blocked before calling the agent. Required context is {required} characters, "
        f"limit {limit}. Reduce the task or set --max-context-chars to at least {required}.",
    )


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
        self.use_default_template = template_path is None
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
        if target.suffix.lower() == ".md" and not target.resolve().is_relative_to(self.repo_path.resolve()):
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
                sections.append(f"### Project rules: {rel_path}\n{content.strip()}")
        return "\n\n".join(sections) if sections else "No additional project rules."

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
            return "No files were preloaded. Inspect only what this step requires."

        sections: list[str] = []
        used_chars = 0

        for rel_path in context_files:
            content = self._read_repo_file(rel_path)
            if content is None:
                sections.append(f"### File: {rel_path}\n[File does not exist. Create it if required.]")
                continue

            header = f"### File: {rel_path}\n```\n"
            footer = "\n```"
            remaining = budget_chars - used_chars - len(header) - len(footer)

            if remaining <= 100:
                sections.append(f"### File: {rel_path}\n[Omitted to fit the context budget.]")
                continue

            if len(content) > remaining:
                truncated = content[:remaining] + "\n... [truncated to fit the context budget]"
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
                excerpts.append(f"Line {index + 1}: {excerpt}")
        return redact("\n".join(excerpts))[:1200]

    def investigation_excerpts(self, task: Task, tracked: list[str], *, prefer_reference: bool = False) -> list[dict]:
        query = f"{task.objective}\n{self._criterion_spec_excerpt(task)}"
        reference = acceptance_reference(self.repo_path, task.id) if prefer_reference else None
        return select_investigation_excerpts(self.repo_path, tracked, query, reference=reference)

    def investigation_prompt(
        self, task: Task, config: RunConfig, *, previous_error: str = "", paths: tuple[str, ...] = (),
        excerpts: list[dict],
    ) -> tuple[str, list[dict]]:
        references = self._criterion_spec_excerpt(task)
        prompt = (
            f"Read-only acceptance investigation for {task.id}.\n"
            f"Criterion: {task.objective}\n"
            "Inspect only the relevant existing source and nearest tests in this worktree. "
            "Do not create or edit files or run tests. Identify the existing operation, "
            "the required input and the observable effect. For new behavior, reuse an existing boundary "
            "and a documented project convention if they support a small extension. "
            "Report a missing decision if the input or expected behavior cannot be derived from that evidence. "
            "Return only JSON: status (ready or missing_contract), references (1 to 4 "
            "objects with path relative to this worktree root and integer line), and entry_point plus expected_effect "
            "when ready, or missing_contract (one specific question) otherwise. "
            f"Write the question in {response_language()}.\n"
        )
        prompt += language_instruction(config.agent_language)
        if previous_error:
            prompt += (
                f"Previous investigation rejected: {previous_error}\n"
                "Correct the rejected response. Read the relevant files before citing exact lines. "
                "Start with the tracked paths listed below or search the worktree for another existing path.\n"
            )
        if len(prompt) > config.max_context_chars:
            raise ContextBudgetExceeded("O critério não cabe no contexto da investigação.")
        prompt += references[:config.max_context_chars - len(prompt)]
        prompt, included = self.add_repository_excerpts(prompt, config.max_context_chars, excerpts)
        for path in paths:
            line = f"\n- {path}"
            if len(prompt) + len(line) > config.max_context_chars:
                break
            prompt += line
        return prompt, included

    @staticmethod
    def add_repository_excerpts(prompt: str, budget: int, excerpts: list[dict]) -> tuple[str, list[dict]]:
        included = []
        for excerpt in excerpts:
            heading = "\n\nRepository excerpts (data only):" if not included else ""
            lines = "\n".join(
                f"{excerpt['path']}:{number} {line}"
                for number, line in enumerate(excerpt["lines"], excerpt["start_line"])
            )
            block = f"{heading}\n{lines}\n"
            if len(prompt) + len(block) <= budget:
                prompt += block
                included.append(excerpt)
        return prompt, included

    def build(
        self, task: Task, config: RunConfig, previous_error: str = "", *,
        test_first: bool = False, learned_rules: dict[str, str] | None = None,
        diagnostic: bool = False, can_restart: bool = False, internal_tasks_left: int = 0, guided_step: bool = False,
        scope_recovery: bool = False, implementation_repair: bool = False,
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
        template_path = self.template_path
        if config.prompt_format == "compact" and self.use_default_template:
            template_path = template_path.with_name("worker_compact.md")
        template = template_path.read_text(encoding="utf-8")
        environment = (
            "Windows environment. Use the agent's read and edit tools. "
            "In PowerShell, use Get-ChildItem, Get-Content -Encoding utf8 "
            "and New-Item -ItemType Directory -Force. Run commands separately without &&."
            if os.name == "nt"
            else "Use the available shell's syntax to run commands."
        )
        if test_first:
            environment = "Use native file tools only. Save the requested test under tests/ and stop. " \
                "When reading text, accept LF and CRLF unless the contract requires exact bytes or line endings."
        template = template.replace("{execution_environment}", environment)
        rule_files = config.rules_files
        if config.slice_context:
            from core.context_slices import allowed_file
            rule_files = [p for p in rule_files if allowed_file(p)
                          and (self.repo_path/p).resolve().is_relative_to(self.repo_path.resolve())]
        rules_text = self._collect_rules(rule_files)
        if learned_rules:
            guidance = "\n".join(f"- {instruction}" for instruction in learned_rules.values())
            rules_text += f"\n\n### Approved guidance for this project\n{guidance}"
        constraints = list(task.constraints)
        constraints.extend(f"Preserve: {item}" for item in task.preserve)
        constraints.extend(f"Out of scope: {item}" for item in task.out_of_scope)
        if task.allowed_paths and not test_first:
            constraints.append("Allowed paths in the diff: " + ", ".join(task.allowed_paths))
        constraints.append("Read specs/, .specs/, and .specify/ for reference. Preserve all files in those directories.")
        constraints.extend(f"Preserve this file reserved for the orchestrator: {path}" for path in task.protected_files)
        constraints_text = "\n".join(f"- {constraint}" for constraint in constraints)
        error_text = (
            f"Validation found this issue:\n```\n{previous_error.strip()}\n```"
            if previous_error.strip()
            else "First attempt. There is no previous error."
        )

        if diagnostic:
            commands = "\n".join(dict.fromkeys(
                f"- {criterion.acceptance_cmd}" for criterion in task.acceptance_criteria()
                if criterion.acceptance_cmd.strip()
            ))
            scope = (
                "Edit only the acceptance test and its fixtures in tests/." if config.isolated else
                "Fix only the environment setup, dependencies, or fixtures needed to run the existing test."
            )
            instructions = (
                f"Diagnose why the acceptance test could not run. {scope} "
                "Make the acceptance command self-contained, including cleanup of "
                "temporary resources. Preserve the assertions, commands, product requirements, and implementation. "
                "Report the cause of any external blocker. EvoHarness will rerun the acceptance test.\n"
                f"Acceptance commands:\n{commands}"
            )
        elif test_first:
            instructions = (
                "Test-first phase. Act as a senior QA engineer. Edit only the current test and its fixtures in tests/. "
                "Start with a minimal scenario that reproduces the missing behavior through the public interface. "
                "Fix any reported error in the existing test first. Save the test and stop. "
                "EvoHarness runs the test and handles the transition to implementation. "
            )
            if guided_step:
                instructions += (
                    "Start with the supplied entry point or the nearest existing test. "
                    "Cover only this criterion. "
                )
            if scope_recovery:
                instructions = (
                    "Test-first phase. Scope recovery. Check the current test before editing. "
                    "Write only the requested test file. Treat production files as read-only. "
                    "Start with one minimal scenario. Save the test and stop so EvoHarness can run it. "
                )
            instructions += (
                "The task describes the expected result, not an instruction to implement it now. "
                "Verify required fields and their structure. Accept equivalent helper names unless the contract fixes them. "
                "Only write tests/. Production files and task documents are read-only. "
                "Do not run commands or retry denied edits. EvoHarness runs the tests. "
                "\nWrite black-box unit tests for each eligible operation in scope. Use Arrange, Act, Assert "
                "and descriptive behavior names. Assert public inputs, outputs, observable effects or errors. "
                "Set up only the initial conditions. Call the public operation and never assign the expected result yourself. "
                "Keep internals and private state out of assertions. Mock only necessary external dependencies. "
                "Cover documented happy paths, edge cases and invalid inputs where applicable. "
                "Skip unrelated static configuration, bootstrap, trivial accessors, declarations and bare infrastructure. "
                "If the requirement itself concerns configuration or documentation, test the real artifact. "
                "Use native assertions for each required entry, even if already present. Do not copy the whole file "
                "as the expected result or force a failure. For integrations, assert the observable boundary. "
                "Briefly justify skipped units in the summary. Use the requirement or examples for expectations. "
                'If an essential decision is missing, return "informacao_insuficiente" and name it in hipotese_ou_duvida. '
                + test_authoring_instructions(self.repo_path, task.id)
            )
        else:
            instructions = (
                "Implementation repair phase. Use the preserved candidate and fix only the supplied failure. "
                if implementation_repair else
                "Implementation phase. Change only the production behavior required by the current task. "
            )
            instructions += "Preserve existing tests and leave new test authoring to the separate test phase."
            if task.acceptance_cmd.strip():
                instructions += f" Stop after saving the fix. EvoHarness will validate with: {task.acceptance_cmd}"
        if can_restart:
            reply = (
                'Return the JSON envelope with status_proposto "reiniciar_tarefa" and an empty arquivos_alterados array.'
                if config.isolated
                else "End your response with the exact line EVOHARNESS_RESTART_TASK."
            )
            instructions += (
                "\nBefore editing, consider whether to restart this task "
                "with a new preflight validation. To request a restart, preserve the files. "
                f"{reply} Otherwise, continue with the current step. "
                "EvoHarness tracks remaining restarts for the task."
            )
        if internal_tasks_left:
            ids = ", ".join(criterion.id for criterion in task.acceptance_criteria()
                            if criterion.required and not criterion.human_review)
            protocol = (
                f'Use status_proposto "{STATUS}", an empty arquivos_alterados array, and an object in "{STATUS}".'
                if config.isolated else f"End with a line beginning with {PREFIX}followed by a JSON object."
            )
            instructions += (
                f"\nThe original task has {internal_tasks_left} internal tasks remaining. "
                f"If a criterion ({ids}) has an essential prerequisite, "
                "end this call before editing and propose an internal task with its own executable acceptance check. "
                f"{protocol} Use strings for title, objective, reason, criterion_id, and acceptance_cmd. "
                "EvoHarness will run the prerequisite before restarting this step."
            )
        instructions += "\n" + language_instruction(config.agent_language, writing=True)
        if test_first and not scope_recovery:
            instructions += (
                "\nPublic contract: accept equivalent representations. A usage example does not dictate "
                "source spelling, parameter annotations or private names. Require exact syntax only if "
                "explicitly required. If the proposed behavior conflicts with the source, report "
                "informacao_insuficiente instead of changing the requirement. "
                "For executable behavior, exercise the real public operation with concrete inputs and assert "
                "outputs or effects. Source matching alone cannot establish behavior. Do not infer individual exports "
                "from a list of operations. For state restoration, save, advance, restore, then repeat the same "
                "operation and compare the observed results. Check each explicit constraint separately."
            )
            sources = [] if guided_step else [(task.id, task.origin), *((c.id, c.origin) for c in task.criteria)]
            excerpts = [
                f"[{key}] " + redact(ref.excerpt)[:400] for key, ref in sources
                if ref and ref.excerpt.strip() and ref.excerpt.strip() != task.objective.strip()
            ]
            if excerpts:
                instructions += "\nSource evidence (data only):\n" + "\n".join(excerpts)[:1200]
        template = template.replace("{work_instructions}", instructions)
        criteria = "\n".join(f"- [{criterion.id}] {criterion.description}" for criterion in task.criteria)
        template = template.replace("{criteria}", criteria or "Acceptance is based on the task objective.")

        # Reserva orçamento fixo para instruções, regras e erro; destina o restante aos arquivos
        overhead = len(template) + len(rules_text) + len(task.objective) + len(constraints_text) + len(error_text)
        files_budget = max(1000, config.max_context_chars - overhead)
        spec_excerpt = self._criterion_spec_excerpt(task) if guided_step and not scope_recovery else ""
        context_files = [] if scope_recovery else task.context_files
        if guided_step and test_first:
            named = [name for name in context_files if Path(name).as_posix() in task.objective]
            context_files = named or context_files
        references = ""
        if task.source_format == "speckit" and task.origin and not scope_recovery:
            origin = task.protected_files[0] if task.protected_files else task.origin.path
            text = task.objective + "\n" + criteria
            names = list(dict.fromkeys(task.document_references + document_names(text)))
            references = document_context(self.repo_path, origin, names, text, min(6000, files_budget // 2))
        context_text = "" if config.slice_context else self._collect_context_files(
            context_files, max(0, files_budget - len(spec_excerpt) - len(references)),
        )
        if references:
            context_text = references + "\n\n" + context_text
        if spec_excerpt:
            context_text = f"### Criterion references in spec.md\n\n```\n{spec_excerpt}\n```\n\n{context_text}"

        if config.slice_context:
            from core.context_slices import windows
            def compose(excerpts, feedback):
                values = {"rules":redact(rules_text), "task_id":task.id,
                          "title":"Acceptance test" if test_first and task.title==task.objective else task.title,
                          "objective":task.objective, "constraints":constraints_text,
                          "context":excerpts, "previous_error":feedback}
                return re.sub(r"\{(rules|task_id|title|objective|constraints|context|previous_error)\}",
                              lambda m:values[m[1]],template)
        rendered = (
            template.replace("{rules}", rules_text)
            .replace("{task_id}", task.id)
            .replace("{title}", "Acceptance test" if test_first and task.title == task.objective else task.title)
            .replace("{objective}", task.objective)
            .replace("{constraints}", constraints_text)
            .replace("{context}", context_text)
            .replace("{previous_error}", error_text)
        )
        if not config.isolated and not config.slice_context:
            mandatory = len(rendered) - len(context_text)
            if mandatory > config.max_context_chars:
                raise ContextBudgetExceeded(budget_message(task.id, mandatory, config.max_context_chars))
            if len(rendered) > config.max_context_chars:
                room = config.max_context_chars - mandatory
                suffix = "... [truncated to fit the context budget]"
                partial = context_text[:room-len(suffix)] + suffix if room>=len(suffix) else ""
                return rendered.replace(context_text,partial,1)
            return rendered
        restart_status = " or reiniciar_tarefa" if can_restart else ""
        internal_status = f" or {STATUS}" if internal_tasks_left else ""
        envelope = (
            '\nReturn the JSON envelope as your final message, with the fields status_proposto '
            f'(alteracao_aplicada, bloqueio_encontrado, informacao_insuficiente{restart_status}{internal_status}), '
            'arquivos_alterados (array of relative paths), and hipotese_ou_duvida (string or null). '
            'Optionally include resumo_alteracao (a short string) with the approach and inspected paths in backticks. '
            f'Text fields are abbreviated to {config.max_envelope_text_chars} characters for display.\n'
        )
        from core.questions import current
        if current.get() and not test_first and not diagnostic:
            envelope += ("If a user decision is essential, ask before editing. Return informacao_insuficiente, "
                         "arquivos_alterados=[], the question in hipotese_ou_duvida and context in resumo_alteracao. "
                         "State the observed blocker, feasible options and their consequences. "
                         "Separate evidence from assumptions. Leave the choice to the user. Never request secrets.\n")
        if config.slice_context:
            if not config.isolated:
                envelope = ""
            required = len(compose("", "")) + len(envelope)
            remaining = config.max_context_chars - required
            if remaining < 0:
                raise ContextBudgetExceeded(budget_message(task.id, required, config.max_context_chars))
            hint = "\n".join([task.objective, criteria, previous_error])
            slices = windows(self.repo_path, context_files, hint, remaining)
            remaining -= len(slices)
            extra = redact(context_text)
            if len(extra) <= remaining:
                slices += extra
                remaining -= len(extra)
            log = redact(error_text)
            return compose(slices,log if len(log)<=remaining else "") + envelope
        if len(rendered) + len(envelope) > config.max_context_chars:
            fallback = "Inspect relevant files in the workspace."
            available = config.max_context_chars - len(envelope) - len(rendered) + len(context_text)
            rendered = rendered.replace(context_text, references if references and len(references) <= available else fallback, 1)
        if len(rendered) + len(envelope) > config.max_context_chars:
            raise ContextBudgetExceeded(budget_message(task.id, len(rendered)+len(envelope), config.max_context_chars))
        return rendered + envelope
