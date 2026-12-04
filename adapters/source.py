"""
<summary>
Adaptadores de entrada de demandas para o EvoHarness.
Converte diferentes formatos de origem (CLI avulsa, backlog YAML neutro ou
estrutura do Spec Kit) para a lista canônica de objetos Task.
</summary>
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
import yaml
from adapters.protected_paths import preserve_specifications
from core.models import AcceptanceCriterion, SourceReference, Task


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
            origin=SourceReference("--task"),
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
    if not isinstance(data, dict):
        raise ValueError("O backlog YAML deve conter um mapa com a chave 'tasks'.")
    raw_tasks = data.get("tasks", [])
    if not isinstance(raw_tasks, list):
        raise ValueError("A chave 'tasks' no arquivo YAML deve ser uma lista.")

    tasks: list[Task] = []
    for idx, item in enumerate(raw_tasks, start=1):
        if not isinstance(item, dict) or "objective" not in item:
            raise ValueError(f"Item {idx} no YAML inválido: campo obrigatório 'objective' ausente.")
        if not isinstance(item["objective"], str) or not item["objective"].strip():
            raise ValueError(f"Item {idx} no YAML exige um objetivo textual.")

        location = f"tasks[{idx - 1}]"
        origin = SourceReference(str(path), location)
        lists = {}
        for name in ("context_files", "constraints", "preserve", "out_of_scope"):
            values = item.get(name, [])
            if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
                raise ValueError(f"{location}.{name} deve ser uma lista de textos.")
            lists[name] = values
        raw_criteria = item.get("criteria", [])
        if not isinstance(raw_criteria, list):
            raise ValueError(f"{location}.criteria deve ser uma lista.")
        criteria = []
        seen_ids = set()
        for position, criterion in enumerate(raw_criteria):
            reference = f"{location}.criteria[{position}]"
            if not isinstance(criterion, dict):
                raise ValueError(f"{reference} deve conter id e description.")
            criterion_id = criterion.get("id")
            description = criterion.get("description")
            command = criterion.get("acceptance_cmd", "")
            if (
                not isinstance(criterion_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", criterion_id)
                or not isinstance(description, str) or not description.strip()
                or not isinstance(command, str)
            ):
                raise ValueError(f"{reference} exige id e description válidos e acceptance_cmd textual, se informado.")
            if criterion_id.casefold() in seen_ids:
                raise ValueError(f"{location}: critério duplicado: {criterion_id}.")
            seen_ids.add(criterion_id.casefold())
            criteria.append(AcceptanceCriterion(
                criterion_id, description.strip(), command.strip(), SourceReference(str(path), reference),
            ))

        tasks.append(
            Task(
                id=str(item.get("id", f"T{idx:02d}")),
                title=str(item.get("title", item["objective"][:60])),
                objective=str(item["objective"]).strip(),
                acceptance_cmd=str(item.get("acceptance_cmd", "")),
                origin=origin,
                criteria=criteria,
                **lists,
            )
        )
    return tasks


def resolve_speckit_tasks(repo: Path) -> Path:
    """Resolve o tasks.md ativo com o script do próprio Spec Kit."""
    scripts = repo / ".specify" / "scripts"
    python_script = scripts / "python" / "check_prerequisites.py"
    powershell_script = scripts / "powershell" / "check-prerequisites.ps1"
    if python_script.is_file():
        command = [sys.executable, "-B", str(python_script), "--json", "--paths-only"]
    elif powershell_script.is_file() and (shell := shutil.which("pwsh") or shutil.which("powershell")):
        command = [shell, "-NoProfile", "-File", str(powershell_script), "-Json", "-PathsOnly"]
    else:
        raise FileNotFoundError("Script de descoberta do Spec Kit indisponível. Informe --speckit <caminho>.")

    try:
        with preserve_specifications(repo):
            result = subprocess.run(
                command, cwd=repo, capture_output=True, encoding="utf-8-sig", errors="replace", timeout=30
            )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("A descoberta do Spec Kit excedeu 30 segundos.") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ValueError(f"Falha ao localizar a feature do Spec Kit: {detail}")

    try:
        paths = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("O script do Spec Kit não retornou JSON válido.") from exc
    task_path = paths.get("TASKS") if isinstance(paths, dict) else None
    if not isinstance(task_path, str) or not task_path.strip():
        raise ValueError("O script do Spec Kit não retornou o caminho TASKS.")
    feature_path = paths.get("FEATURE_DIR")
    if not isinstance(feature_path, str) or not feature_path.strip():
        raise ValueError("O script do Spec Kit não retornou FEATURE_DIR. Informe --speckit <caminho>.")
    feature = (repo / feature_path).resolve()
    tasks = (repo / task_path).resolve()
    roots = {repo.resolve(), *((repo / name).resolve() for name in ("specs", ".specs", ".specify"))}
    if feature in roots or tasks != feature / "tasks.md":
        raise ValueError(
            f"O Spec Kit indicou {tasks} fora da lista de tarefas da feature. "
            "Informe --speckit <caminho> com o tasks.md da feature."
        )
    if not tasks.is_file():
        raise FileNotFoundError(f"Arquivo de tarefas indicado pelo Spec Kit não encontrado: {tasks}")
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
    tasks_md = speckit_tasks_file(feature_dir)
    base = tasks_md.parent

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


def speckit_tasks_file(path: Path) -> Path:
    """Aceita o arquivo de tarefas ou o diretório da feature."""
    path = Path(path)
    tasks = path / "tasks.md" if path.is_dir() else path
    if not tasks.is_file():
        raise FileNotFoundError(f"Arquivo de tarefas do Spec Kit não encontrado: {tasks}")
    return tasks
