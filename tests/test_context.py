"""
<summary>
Testes unitários para o construtor de contexto (core/context.py).
Valida a leitura de regras, inclusão de arquivos de contexto, respeito ao orçamento
máximo de caracteres e injeção limpa de feedback de erro de tentativas anteriores.
</summary>
"""

import os
from pathlib import Path
from core.context import ContextBuilder
from core.locale import user_locale
from core.models import RunConfig, Task


def test_context_builder_injects_rules_files_and_error(tmp_path: Path) -> None:
    """
    <summary>
    Verifica se o prompt gerado inclui regras do repositório, conteúdo dos arquivos
    existentes, indicação de arquivos novos e o erro da tentativa anterior.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    rules_file = tmp_path / "AGENTS.md"
    rules_file.write_text("Sempre usar tipagem estrita.", encoding="utf-8")

    target_file = tmp_path / "src" / "calc.py"
    target_file.parent.mkdir(parents=True)
    target_file.write_text("def soma(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")

    config = RunConfig(rules_files=["AGENTS.md"], max_context_chars=16000)
    task = Task(
        id="T05",
        title="Adicionar subtração",
        objective="Criar função subtrai(a, b) em src/calc.py",
        context_files=["src/calc.py", "tests/test_calc.py"],
        constraints=["Não alterar a função soma"],
    )

    builder = ContextBuilder(tmp_path)
    prompt = builder.build(task, config, previous_error="AssertionError: subtrai não encontrada")

    assert "Sempre usar tipagem estrita." in prompt
    assert "[T05] Adicionar subtração" in prompt
    assert "def soma(a: int, b: int) -> int:" in prompt
    assert "[File does not exist. Create it if required.]" in prompt
    assert "Não alterar a função soma" in prompt
    assert "AssertionError: subtrai não encontrada" in prompt


def test_context_builder_respects_budget_truncation(tmp_path: Path) -> None:
    """
    <summary>
    Garante que arquivos maiores que o orçamento configurado sejam truncados
    sem estourar a janela de contexto de modelos locais.
    </summary>
    <param name="tmp_path">Diretório temporário fornecido pela fixture do pytest.</param>
    """
    big_file = tmp_path / "giant.txt"
    big_file.write_text("A" * 10000, encoding="utf-8")

    config = RunConfig(max_context_chars=2500)
    task = Task(
        id="T06",
        title="Ler arquivo grande",
        objective="Processar giant.txt",
        context_files=["giant.txt"],
    )

    builder = ContextBuilder(tmp_path)
    prompt = builder.build(task, config)

    assert "[truncated to fit the context budget]" in prompt
    assert len(prompt) < 3500


def test_context_uses_only_explicit_rule_files_in_order(tmp_path):
    constitution = tmp_path / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("Somente JavaScript nativo.", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("Regras gerais do projeto.", encoding="utf-8")
    config = RunConfig(rules_files=[".specify/memory/constitution.md", "AGENTS.md", ".specify/memory/constitution.md"])
    task = Task(id="T01", title="Servidor", objective="Implementar servidor")

    prompt = ContextBuilder(tmp_path).build(task, config)

    assert prompt.count("Somente JavaScript nativo.") == 1
    assert prompt.index("Somente JavaScript nativo.") < prompt.index("Regras gerais do projeto.")
    assert "Somente JavaScript nativo." not in ContextBuilder(tmp_path).build(task, RunConfig())


def test_context_includes_shell_guidance(tmp_path):
    prompt = ContextBuilder(tmp_path).build(Task("T01", "Teste", "Teste"), RunConfig())

    assert "{execution_environment}" not in prompt
    if os.name == "nt":
        assert "Get-Content -Encoding utf8" in prompt
        assert "New-Item -ItemType Directory -Force" in prompt


def test_agent_instructions_are_english_with_portuguese_user_messages(tmp_path):
    token = user_locale.set("pt-BR")
    try:
        prompt = ContextBuilder(tmp_path).build(
            Task("T01", "Exemplo", "Manter o texto original."),
            RunConfig(isolated=True),
            previous_error="mensagem original do runner",
            test_first=True,
        )
    finally:
        user_locale.reset(token)
    assert "Test-first phase" in prompt
    assert "Write user-facing explanations in Brazilian Portuguese." in prompt
    assert "Manter o texto original." in prompt
    assert "mensagem original do runner" in prompt
    assert "status_proposto" in prompt


def test_public_contract_is_separate_from_inferred_representation(tmp_path):
    from core.models import AcceptanceCriterion, SourceReference
    source = SourceReference("work.md", line=8, excerpt="Return an integer between bounds")
    task = Task("T01", "Range", "Implement range(low, high)", criteria=[
        AcceptanceCriterion("C01", "Return a bounded integer", origin=source),
    ], constraints=["No randomness"])
    prompt = ContextBuilder(tmp_path).build(task, RunConfig(), test_first=True)
    assert "C01" in prompt and "Return an integer between bounds" in prompt
    assert "No randomness" in prompt and "equivalent representations" in prompt
    assert "Return an integer between bounds" not in ContextBuilder(tmp_path).build(task, RunConfig())


def test_guided_qa_does_not_receive_sibling_from_parent_excerpt(tmp_path):
    from core.models import SourceReference
    origin = SourceReference("tasks.md",line=1,excerpt="publish alpha, publish beta")
    task = Task("T01-C01","alpha","publish alpha",origin=origin)
    prompt = ContextBuilder(tmp_path).build(task,RunConfig(),test_first=True,guided_step=True)
    assert "publish alpha" in prompt and "publish beta" not in prompt


def test_slice_context_prioritizes_location_and_protects_files(tmp_path):
    import re
    from core.models import AcceptanceCriterion
    (tmp_path/"code.txt").write_text("ignored\n"*200+"wanted token=keepOut731\nlast")
    (tmp_path/"head.txt").write_text("header\nsecond")
    (tmp_path/".env").write_text("value=private731")
    outside=tmp_path.parent/(tmp_path.name+"-outside")
    outside.write_text("outside731")
    task=Task("C01","Range","Repair code.txt:201",constraints=["keep invariant"],
              context_files=["head.txt","code.txt","new.txt",".env",str(outside)],
              criteria=[AcceptanceCriterion("A","preserve behavior")])
    cfg=RunConfig(isolated=True,slice_context=True,max_context_chars=5400)
    builder=ContextBuilder(tmp_path)
    prompt=builder.build(task,cfg,previous_error="x"*9000)
    assert len(prompt)<=5400 and prompt==builder.build(task,cfg,previous_error="x"*9000)
    assert "preserve behavior" in prompt and "keep invariant" in prompt
    assert re.search(r"201:[0-9a-f]{8} wanted",prompt)
    assert "header" in prompt and "new.txt" in prompt and "731" not in prompt
    assert prompt.index("### code.txt")<prompt.index("### head.txt")
    task.objective="Repair"
    assert "wanted" in builder.build(task,cfg,previous_error="code.txt:201:1 failure")
    task.context_files.reverse()
    assert prompt==builder.build(Task("C01","Range","Repair code.txt:201",constraints=task.constraints,
        context_files=task.context_files,criteria=task.criteria),cfg,previous_error="x"*9000)


def test_slice_never_sacrifices_criteria(tmp_path):
    import pytest
    from core.context import ContextBudgetExceeded
    cfg=RunConfig(slice_context=True,max_context_chars=100)
    with pytest.raises(ContextBudgetExceeded):
        ContextBuilder(tmp_path).build(Task("T01","T","important"*500),cfg)
