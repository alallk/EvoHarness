# Cobertura da CLI Python

A [MEL-13](backlog-de-melhorias.md#mel-13--atingir-100-de-cobertura-de-código-e-dos-fluxos-da-cli-python) exige 100% de cobertura de linhas e decisões em `harness.py`, `core/` e `adapters/`, além de evidência para todos os casos e fluxos especificados. Os contratos da CLI acionados por integrações continuam no escopo Python.

## Resultado da MEL-13 em 28/12/2026

A versão `0.42.4` atingiu a meta da CLI no Windows. O comando `python -m coverage report --show-missing --fail-under=100` terminou com código `0`. Consulte a [evidência por arquivo e função de teste](evidencias/mel-13-0.42.4.json) e o [inventário dos 15 grupos de fluxos](#inventário-de-fluxos-da-versão-0424).

| Revisão | Testes aprovados | Linhas | Decisões |
| --- | ---: | ---: | ---: |
| `55259d5` · `0.42.3` | 727 | 6.106/6.610 (92,38%) | 2.475/2.866 (86,36%) |
| `0.42.4` | 978 | 6.596/6.596 (100%) | 2.846/2.846 (100%) |

Os 251 casos novos cobrem falhas de ambiente, restauração, recusa de comandos, alterações concorrentes, retentativas, seleção de testes e outros caminhos do inventário. A revisão também simplificou o despacho dos comandos, o encerramento da investigação, a interpretação de objetos JSON e a restauração de arquivos protegidos. O contexto sempre inclui a regra de preservação dos documentos, portanto a mensagem alternativa para uma lista vazia era inalcançável. Essas mudanças explicam a redução dos totais medidos. O escopo permanece com 53 arquivos de produção. Nenhuma nova exclusão foi configurada. As três linhas excluídas pelo coverage.py pertencem ao bloco de tipagem estática em `core/validation_outcome.py`.

A rodada final usou Python `3.14.6` e coverage.py `7.18.1` com subprocessos. O pytest executou os 727 casos anteriores em seis grupos e os 251 novos em outro grupo. O conjunto de identificadores dos sete relatórios JUnit correspondeu exatamente à coleta de `tests/`, sem omissões, duplicações ou casos pulados. As 424 funções de teste de 54 módulos possuem verificações de resultado, exceção, aviso ou chamada. O inventário registra as linhas dessas verificações para facilitar a revisão. A [matriz fixa](matriz-estabilizacao.md) passou nos nove cenários em execução separada e não contribuiu para os percentuais.

## Planejamento de entregas

Em 15/12/2026, os 38 casos de `tests/test_decomposition.py` cobriram 98 instruções e 62 ramificações de `core/decomposition.py`, sem lacunas na medição isolada. Os casos de `test_short_task_retries_planning_then_keeps_original_acceptance` em `tests/test_isolated.py` também conferem a recuperação e o plano gravado no diário. Consulte a [CT05-11-03](avaliacao-de-contratos.md#resultado-ct05-11-03).

## Reproduzir a medição

Na raiz do repositório, execute no PowerShell.

```powershell
python -m pip install -e ".[dev]"
python -m coverage erase
python -m coverage run -m pytest -q
python -m coverage combine
python -m coverage report --show-missing --fail-under=100
```

O `pyproject.toml` define as fontes e habilita a medição de decisões e dos subprocessos Python. O pytest coleta por padrão a regressão da CLI em `tests/`. Os aceites em `tests_desktop/` pertencem à entrega futura da interface gráfica e ficam fora dos critérios da CLI 1.0. O relatório lista linhas e decisões faltantes. O comando com `--fail-under=100` retorna erro enquanto houver lacunas.

## Medição da versão `0.42.1`

Em 27/12/2026, a regressão no Windows aprovou 719 testes e cobriu 92,35% das linhas e 86,33% das decisões. Faltam 503 linhas e 390 decisões. O comando `python -m coverage report --fail-under=100` retornou `2`. A MEL-13 continua aberta.

A execução distribuiu a coleta de `tests/` em seis grupos sem repetição e combinou os dados de cobertura. Os nove casos da [matriz fixa](matriz-estabilizacao.md#est-03--como-repetir-a-medição) passaram separadamente. Consulte a [evidência por arquivo](evidencias/estabilizacao-0.42.1.json) para identificar as lacunas e os arquivos medidos.

## Referência de estabilização de 27/12/2026

Em `b5adffc`, os 630 testes da CLI passaram com medição de subprocessos no Windows. A medição incluiu os 53 arquivos Python de produção em `harness.py`, `core/` e `adapters/`. A cobertura de linhas foi de 5.925 em 6.549 (90,47%) e a de decisões foi de 2.350 em 2.840 (82,75%). O total combinado foi 88,14%. A meta de 100% continua pendente. Veja a [matriz e os comandos](matriz-estabilizacao.md) e os [pontos sem cobertura por arquivo](evidencias/estabilizacao-b5adffc.json).

## Resultado histórico no Windows em 08/12/2026

A medição de 8 de dezembro de 2026 reuniu 176 testes da suíte instrumentada e um teste adicional sobre rejeição de diff fora do escopo. Os 177 testes passaram. O coletor descartou um arquivo ilegível de um subprocesso, e os totais abaixo correspondem aos dados válidos combinados.

| Medida | Cobertos | Total | Cobertura |
| --- | ---: | ---: | ---: |
| Linhas executáveis | 3.013 | 3.415 | 88,23% |
| Decisões | 1.075 | 1.410 | 76,24% |

O portão de 100% ainda falha. Naquela coleta restavam 402 linhas e 335 decisões. A medição por plataforma precisa ser completada para os caminhos que o Windows não exercita.

## Inventário de fluxos da versão `0.42.4`

Use a tabela para localizar o comportamento e os testes que o verificam. Cada módulo pertence a um grupo para evitar dupla contagem. Os casos parametrizados contam individualmente. A suíte da CLI inclui a validação dos contratos experimentais exercitados pelo Python. A matriz de estabilização é executada separadamente.

| Fluxo | Casos | Resultado observado | Módulos em `tests/` |
| --- | ---: | --- | --- |
| Configuração e identidade da CLI | 118 | As opções inválidas terminam antes da chamada do agente. A migração preserva valores locais e a CLI informa versão e capacidades. | [cli_capabilities](../tests/test_cli_capabilities.py), [cli_guards](../tests/test_cli_guards.py), [cli](../tests/test_cli.py), [installer](../tests/test_installer.py) |
| Perfis e permissões | 56 | A prévia mostra as diferenças. Cancelar ou detectar uma edição concorrente preserva o conteúdo local. O diagnóstico identifica o perfil e as recusas. | [profiles](../tests/test_profiles.py), [profile_guards](../tests/test_profile_guards.py) |
| Tarefas e checklist | 50 | A CLI resolve tarefas diretas, YAML e Spec Kit. Rejeita dependências e critérios ambíguos. A marcação afeta somente a tarefa aprovada. | [source](../tests/test_source.py), [source_guards](../tests/test_source_guards.py) |
| Contexto e investigação | 47 | Os trechos cabem no orçamento e respeitam a origem. Referências inválidas, texto sensível e comparações incompatíveis não sustentam uma decisão. | [context](../tests/test_context.py), [document_references](../tests/test_document_references.py), [evidence_guards](../tests/test_evidence_guards.py) |
| Planejamento e atividades internas | 72 | O plano preserva critérios e entregas. A CLI interrompe ciclos e exige aceite independente para atividades internas. | [decomposition](../tests/test_decomposition.py), [planning_recovery](../tests/test_planning_recovery.py), [internal_tasks](../tests/test_internal_tasks.py) |
| Execução e validação | 181 | A validação inicial, o teste e a implementação respeitam a sequência de fases. O resultado mostra o critério, as chamadas e o estado dos arquivos. | [loop](../tests/test_loop.py), [loop_decisions](../tests/test_loop_decisions.py), [isolated](../tests/test_isolated.py), [isolated_policy](../tests/test_isolated_policy.py) |
| Descoberta e adaptadores | 54 | A escolha do comando depende do projeto e da tarefa. Testes irmãos, importações incompatíveis e falhas de sintaxe não comprovam o requisito. | [mel21_extension](../tests/test_mel21_extension.py), [mel21_matrix](../tests/test_mel21_matrix.py), [mel21_references](../tests/test_mel21_references.py), [mel21_runners](../tests/test_mel21_runners.py), [mel21_selection](../tests/test_mel21_selection.py), [adapter_evidence](../tests/test_adapter_evidence.py) |
| Interpretação dos resultados | 41 | O leitor distingue falha funcional, contrato ausente e problema de execução. Nomes de cenários e evidências de importação são conferidos. | [tap_acceptance](../tests/test_tap_acceptance.py), [typescript_evidence](../tests/test_typescript_evidence.py), [validation_outcome](../tests/test_validation_outcome.py) |
| Eficácia e revisão do aceite | 54 | A falha deve ocorrer na base e o aceite deve passar na candidata. Os controles verificam entradas e campos. A revisão não pode perder cenários. | [acceptance_recovery](../tests/test_acceptance_recovery.py), [declarative_acceptance](../tests/test_declarative_acceptance.py), [mutation_controls](../tests/test_mutation_controls.py), [qa_resume](../tests/test_qa_resume.py) |
| Retentativas e retomada | 97 | O histórico não amplia permissões. A restauração preserva o progresso validado. Uma base incompatível impede o reuso. | [progress_recovery](../tests/test_progress_recovery.py), [retry_memory](../tests/test_retry_memory.py), [candidate_reuse](../tests/test_candidate_reuse.py), [candidate_guards](../tests/test_candidate_guards.py), [resume_guards](../tests/test_resume_guards.py) |
| Processos e interrupções | 32 | A CLI distingue timeout de recusa, confirma cancelamentos quando possível e preserva saída parcial e arquivos protegidos. | [opencode](../tests/test_opencode.py), [process_guards](../tests/test_process_guards.py), [runner](../tests/test_runner.py) |
| Git e publicação | 28 | A CLI confere índice, árvore, escopo e bytes integrados. Divergências bloqueiam a conclusão e preservam o trabalho recuperável. | [checkout_validation](../tests/test_checkout_validation.py), [publication_guards](../tests/test_publication_guards.py), [verifier](../tests/test_verifier.py) |
| Histórico e manutenção | 39 | O diário registra estado e diagnóstico. A comparação exige execuções compatíveis. Limpeza e restauração preservam conteúdo externo e trabalho não gerenciado. | [auditor](../tests/test_auditor.py), [telemetry](../tests/test_telemetry.py), [history_guards](../tests/test_history_guards.py), [learning](../tests/test_learning.py), [reset](../tests/test_reset.py) |
| Contratos experimentais | 62 | O validador exige origem e obrigações explícitas e distingue entradas incompletas, contraditórias e válidas. | [contract_creation](../tests/test_contract_creation.py), [contract_fixtures](../tests/test_contract_fixtures.py), [contract_validation](../tests/test_contract_validation.py) |
| Comparação de execuções | 47 | Os experimentos comparam tarefas e métricas equivalentes e recusam resultados sem a evidência exigida. | [benchmark](../tests/test_benchmark.py), [benchmark_contracts](../tests/test_benchmark_contracts.py), [benchmark_planner](../tests/test_benchmark_planner.py), [prompt_benchmark](../tests/test_prompt_benchmark.py) |

No Windows, os casos de Linux e POSIX simulam as interfaces do sistema para conferir argumentos, tratamento de erros e encerramento de processos. Os testes do OpenCode também simulam respostas externas. Esses resultados cobrem as decisões da CLI e não comprovam a integração em uma instalação Linux ou com um servidor real.

## Inventário inicial dos fluxos

Esta tabela preserva os cenários que orientaram o inventário de 28/12/2026. Consulte o [inventário por fluxo](#inventário-de-fluxos-da-versão-0424) para localizar os demais comportamentos e falhas.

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

## Revisão de aceite recorrente

Em `tests/test_acceptance_recovery.py`, `test_empty_exception_callback_rejected` distingue funções vazias, comentários e chamadas reais. `test_recurring_failure_keeps_product_and_routes_only_disconnected_test` verifica o contador por cenário, os perfis, a preservação da candidata, o bloqueio de edição do produto pelo QA e a continuidade de falhas legítimas até o limite.

## Validador experimental de contratos

Na CT03, `tests/test_contract_validation.py` verifica a estrutura pública, a identidade da tarefa, a cobertura dos critérios, a preservação de restrições, as contradições e o encaminhamento de dúvidas para revisão. Os dez cenários da CT02 fornecem os identificadores originais para os testes de omissão. Consulte o [procedimento de validação](contrato-publico-minimo.md#validação-experimental-em-python).

A medição isolada de `core/contracts.py` em 14/12/2026 registrou 154 instruções e 102 ramificações após a CT05-04 (`tests/test_contract_validation.py` e `tests/test_benchmark_planner.py`, 72 testes), com 100% de cobertura nas duas medições. Esse resultado se limita ao módulo novo. Na raiz do projeto, use `python -m coverage run --source=core.contracts --data-file=.harness/.coverage-ct03 -m pytest -q tests/test_contract_validation.py tests/test_benchmark_planner.py` e depois `python -m coverage report --data-file=.harness/.coverage-ct03 -m core/contracts.py`.

### Referências do Spec Kit na CT05-08

Na raiz do repositório, execute `python -m coverage run --source=adapters.document_context --data-file=.harness/.coverage-ct08 -m pytest -q tests/test_document_references.py tests/test_context.py tests/test_source.py` e depois `python -m coverage report --data-file=.harness/.coverage-ct08 -m adapters/document_context.py`. Em 14/12/2026 os 30 testes passaram. A medição isolada registrou 60 instruções e 24 ramificações cobertas. O resultado se limita ao novo adaptador.

### Recuperação do escopo do QA na CT05-09

Na raiz, execute `python -m pytest -q tests/test_isolated.py -k "qa_restores_scope or diff_limit_shows or acceptance_scope_retry or splits_an_oversized"`. A suíte verifica a restauração após excesso ou edição indevida, o bloqueio de um arquivo de produto homônimo, o saldo da etapa, a entrega válida na última tentativa e a subdivisão da implementação. Confira a [decisão e as limitações da CT05-09](avaliacao-de-contratos.md#resultado-ct05-09).

## Classificação da verificação do teste

Em 15/12/2026, os 14 casos de `tests/test_validation_outcome.py` cobriram as 19 instruções e 12 ramificações de `core/validation_outcome.py`. As verificações do diário e do relatório estão em `tests/test_contract_creation.py` e `tests/test_isolated.py`. Consulte a [CT05-11-04](avaliacao-de-contratos.md#resultado-ct05-11-04).

Em 24/12/2026, a [CT05-11-05](avaliacao-de-contratos.md#resultado-ct05-11-05) acrescentou nove casos em `tests/test_typescript_evidence.py`. Cinco usam Node.js e o compilador local em `apps/desktop/node_modules/typescript/bin/tsc`. O pytest ignora esses cinco quando falta um dos executáveis. Essa seleção não mede a cobertura global.

Em 24/12/2026, a [CT05-11-06](avaliacao-de-contratos.md#resultado-ct05-11-06) ampliou `tests/test_typescript_evidence.py` para 12 casos. Os três novos casos da CLI exigem Node.js e o compilador local. O teste da árvore candidata passou a exigir a transição para implementação.

## MEL-21.1

Na raiz do projeto, execute `python -m pytest -v tests/test_mel21_matrix.py` para comparar as decisões antes de alterar os adaptadores. A [MEL-21](backlog-de-melhorias.md#mel-21) exige 15 casos aprovados. Casos ignorados indicam cobertura incompleta. Instale Node.js e as dependências do Desktop ou indique o arquivo `bin/tsc` pela variável de teste `EVO_MEL21_TSC`.

O teste chama a descoberta e a decisão de `_confirm_red` diretamente. Python executa `python_acceptance.py` sobre `tests/acceptance/T001.py`. Node.js executa `tap_acceptance.py` com `node --test` sobre `tests/T001.test.js`. TypeScript usa `node` e `tsc --noEmit` sobre `tests/acceptance/T001.ts`. O teste fornece a localização do compilador e simula a indisponibilidade pelo código de saída `127` nas três tecnologias.

| Cenário na criação do teste | Python e Node.js | TypeScript |
| --- | --- | --- |
| Passou na base | `PASSED`, revisar | `PASSED`, revisar |
| Valor incorreto ou campo ausente | `BEHAVIOR_FAILURE`, implementar | `INCONCLUSIVE`, reparar |
| Erro de execução ou sintaxe | `INCONCLUSIVE`, reparar | `INCONCLUSIVE`, reparar |
| Runner indisponível | `INCONCLUSIVE`, reparar | `INCONCLUSIVE`, reparar |
| Módulo ausente | `INCONCLUSIVE`, reparar | `CONTRACT_MISSING`, implementar com entrega correspondente |

Em 24/12/2026, o EvoHarness `0.34.0` executou [T001](../specs/003-caracterizacao-adaptadores/tasks.md) em cópia Git isolada, com `--tdd --no-decompose` e aceite explícito temporário. A validação inicial detectou a ausência da matriz. Na fase `implementation`, um script local aplicou o arquivo de testes preparado pelo Codex após [bloqueio do provedor](historico-de-problemas.md#acoplamento-na-descoberta-de-aceites). O EvoHarness exigiu os 15 identificadores aprovados, repetiu o aceite e a regressão e marcou a tarefa. A auditoria final registrou uma aprovação. No projeto original, passaram os 15 casos e os 30 de `test_validation_outcome.py`, `test_typescript_evidence.py` e `test_contract_creation.py`. A matriz verifica a decisão de fase, sem executar 15 sessões completas da CLI.

## MEL-21.2

A versão `0.35.0` introduziu o [contrato de seleção](fluxo-de-execucao.md#seleção-do-teste-de-aceite) para preservar a ordem dos runners em projetos mistos. A separação das instruções e das referências foi concluída nas etapas seguintes da [MEL-21](backlog-de-melhorias.md#mel-21).

Em 24/12/2026, os sete testes iniciais de `tests/test_mel21_selection.py` falharam pela ausência de `select_acceptance`. A versão final inclui nove casos, com bloqueio de substituição quando o runner reconhecido está indisponível e filtro vazio. Em uma cópia Git, o EvoHarness executou a validação inicial, aplicou o código de referência pelo agente local, repetiu o aceite e a regressão e marcou [T002](../specs/003-caracterizacao-adaptadores/tasks.md). A auditoria registrou uma aprovação. Consulte as [limitações da rodada com OpenCode](historico-de-problemas.md#acoplamento-na-descoberta-de-aceites).

Na raiz do projeto, execute `python -m pytest -q tests/test_mel21_selection.py tests/test_mel21_matrix.py tests/test_validation_outcome.py tests/test_typescript_evidence.py tests/test_contract_creation.py tests/test_loop.py tests/test_acceptance_recovery.py` para conferir seleção, autorização, decisões e recuperação. Os 76 casos passaram, incluindo os 15 da matriz anterior.

## MEL-21.3

O EvoHarness recebe do adaptador o caminho de referência e a função que localiza os trechos relevantes. O núcleo limita a busca aos arquivos rastreados permitidos. A descoberta por manifesto da regressão passou a `adapters/validation_defaults.py`. O ponto de entrada anterior continua disponível.

Em 24/12/2026, os dois casos de `tests/test_mel21_references.py` falharam antes da criação de `AcceptanceReference` e passaram depois. O EvoHarness aprovou [T003](../specs/003-caracterizacao-adaptadores/tasks.md) em cópia isolada. A regressão incluiu a descoberta de suítes em `tests/test_installer.py` e a seleção do teste pai e dos métodos `enqueue` e `flush` em `tests/test_isolated.py`. O caso excluiu o arquivo alheio.

## MEL-21.4

A descoberta, as instruções e a interpretação do runner ficam em `adapters/python_runner.py`, `adapters/node_runner.py` e `adapters/typescript_runner.py`. O leitor de relatórios TAP permanece independente. A matriz passou a fornecer um executável local que carrega o compilador real para exercitar também a descoberta desse caminho.

Em 24/12/2026, cinco casos de `tests/test_mel21_runners.py` falharam antes da separação e passaram depois. Um runner independente emitiu TAP com aprovação, falha de asserção, erro de preparação e cenário alheio. O EvoHarness aprovou [T004](../specs/003-caracterizacao-adaptadores/tasks.md) com os 15 casos da matriz, seleção de comandos, permissões, referências, classificação e leitor TAP.

## MEL-21.5

O EvoHarness aceita um registro temporário de adaptadores pela API Python. A integração fornece código de confiança. O registro não substitui comandos explícitos nem nomes existentes e termina mesmo em caso de exceção.

Em 24/12/2026, `tests/test_mel21_extension.py` falhou nos dois casos antes da criação de `register_adapter`. O EvoHarness aprovou [T005](../specs/003-caracterizacao-adaptadores/tasks.md) após executar os dois casos e repetir as verificações das etapas anteriores. A CLI executou `test_first` e `implementation` com um agente simulado. O leitor TAP reconheceu `BEHAVIOR_FAILURE` na primeira fase. A nova validação aprovou a mudança de `0` para `1`, preservou o teste e marcou o checkbox.

Para verificar o custo de uma extensão, uma cópia Git recebeu a versão com o registro pronto e sem o exemplo. Após acrescentar a extensão e executar os dois testes com sucesso, `git diff --stat HEAD` mostrou apenas `tests/mel21_example.py` e `tests/test_mel21_extension.py`. O núcleo e os adaptadores existentes permaneceram intactos. A criação da API de registro faz parte do produto e antecede essa comparação.

Nas etapas [T003 a T005](../specs/003-caracterizacao-adaptadores/tasks.md), o Codex escreveu primeiro os testes e depois a implementação. Cada cópia isolada recebeu a implementação por um script local na fase de implementação do EvoHarness. Os comandos de aceite e regressão foram executados pelo EvoHarness. As auditorias registraram uma aprovação por rodada.

A regressão final em 24/12/2026 executou os 552 casos coletados da CLI em 56 lotes com diretórios temporários separados. Todos passaram. A validação dos arquivos `README.md` e `docs/fluxo-de-execucao.md` confirmou a sintaxe dos 11 diagramas Mermaid. Fora do repositório, a CLI instalada informou `0.36.0`. A comparação byte a byte confirmou os 12 módulos de produção desta entrega. O registro temporário funcionou e terminou ao sair do bloco.

## MEL-22

Em `tests/test_planning_recovery.py`, `test_symbol_candidates_only_reach_repair_prompt` simula um nome inventado e um plano corrigido. O teste verifica a origem dos pares, a repetição de um nome em trechos diferentes e a ausência das sugestões na primeira chamada e no diagnóstico. `test_symbol_hints_preserve_errors_and_context_budget` cobre o limite da lista, o orçamento de contexto e os casos sem sugestões.

Na raiz do EvoHarness, execute `python -m pytest -q tests/test_planning_recovery.py tests/test_decomposition.py tests/test_telemetry.py tests/test_auditor.py` para verificar a [recuperação de planos](fluxo-de-execucao.md#recuperação-de-planos-inválidos). O teste integrado usa um repositório Git temporário e um agente simulado. Ele compara o diário e o relatório, a integridade do checkout e o estado da tarefa. Um plano corrigido após dois erros passa por `test_first` e `implementation` antes de mudar o checkbox.

Na simulação com a mesma árvore, o limite de duas repetições descartaria a recuperação após duas falhas iguais. Quatro repetições consumiriam quatro chamadas idênticas ou oito alternadas. O limiar adotado de três exige respectivamente três e seis chamadas. Os casos verificam ainda períodos de três e quatro respostas, limite menor, mudança de conteúdo sob o mesmo diagnóstico e interrupção do padrão por erro do agente.

Amostras de respostas longas, JSON incompleto e credenciais fictícias verificam o limite e a ausência dos valores nos registros, na saída da CLI e nos pedidos seguintes. O teste do plano multilinha exige que a estrutura externa seja validada. A auditoria cobre relatórios anteriores sem o novo campo. O [ensaio no Bomber](plano-de-validacao-modelos-locais.md#mel-22-no-bomber) é separado dos testes determinísticos.

Em 24/12/2026, 577 testes passaram em 57 lotes da CLI. Um caso adicional de auditoria passou na repetição do grupo, totalizando 578 testes distintos aprovados. A seleção de planejamento, decomposição e telemetria voltou a passar após o ajuste da leitura do JSON. A instalação local informou `0.37.0` e os seis módulos Python alterados coincidiram byte a byte com os arquivos validados. Na CLI instalada, uma tarefa com agente de teste e `--max-retries 150` terminou com `PLANNING_CYCLE` após seis chamadas. O Git ficou limpo, o checkbox permaneceu pendente e a credencial fictícia não apareceu na saída, no diário, no relatório nem na cópia arquivada. A auditoria leu também uma cópia do relatório da versão `0.36.0`.
