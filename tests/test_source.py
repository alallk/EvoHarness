"""
<summary>
Testes unitários para o adaptador de fontes de entrada (adapters/source.py).
Valida a conversão de demandas via CLI, arquivos YAML genéricos e diretórios
do Spec Kit para a lista canônica de objetos Task.
</summary>
"""

from pathlib import Path
import pytest
from adapters.source import from_cli, from_speckit, from_yaml
from adapters.speckit_batch import plan_speckit_batch


def test_speckit_strict_ignores_marker_legends(tmp_path):
    checklist = tmp_path / "tasks.md"
    original = (
        "## Setup\n- [ ] T001 Prepare project\n\n## Notes\n"
        "- [P] = independent task\n- [Story] maps a task to a user story\n"
    )
    checklist.write_text(original, encoding="utf-8")
    assert [task.id for task in plan_speckit_batch(checklist, size=1, strict=True)] == ["T001"]
    assert checklist.read_text(encoding="utf-8") == original


def test_speckit_strict_rejects_malformed_checkbox(tmp_path):
    checklist = tmp_path / "tasks.md"
    checklist.write_text("- [xx] T001 Prepare project\n", encoding="utf-8")
    with pytest.raises(ValueError, match="checkbox fora do formato"):
        plan_speckit_batch(checklist, size=1, strict=True)


def test_from_cli_creates_single_task() -> None:
    """
    <summary>
    Verifica se from_cli gera corretamente uma tarefa única e rejeita objetivos vazios.
    </summary>
    """
    tasks = from_cli("Implementar filtro de busca", ["src/search.py"], "pytest -k search")
    assert len(tasks) == 1
    assert tasks[0].id == "T01"
    assert tasks[0].context_files == ["src/search.py"]
    assert tasks[0].acceptance_cmd == "pytest -k search"

    with pytest.raises(ValueError):
        from_cli("   ")


def test_from_yaml_loads_generic_backlog(tmp_path: Path) -> None:
    """
    <summary>
    Valida o carregamento de tarefas a partir de um arquivo YAML neutro.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    yaml_file = tmp_path / "tasks.yaml"
    yaml_file.write_text(
        """
tasks:
  - id: T10
    title: Criar modelo de usuário
    objective: Criar dataclass User com validação de e-mail
    context_files:
      - src/models.py
    acceptance_cmd: pytest tests/test_models.py
    constraints:
      - Sem dependências externas
  - objective: Adicionar rota de perfil
""",
        encoding="utf-8",
    )

    tasks = from_yaml(yaml_file)
    assert len(tasks) == 2
    assert tasks[0].id == "T10"
    assert tasks[0].constraints == ["Sem dependências externas"]
    assert tasks[1].id == "T02"
    assert tasks[1].title == "Adicionar rota de perfil"


def test_from_speckit_extracts_unchecked_tasks_and_context(tmp_path: Path) -> None:
    """
    <summary>
    Garante que from_speckit ignore itens já concluídos ([x]), extraia apenas itens
    pendentes ([ ]), anexe spec.md/plan.md existentes e capture caminhos entre crases.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    feature_dir = tmp_path / "001-auth"
    feature_dir.mkdir()
    (feature_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
    (feature_dir / "tasks.md").write_text(
        """
# Tasks
- [x] **T01**: Tarefa já concluída anteriormente
- [ ] **T02**: Implementar validação JWT em `src/auth/jwt.py` e `tests/test_jwt.py`
- [ ] T03 Criar middleware de autenticação em `src/middleware.py`
""",
        encoding="utf-8",
    )

    tasks = from_speckit(feature_dir, default_verify_cmd="pytest")
    assert len(tasks) == 2

    assert tasks[0].id == "T02"
    assert "src/auth/jwt.py" in tasks[0].context_files
    assert "tests/test_jwt.py" in tasks[0].context_files
    assert any(path.endswith("spec.md") for path in tasks[0].context_files)
    assert tasks[0].acceptance_cmd == "pytest"

    assert tasks[1].id == "T03"
    assert any(path.endswith("src/middleware.py") for path in tasks[1].context_files)


def test_batch_skips_completed_items_and_rejects_cycles(tmp_path):
    path = tmp_path / "tasks.md"
    path.write_text(
        "#### T-010: Preparar\n- [x] Criar estrutura\n- [ ] Configurar servidor\n"
        "#### T-020: Testar\n- [x] Criar base\n"
        "T-020 -> T-010\n",
        encoding="utf-8",
    )

    tasks = plan_speckit_batch(path, size=10, verify_cmd="npm test")
    assert [(task.id, task.objective, task.acceptance_cmd) for task in tasks] == [
        ("T-010", "Preparar\n- Configurar servidor", "npm test"),
    ]
    path.write_text("- [ ] T01 Um\n- [ ] T02 Dois\nT01 -> T02\nT02 -> T01\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Dependências circulares"):
        plan_speckit_batch(path, size=1)
