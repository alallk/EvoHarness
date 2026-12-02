"""
<summary>
Adaptadores de entrada de demandas para o EvoHarness.
Converte diferentes formatos de origem (CLI avulsa, backlog YAML neutro ou
estrutura do Spec Kit) para a lista canônica de objetos Task.
</summary>
"""

import re
from pathlib import Path
import yaml
from core.models import Task


def from_cli(objective: str, files: list[str] | None = None, verify_cmd: str = "") -> list[Task]:
    """
    <summary>
    Cria uma única tarefa canônica a partir de parâmetros passados diretamente via CLI.
    </summary>
    <param name="objective">Descrição do objetivo da tarefa.</param>
    <param name="files">Lista opcional de caminhos de arquivos relevantes.</param>
    <param name="verify_cmd">Comando shell opcional de validação.</param>
    <returns>Lista contendo um único objeto Task.</returns>
    """
    clean_obj = objective.strip()
    if not clean_obj:
        raise ValueError("O objetivo da tarefa via CLI não pode ser vazio.")

    return [
        Task(
            id="T01",
            title=clean_obj[:60],
            objective=clean_obj,
            context_files=list(files) if files else [],
            acceptance_cmd=verify_cmd,
        )
    ]


def from_yaml(yaml_path: Path) -> list[Task]:
    """
    <summary>
    Carrega uma lista de tarefas a partir de um arquivo YAML genérico independente de metodologia.
    </summary>
    <param name="yaml_path">Caminho para o arquivo YAML contendo a chave raiz 'tasks'.</param>
    <returns>Lista de objetos Task extraídos do arquivo.</returns>
    """
    path = Path(yaml_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo YAML de tarefas não encontrado: {path}")

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw_tasks = data.get("tasks", [])
    if not isinstance(raw_tasks, list):
        raise ValueError("A chave 'tasks' no arquivo YAML deve ser uma lista.")

    tasks: list[Task] = []
    for idx, item in enumerate(raw_tasks, start=1):
        if not isinstance(item, dict) or "objective" not in item:
            raise ValueError(f"Item {idx} no YAML inválido: campo obrigatório 'objective' ausente.")

        tasks.append(
            Task(
                id=str(item.get("id", f"T{idx:02d}")),
                title=str(item.get("title", item["objective"][:60])),
                objective=str(item["objective"]).strip(),
                context_files=[str(f) for f in item.get("context_files", [])],
                acceptance_cmd=str(item.get("acceptance_cmd", "")),
                constraints=[str(c) for c in item.get("constraints", [])],
            )
        )
    return tasks


def from_speckit(feature_dir: Path, default_verify_cmd: str = "") -> list[Task]:
    """
    <summary>
    Extrai tarefas pendentes (checkboxes desmarcados) de um diretório de feature do Spec Kit,
    anexando spec.md e plan.md como contexto compartilhado e detectando arquivos citados.
    </summary>
    <param name="feature_dir">Diretório da feature contendo tasks.md (e opcionalmente spec.md/plan.md).</param>
    <param name="default_verify_cmd">Comando padrão de validação aplicado às tarefas extraídas.</param>
    <returns>Lista de objetos Task prontos para execução isolada.</returns>
    """
    base = Path(feature_dir)
    tasks_md = base if base.is_file() else base / "tasks.md"
    base = tasks_md.parent
    if not tasks_md.exists():
        raise FileNotFoundError(f"Arquivo tasks.md não encontrado em: {base}")

    shared_context = [
        p.as_posix() for p in (base / "spec.md", base / "plan.md") if p.exists()
    ]

    tasks: list[Task] = []
    checkbox_pattern = re.compile(
        r"^\s*-\s*\[\s*\]\s*(?:\*\*(?P<id>T\d+)\*\*:?\s*|(?P<id_plain>T\d+):?\s+)?(?P<desc>.+)$"
    )
    file_pattern = re.compile(r"`([^`]+\.[a-zA-Z0-9]+)`")

    for line in tasks_md.read_text(encoding="utf-8").splitlines():
        match = checkbox_pattern.match(line)
        if not match:
            continue

        task_id = match.group("id") or match.group("id_plain") or f"T{len(tasks) + 1:02d}"
        desc = match.group("desc").strip()
        mentioned_files = file_pattern.findall(desc)
        combined_files = list(dict.fromkeys(shared_context + mentioned_files))

        tasks.append(
            Task(
                id=task_id,
                title=desc[:60],
                objective=desc,
                context_files=combined_files,
                acceptance_cmd=default_verify_cmd,
            )
        )

    return tasks