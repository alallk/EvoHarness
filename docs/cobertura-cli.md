# Cobertura da CLI Python

A [MEL-13](backlog-de-melhorias.md#mel-13--atingir-100-de-cobertura-de-código-e-dos-fluxos-da-cli-python) exige 100% de cobertura de linhas e decisões em `harness.py`, `core/` e `adapters/`, além de evidência para todos os casos e fluxos especificados. Os contratos da CLI acionados por integrações continuam no escopo Python.

## Reproduzir a medição

Na raiz do repositório, execute no PowerShell.

```powershell
python -m pip install -e ".[dev]"
python -m coverage erase
python -m coverage run -m pytest -q
python -m coverage combine
python -m coverage report --show-missing --fail-under=100
```

O `pyproject.toml` define as fontes e habilita a medição de decisões e dos subprocessos Python. O pytest coleta por padrão a regressão da CLI em `tests/`. Os aceites do Desktop ficam em `tests_desktop/` e são executados separadamente. O relatório lista linhas e decisões faltantes. O comando com `--fail-under=100` retorna erro enquanto houver lacunas.

## Resultado no Windows

A medição de 8 de dezembro de 2026 reuniu 176 testes da suíte instrumentada e um teste adicional sobre rejeição de diff fora do escopo. Os 177 testes passaram. O coletor descartou um arquivo ilegível de um subprocesso, e os totais abaixo correspondem aos dados válidos combinados.

| Medida | Cobertos | Total | Cobertura |
| --- | ---: | ---: | ---: |
| Linhas executáveis | 3.013 | 3.415 | 88,23% |
| Decisões | 1.075 | 1.410 | 76,24% |

O portão de 100% ainda falha. Restam 402 linhas e 335 decisões na coleta atual. A medição por plataforma precisa ser completada para os caminhos que o Windows não exercita.

## Inventário inicial dos fluxos

Cada linha agrupa casos que já têm evidência automatizada. O inventário ainda precisa ser completado com os comportamentos simples e as falhas de cada comando e adaptador.

| Fluxo | Casos com evidência automatizada | Fonte |
| --- | --- | --- |
| Instalação e configuração | Inicialização, migração que preserva valores e comentários, rejeição de esquema futuro e locale inválido. | [Instalador](../tests/test_installer.py), [CLI](../tests/test_cli.py) |
| Seleção de tarefas | Tarefa direta, YAML, resolução de Spec Kit, prévia por dependências e preservação do checklist. | [CLI](../tests/test_cli.py), [Fontes](../tests/test_source.py) |
| Recuperação do aceite | Identificador numerado, exclusão de critérios irmãos, diagnóstico de caminhos, permissão recusada, falhas distintas ou repetidas na mesma árvore, impedimento sem edição, recuperação na última tentativa e esgotamento de `max_retries`. | [Recuperação](../tests/test_acceptance_recovery.py) |
| Entradas textuais existentes | Presença, remoção de cada entrada, controle positivo, erro de execução, teste parcial, escopo, formato e regressão. | [Aceite declarativo](../tests/test_declarative_acceptance.py) |
| Aceite e implementação | Aceite inicial, arquivo de teste ausente, falha funcional, resultado inconclusivo, correção de teste e execução por critério. | [Execução isolada](../tests/test_isolated.py), [Loop](../tests/test_loop.py) |
| Envelope e escopo | JSON inválido, arquivo declarado divergente, resumo excedido ou ausente, diff preservado e formato impossível de corrigir. | [Execução isolada](../tests/test_isolated.py), [Propostas internas](../tests/test_internal_tasks.py) |
| Git e publicação | Árvore suja, restauração de índice e arquivos, rejeição de diff fora do escopo mesmo com erro de formato, falha de integração e recuperação da publicação do checklist, commit com marcação e [nova execução com árvore limpa](../tests/test_candidate_reuse.py). | [CLI](../tests/test_cli.py), [Execução isolada](../tests/test_isolated.py), [Política de isolamento](../tests/test_isolated_policy.py), [Verificador](../tests/test_verifier.py) |
| Timeouts e interrupção | Limites separados, Ctrl+C, validação após timeout do agente e retomada com checkpoint. | [CLI](../tests/test_cli.py), [Execução isolada](../tests/test_isolated.py) |
| Auditoria e manutenção | Auditoria com e sem agente, histórico, aprendizado, retenção de logs e prévia de limpeza. | [Auditoria](../tests/test_auditor.py), [Aprendizado](../tests/test_learning.py), [Telemetria](../tests/test_telemetry.py), [CLI](../tests/test_cli.py) |

## Regressões a partir das execuções

Cada defeito novo da CLI ou do núcleo Python observado durante uma execução precisa ter pelo menos um novo caso de regressão na suíte Python do EvoHarness. Use a evidência da rodada para reproduzir a falha. Quando ela depender de uma condição externa, como timeout ou saída incompleta de um runner, simule essa condição e verifique a resposta da CLI. O caso novo pode entrar em um arquivo de testes existente e deve acompanhar a correção.

Para validar a tarefa executada no projeto-alvo, use os testes nativos desse projeto e reaproveite o aceite funcional existente quando ele reproduzir a falha.

Para medir o efeito dos prompts em modelos reais, execute os cenários do [benchmark de prompts](benchmark-de-prompts.md). A suíte Python valida esses cenários com um agente simulado.

Registre a falha antes da correção e a aprovação depois. Inclua o teste na mesma alteração que resolve o problema e vincule-o ao fluxo correspondente no inventário.

## Assistente de perfis da CLI

A MEL-20 acrescentou os casos de `tests/test_profiles.py`. O inventário cobre leitura, visualização, escolha de ferramentas, navegação, comandos por fase, restrições, preservação de arquivos, recuperação de falhas, diagnóstico, métricas e o contrato JSON. Os aceites gráficos e a comparação com o backend ficam em `tests_desktop/test_agent_wizard.py`. Os resultados de 14/12/2026 demonstram aprovação funcional. A cobertura de linhas e decisões desta versão ainda precisa ser medida.

Na versão 0.22.1, os casos de retentativa com perfil próprio, herança de comando, sugestão de pastas e diagnóstico com e sem caminho estão em `tests/test_profiles.py`. A navegação com WebDriver pertence à suíte separada em `tests_desktop/test_agent_wizard.py`.
