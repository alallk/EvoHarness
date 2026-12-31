# Plano de validação com modelos locais

O objetivo é demonstrar que o EvoHarness consegue orientar um modelo local pequeno para criar um aceite, confirmar a falha funcional, implementar e passar na regressão. O modelo escreve o teste e o código. O Evo controla a ordem, valida a candidata e registra as evidências. O Bomber é o caso real de referência. As regressões do Evo reproduzem os problemas de fluxo sem depender da tecnologia do projeto-alvo.

Para acompanhar o experimento do contrato compartilhado, consulte a [lista de unidades CT01 a CT15](avaliacao-de-contratos.md). Cada unidade depende de um pedido específico.

## Como seguir a lista

Trabalhe no primeiro item aberto. Registre a hipótese e o critério de aprovação antes de executar. Ao terminar, acrescente ao histórico o que aconteceu, a decisão tomada e o item que vem a seguir. Quando uma etapa anterior impedir a execução da etapa estudada, registre o resultado como inconclusivo para aquela hipótese.

Nas comparações, use o mesmo commit base do projeto, teste quando aplicável, modelo exato, configuração, limites e comando de validação. Compare versões do Evo mudando uma variável por vez. Preserve os logs brutos no diretório de execução e registre neste documento apenas os resultados e as referências. Os estados do plano são **Pendente**, **Em andamento**, **Concluído** e **Inconclusivo**. Uma ocorrência inconclusiva fica no histórico mesmo que uma rodada posterior conclua o item.

As duas tentativas das rodadas controladas servem para comparar mudanças sob o mesmo limite. Na execução normal, deixe `max_retries` vir do YAML. O loop dá ao modelo oportunidades para corrigir a entrega com a evidência produzida pela tentativa anterior. Avalie se a retentativa mudou a ação do agente, preservou trabalho aproveitável ou recuperou a execução. Registre quando o Evo encerra antes de consumir o orçamento e qual regra provocou o encerramento.

## Ordem de validação

| Item | Estado | Experimento e condição de conclusão |
| --- | --- | --- |
| 1. Confirmar a linha de base de C01 | Concluído | No commit fixado do Bomber, executar separadamente o aceite de colocação de bomba gerado pelo Evo e a regressão de movimento. O aceite deve falhar pela ausência da bomba e a regressão deve passar. |
| 2. Medir a implementação com aceite fornecido | Concluído | O `qwen3.5-dev` produziu uma candidata que passou no aceite original e em `npm test`, com os testes preexistentes preservados. A entrega automática ficou parcial por falha de protocolo e a candidata incluiu um teste extra fora do escopo. |
| 3. Medir a criação automática do aceite | Concluído | Na base `9af384c`, com Spec Kit e TDD, Evo 0.16.3 e `qwen3.5-dev`, as duas tentativas terminaram sem um aceite validável. A recuperação de escopo foi acionada e não entregou uma asserção reconhecida. Esse é o controle para comparar a seleção de contexto no item 4. |
| 4. Comparar a seleção de contexto | Concluído | A 0.16.4 enviou o teste vizinho e trechos de `rooms.js`, incluindo `Player.updateInput` e `step()`. `GameRoom.tick()` ficou fora do recorte. A variante testada repetiu o bloqueio do controle em duas tentativas. O resultado se aplica aos trechos enviados nesta rodada. |
| 5. Comparar o diagnóstico de falha enviado ao agente | Concluído | A regressão confirmou a instrução específica de retentativa quando não há entrega. No Bomber, o modelo voltou a editar produção na retentativa. Houve ganho no diagnóstico e nenhuma aprovação observada para a criação do teste. |
| 6. Validar a correção de regressão sobre a candidata | Concluído | A regressão determinística `test_guided_criterion_repairs_project_regression_before_next_criterion` passou na 0.16.6. O agente recebe a falha de `verify_suite`, corrige a candidata preservada e só inicia C02 depois de aprovar C01 e a suíte. As rodadas recentes do Bomber pararam antes dessa etapa. |
| 7. Comparar os modelos locais e calibrar limites | Inconclusivo | A matriz local terminou com uma aprovação em quatro cenários. A variante 27B configurada está atrás de um provedor cujo endereço não resolveu por DNS. Sem medições equivalentes dos dois modelos, a calibração de limites permanece aberta. |
| 8. Validar o fluxo completo desde o início | Concluído | A reprodução exata a partir de `b9d5553` bloqueou na leitura do checklist. Com a correção documental histórica aplicada em um clone independente, o lote selecionou dez tarefas, mas terminou parcial em T-001-C01, antes da implementação. O fluxo completo ficou reprovado nas condições do teste e as nove tarefas seguintes não chegaram a ser avaliadas. |
| 9. Isolar a confirmação da falha funcional | Concluído | A 0.16.7 confirmou a falha na regressão determinística e ao reexecutar o teste histórico de T-001-C01 sobre a árvore Git. A nova rodada com o modelo local expirou duas vezes antes de entregar um teste reconhecível, de modo que o resultado de ponta a ponta continuou bloqueado. |
| 10. Separar o perfil de teste e repetir desde o início | Em andamento | A 0.17.0 aceita `test_agent_cmd`, aplica as diretrizes de caixa-preta na criação do aceite e distingue o prompt de correção sobre uma candidata preservada. A cópia `C:\Speckit\bomber-remake-reinicio` parte de `b9d5553`, com a correção histórica do checklist, configuração nova e sem histórico de execução. |

Meça por rodada o resultado do aceite, o resultado da regressão, os arquivos alterados, as chamadas ao agente, os timeouts e o tempo até o resultado. Registre tokens por tarefa validada quando o provedor disponibilizar a contagem. Compare volume de contexto e custo junto com o resultado funcional. Use o [benchmark de prompts](benchmark-de-prompts.md) para comparações e o [fluxo de execução](fluxo-de-execucao.md) para interpretar os estados.

## Histórico de evidências e decisões

| Data | Item | O que aconteceu | Decisão |
| --- | --- | --- | --- |
| 2026-12-10 | 6 | A candidata `6e9c851f220b4a43af2ac5f5ad876a22` passou nos quatro casos de C01, mas falhou em três testes de movimento. O `tick()` condicionava o movimento ao retorno de `updateInput()`, que devolvia `false` para direções válidas. | Usar aceite e regressão como condições independentes. O Evo 0.16.2 passou a rodar a suíte após o aceite no TDD guiado por critérios. O teste automatizado passou. A correção ainda precisa de uma evidência equivalente no Bomber. |
| 2026-12-10 | 3 | No Evo 0.16.2, a execução `20261210T192957201018Z-275042f38bbd47f89f15c1f79156332b` parou após duas edições de produção na criação de C01. Os trechos de contexto se repetiram na recuperação. | Reduzir apenas o prompt de recuperação de escopo e exercitar essa transição em uma regressão Python. Preservar as tentativas completas para diagnóstico. |
| 2026-12-10 | 3 | No Evo 0.16.3, a execução `20261210T194627076614Z-e9ccccf3953e406a83b032a5601beef6` terminou sem asserção reconhecida na primeira tentativa. Na última tentativa houve edição de `server/index.js`. | A rodada ficou bloqueada em C01. O prompt reduzido só entraria na chamada seguinte à edição indevida, por isso a rodada ficou inconclusiva para essa hipótese. Congelar a versão e medir as etapas separadamente. |
| 2026-12-10 | 1 | Na worktree `.harness/diagnostics/c01-20261210-164921`, com base `9af384c263a1e8b8f41710d0d7d75f24e85fa3b2`, o aceite gerado pelo Evo teve três falhas esperadas de contagem de bombas e um caso aprovado. Os 14 testes de movimento passaram. | Usar esse aceite como entrada do experimento de implementação. Preservar o conteúdo do teste e o checkout principal. |
| 2026-12-10 | 2 | O comando de execução isolada já foi preparado para a branch `diagnostico/c01-20261210-164921`. Ainda não há relatório dessa execução no diretório de diagnóstico. | Executar com `node --test tests/T-032-C01.test.js` como aceite e `npm test` como suíte. Registrar o ID da execução, modelo reportado e resultado das duas verificações antes de decidir sobre o item 3. |
| 2026-12-10 | 2 | A execução `20261210T200114273631Z-fc403cc6678546c2ae2915d19046bee5` usou Evo 0.16.3 e reportou `qwen3.5-dev`. As duas chamadas de implementação terminaram com código 0, mas sem envelope legível. O Evo registrou `PARTIAL / AGENT_FORMAT_ERROR` sem rodar o aceite nem a suíte após as alterações. A candidata `1a0dd6012d784c3687bad07add22734a` alterou `rooms.js`, adicionou `tests/bomba-check.test.js` fora do escopo pedido e preservou os testes preexistentes. Nenhuma alteração foi integrada. | Manter o item 2 aberto. Rodar o aceite original e a regressão de movimento diretamente sobre a candidata preservada para distinguir falha funcional de barreira de protocolo. Registrar a edição extra do teste separadamente. Só então decidir o próximo ajuste. |
| 2026-12-10 | 2 | Na candidata preservada, a execução manual do aceite original passou nos quatro casos e a regressão de movimento passou nos 14 casos. Ambos os comandos retornaram código 0. | A implementação passou nas verificações focadas com o aceite fornecido. Antes de fechar o diagnóstico, comparar `npm test` na base e na candidata. O teste extra fica registrado como desvio de escopo e a execução automática continua parcial. |
| 2026-12-10 | 2 | `npm test` na base retornou código 1, com 107 aprovados, três falhas esperadas de C01 e um ignorado. Na candidata retornou código 0, com 111 aprovados e um ignorado. A diferença inclui os três casos de C01 corrigidos e o teste de depuração adicionado pelo agente. | Fechar o diagnóstico da capacidade de implementação com aceite fornecido. Manter a entrega automática como parcial no histórico, pois o Evo não validou nem integrou a candidata dessa rodada. Avançar para o item 3 na mesma base de produção, com a mesma versão do Evo e o mesmo modelo, partindo sem o aceite copiado. |
| 2026-12-10 | 3 | Na worktree `.harness/diagnostics/c01-aceite-20261210-170502`, o Spec Kit não resolveu automaticamente a feature na branch de diagnóstico. A CLI saiu com código 1 antes de chamar o agente. | Reutilizar a mesma worktree e passar `specs/001-battle-royale-online-single-match/tasks.md` explicitamente em `--speckit`. O resultado fica inconclusivo para a criação de aceite. |
| 2026-12-10 | 3 | A execução `20261210T201742407264Z-7825a7242c074b96ae208a4ae41e9b0f` usou Evo 0.16.3 e `qwen3.5-dev`. A primeira tentativa de C01 editou `server/battle-royale/rooms.js` e foi interrompida após cerca de 547 segundos. A recuperação terminou após cerca de 129 segundos sem asserção reconhecida. A tarefa ficou bloqueada com `INCONCLUSIVE_ACCEPTANCE` e o Git da branch de diagnóstico permaneceu limpo. | Fechar a medição de criação de aceite com resultado reprovado. Usar esta rodada como controle do item 4. Comparar uma mudança apenas no contexto inicial de criação de C01, mantendo o restante da execução fixo. Medir se o modelo entrega um teste funcional e quanto tempo e quantas chamadas consome. |
| 2026-12-10 | 4 | A variante 0.16.4 prioriza referências verificáveis no teste Node associado à tarefa na primeira chamada. A regressão confere o prompt recebido pelo agente e os caminhos gravados na telemetria. | Rodar a regressão antes de instalar a versão e repetir C01 no Bomber. A melhora funcional permanece pendente até a rodada comparativa. |
| 2026-12-10 | 4 | A primeira rodada da suíte teve 10 testes aprovados e uma falha. A fixture nova entrou no aceite da tarefa inteira, sem o critério necessário para exercitar a seleção guiada. | Declarar C01 explicitamente na fixture e conferir `T01-C01` no diário. Reexecutar a suíte antes de instalar a variante. |
| 2026-12-10 | 4 | A seleção de regressões passou após explicitar C01 na fixture. Resultado informado pelo usuário. | Instalar a variante 0.16.4 e comparar com o controle numa worktree nova a partir de `9af384c`, com o mesmo YAML, modelo e duas tentativas. Conferir `acceptance_context` antes de interpretar o resultado funcional. |
| 2026-12-10 | 4 | A execução `20261210T204857258477Z-c95fe0746dba499484f2466e14a5eaa5` usou Evo 0.16.4 e `qwen3.5-dev`. A primeira chamada recebeu trechos de `tests/T-032.test.js` e `rooms.js`, sem a declaração de `GameRoom.tick()`. Alterou `rooms.js` após cerca de 571 segundos. A recuperação levou cerca de 116 segundos e terminou sem asserção reconhecida. O controle levou cerca de 677 segundos no total e a variante cerca de 687 segundos, ambas com duas chamadas e `INCONCLUSIVE_ACCEPTANCE`. | Fechar a comparação da variante sem ganho funcional observado. Registrar que o ponto de entrada planejado ficou de fora e que a hipótese de um recorte completo permanece em aberto. Antes da próxima execução longa, verificar no teste automatizado o conteúdo exato do prompt e o diagnóstico entregue após uma tentativa sem teste. |
| 2026-12-11 | 5 | Uma regressão independente reproduziu o bloqueio `agent_scope` após a chamada terminar sem entregar arquivo. Na 0.16.5, a tentativa registra `acceptance_not_delivered` e a chamada seguinte recebe a instrução de salvar um cenário mínimo. A regressão confirmou a falha funcional antes da implementação e passou junto dos casos de escopo e aceite nativo. Foram sete testes aprovados. | Manter a seleção de contexto fixa. Na próxima rodada, verificar se o caso sem entrega ocorre com retentativa disponível. Medir o resultado da retentativa separadamente do resultado geral de C01. |
| 2026-12-11 | 5 | A execução `20261211T093608065966Z-36d71334b61545218923567c15a5c21d` usou Evo 0.16.5. A primeira chamada reportou `muse-ember-1.1-free` e produziu um teste cujo TAP registrou `ERR_ASSERTION`. A inspeção estática do Evo não reconheceu a asserção no diff. A segunda chamada reportou `qwen3.5-dev` e foi interrompida por criar `check-grid.js` fora de `tests/`. O resultado foi `ACCEPTANCE_SCOPE_CHANGED`. | A rodada não exercitou `acceptance_not_delivered` e a troca de modelo impede comparação controlada. Antes de repetir, confirmar o modelo de cada chamada e reproduzir em teste de adaptador a divergência entre a asserção observada pelo runner e a inspeção estática. |
| 2026-12-11 | 5 | O Git preservou o teste da primeira chamada na árvore `f38de3ad6075e53e6ccd75f55fb75e3fcfc680de`. O Node executou um `assert.ok` escrito em várias linhas, formato que a inspeção atual não reconhece. O teste também substituía por `null` a resposta de `room.placeBomb` quando o método não existia, de modo que a falha não comprova que uma operação real processou o pedido. O YAML não fixa o modelo no comando do OpenCode. | Fixar `--model ollama/qwen3.5-dev` na próxima rodada e conferir o modelo reportado em ambas as chamadas. Manter o seletor e o validador atuais para medir o diagnóstico. Tratar a asserção multilinha em regressão de adaptador separada, preservando a exigência de exercitar a operação real. |
| 2026-12-11 | 5 | A rodada normal `20261211T101801658897Z-477ac1dfbf0e4b338a98911283ed1510` usou Evo 0.16.5. As quatro chamadas reportaram `qwen3.5-dev`. A segunda registrou `acceptance_not_delivered`. A retentativa voltou a editar `rooms.js` fora de `tests/`. Na quarta chamada, o Evo registrou `ORIGINAL_CHECKOUT_CHANGED` em `constants.js` e `rooms.js`. | O diagnóstico novo foi exercitado e não levou a um teste de aceite válido nessa rodada. Preservar as alterações no checkout principal para revisão. Separar o bloqueio externo da análise da criação de aceite. |
| 2026-12-11 | 5 | A regressão reproduziu a rejeição de `assert.ok` multilinha no adaptador Node. A 0.16.6 passou a reconhecer esse formato. Os três testes selecionados passaram, incluindo a rejeição de uma asserção que recebe apenas valores literais. | Repetir C01 em uma worktree limpa com o modelo explícito. Conferir se o teste gerado chama uma operação real antes de usar o resultado como evidência de aceite. |
| 2026-12-11 | 5 | Na execução `20261211T163253362296Z-137b6b5755a44365a60a43da686ea3e8`, o Evo 0.16.6 interrompeu as duas chamadas de `qwen3.5-dev` porque ambas editaram `server/battle-royale/rooms.js`. A rodada terminou com `REPEATED_ACCEPTANCE_SCOPE` após cerca de 425 segundos de agente. | Registrar a repetição da violação de escopo. A rodada terminou antes da validação do teste, portanto ficou inconclusiva para o reconhecimento de asserções multilinha no Bomber. |
| 2026-12-11 | 6 | Na 0.16.6, `test_guided_criterion_repairs_project_regression_before_next_criterion` passou em 15,68 segundos. O teste verifica `verify_suite` reprovado após o aceite de C01, preservação e correção do diff, C01 aprovado e só depois a criação de C02. | Usar essa evidência para a decisão do núcleo. Avaliar o desempenho do modelo em separado. |
| 2026-12-11 | 7 | Iniciada a matriz `python scripts/benchmark_qwen.py` na 0.16.6, com quatro cenários, uma repetição, 180 segundos por chamada, 30 segundos para validação e três tentativas. | Comparar os resultados por modelo e manter os limites da matriz durante a comparação. |
| 2026-12-11 | 8 | A worktree `.harness/diagnostics/fluxo-inicial-20261211-144536` reproduziu o checkout anterior à implementação. A CLI bloqueou na linha 23 de `tasks.md` por checkbox sem tarefa associada. | Usar uma segunda branch de diagnóstico com o ajuste de formatação já registrado no histórico do Bomber. Nenhum código de produção será copiado. |
| 2026-12-11 | 7 | No primeiro cenário, `acceptance-ready`, `ollama/qwen3.5-dev` passou no aceite independente em uma chamada, em 50,74 segundos. O OpenCode tentou acessar `waymodels/qwen3.8-27b`, mas o host retornou `ENOTFOUND` até o timeout. Uma consulta DNS independente confirmou a falha. `ollama list` mostrou apenas `qwen3.5-dev:latest`. | Encerrar a matriz conjunta após preservar o relatório `.harness/benchmarks/qwen-20261211-174546-593649Z.jsonl`. Executar os três cenários restantes com o modelo disponível e os mesmos limites. A comparação de capacidade com 27B fica inconclusiva enquanto o provedor estiver inacessível. |
| 2026-12-11 | 8 | Preparada a branch `diagnostico/fluxo-preparado-20261211-144707` no commit `52250a1`, derivado de `b9d5553` apenas com a correção dos marcadores de conformidade de `01a5196` e o `.gitignore` de `9af384c`. | Executar a reprodução nessa branch após a matriz local para evitar concorrência pelo mesmo modelo. |
| 2026-12-11 | 8 | `--plan-only --batch-size 10` na branch preparada selecionou de T-001 a T-032 na ordem esperada. | Executar esse lote com `fail-fast` e registrar o primeiro bloqueio antes de interpretar tarefas posteriores. |
| 2026-12-11 | 7 | No cenário local `repair-import`, a fase de diagnóstico alterou `labels.py` e criou `phase_report.json` fora de `tests/`. A execução terminou com `INCONCLUSIVE_ACCEPTANCE` em 181,80 segundos. | Contar como reprovação do cenário. Run e artefatos em `.harness/benchmarks/qwen-20261211-175403-807296Z.jsonl` e `.harness/benchmarks/artifacts/20261211T175403883639Z/`. |
| 2026-12-11 | 7 | Em `author-acceptance`, `qwen3.5-dev` fez três chamadas e atingiu um timeout em 351,63 segundos. O log mostra o próprio agente identificando a falha esperada e depois editando `labels.py` ainda em `test_first`. O Evo bloqueou com `REPEATED_ACCEPTANCE_SCOPE`. | A autoria do teste e a entrega do teste são problemas distintos. Usar a tentativa que chegou à falha esperada para orientar o próximo experimento de transição entre fases. |
| 2026-12-11 | 7 | Em `guided-criteria`, `qwen3.5-dev` fez três chamadas em 317,05 segundos. C01 passou por duas violações de escopo e terminou bloqueado com uma dúvida reportada. Somando os relatórios locais, houve uma aprovação em quatro cenários, nove chamadas e um timeout. O benchmark não recebeu contagem de tokens. | Manter os limites atuais como referência. O modelo passou com aceite fornecido. As três reprovações ficaram em diagnóstico ou criação do teste. A indisponibilidade do 27B deixa a comparação entre modelos inconclusiva. |
| 2026-12-11 | 8 | Iniciada a execução do lote preparado com Evo 0.16.6, `ollama/qwen3.5-dev`, duas tentativas, 180 segundos por agente e 30 segundos por validação. A primeira chamada começou em T-001-C01. | Registrar o estado de cada critério avaliado e o primeiro bloqueio. |
| 2026-12-11 | 8 | Na worktree vinculada, o OpenCode explorou caminhos absolutos do checkout principal e encontrou a implementação já existente. Interrompi a rodada de reprodução após observar essa contaminação. O checkout principal continuou com os mesmos dois arquivos modificados. | Repetir o lote num clone independente do commit `52250a1`, sem remote configurado, em `%TEMP%\evo-bomber-fluxo-20261211-1509`. Usar os mesmos parâmetros. |
| 2026-12-11 | 8 | A execução `20261211T181709769031Z-0a85e30260e54fcebe8ebb396b2afac3` no clone independente ficou `PARTIAL / INCONCLUSIVE_ACCEPTANCE`. A primeira chamada de T-001-C01 expirou sem teste. Na segunda, o agente escreveu um teste e criou `backend/src/` antes de terminar. O Evo executou o teste após o timeout, viu que já passava e bloqueou a implementação. Total de zero tarefas integradas, uma parcial e nove sem execução. | A rodada refuta o sucesso de ponta a ponta com os limites usados. Conservar a candidata e o relatório em `%TEMP%\evo-bomber-fluxo-20261211-1509\.harness\run_log.json`. |
| 2026-12-11 | 8 | Executei o mesmo `T-001-C01.py` preservado sobre a base e a candidata. Na base, retornou 1 porque `backend/src/` não existia. Na candidata, retornou 0. O diretório estava vazio e o Git registrava apenas o teste adicionado. O checkout principal continuou com as alterações locais em `constants.js` e `rooms.js`. | Distinguir o teste funcional da contaminação da validação inicial. A candidata registrável no Git e a árvore de trabalho observada pelo runner podem divergir quando a fase de teste cria diretórios vazios. |
| 2026-12-11 | 9 | Na regressão da CLI, o diretório vazio fez o teste passar antes da correção. Na 0.16.7, o teste falhou pela ausência do diretório na cópia e o Evo avançou para a implementação simulada. A reexecução do teste histórico também retornou 0 na worktree e 1 na cópia Git. Na primeira reprodução, o verificador confundiu a mensagem multilinha da asserção com erro de execução. | O runner Python reserva código 1 para asserção observada e usa código 2 para erro de execução. A regressão passou também com mensagem multilinha e saída no terminal. |
| 2026-12-11 | 9 | A execução com modelo `20261211T183158941881Z-6fc7dfa32efc41cc86867f7269ef6614` usou a primeira compilação da 0.16.7 em `%TEMP%\evo-bomber-aceite-git-0167`. As duas chamadas de `qwen3.5-dev` expiraram em T-001-C01 sem entregar um teste com asserção reconhecida. O Evo registrou `TIMEOUT_EXCEEDED`. | Encerrar a avaliação do isolamento com a evidência determinística e o teste histórico. A rodada nova não chegou à validação da cópia Git. O bloqueio de autoria permanece aberto. |
| 2026-12-11 | 9 | A seleção final passou em 13 testes, incluindo asserção multilinha, erro de execução, recuperação de escopo e confirmação da falha na árvore Git. | Atualizar a instalação local e manter separadas a verificação do runner e a medição de desempenho do modelo. |
| 2026-12-11 | Execução normal | A execução `evoharness run --speckit` começou às 16:04 com a 0.16.7. O YAML define `isolated: false`. Durante a consulta, o processo ainda estava ativo e `run_log.json` ainda era da rodada anterior. O Git já continha o commit `8edca3d`, que integrou somente as alterações locais em `constants.js` e `rooms.js`. O progresso registrou T-032 como concluída e o `tasks.md` passou a marcar os cinco critérios. O commit não contém lógica de colocação de bomba. | Registrar uma aprovação indevida do checklist. O modo não isolado não inferiu critérios de aceite para a tarefa. Aguardar o relatório final para determinar o caminho de validação usado nessa execução. |
| 2026-12-11 | Execução normal | O relatório `20261211T190604536523Z-53f045025c074c8db07aeeb2051932e7` confirmou `PASSED / preflight` para T-032. A validação inicial usou `tests/T-032.test.js` com o prefixo `T-032:` como aceite genérico e rodou a suíte geral. O teste verifica movimento e não cobre os cinco critérios de bombas. T-033 teve uma tentativa de aceite inconclusiva e foi interrompida por `Ctrl+C`. Outra execução `--speckit` iniciou às 16:08. | Reproduzir a aprovação indevida com uma tarefa pequena e critérios sem evidência própria. A coincidência entre o ID no título do teste e o ID da tarefa não basta para atestar os critérios. |
| 2026-12-11 | 10 | A suíte selecionada passou em 12 testes, incluindo a regressão que verifica o comando e as diretrizes nas duas fases. `opencode debug agents --standalone` reconheceu o agente `evo-qa` com escrita permitida em `tests/*`. A cópia independente usa 15 tentativas do YAML, modo isolado, TDD e `ollama/qwen3.5-dev` nas duas fases. | Comparar a execução desde T-001 e registrar o primeiro bloqueio. Usar a instalação 0.17.0 separada enquanto o Bomber original permanece executando na 0.16.7. |
| 2026-12-11 | 10 | A cópia independente está limpa no commit `17ceaea`, com todos os checkboxes de tarefas pendentes e os critérios de bombas revisados em `2bb23e3`. O planejamento confirmou T-001 como primeira tarefa. Antes da execução, `.harness/` continha apenas a nova configuração. A instalação separada confirmou `evoharness 0.17.0`. | Iniciar a comparação automaticamente após o processo original terminar, para evitar concorrência pelo mesmo modelo. Usar o novo agente primário somente no aceite e manter a instalação global da execução original. |
| 2026-12-11 | 10 | A rodada enfileirada foi pausada para aplicar a mudança solicitada para TypeScript na cópia de reinício. A constituição 3.0.0, a especificação, o plano e o checklist exigem TypeScript estrito para cliente, servidor e testes. | O planejamento continua selecionando T-001. A descoberta automática de aceites Node em `*.test.ts` precisa ser validada antes de reativar a rodada. Registrar a linguagem como variável adicional na comparação com a base histórica. |

## Decisão após as validações

O `qwen3.5-dev` implementou com aceite fornecido no Bomber e no benchmark. A geração e a entrega do teste de aceite continuam sendo o gargalo observado. O modelo chegou a escrever um teste funcional em cenários sintéticos e na reprodução histórica, mas prosseguiu para alterações de produção na mesma chamada. A correção do contexto e do diagnóstico teve regressões aprovadas e não produziu uma entrega automática aceita nas rodadas reais observadas.

A regressão do item 9 reproduziu a criação de um diretório vazio fora de `tests/`. Na 0.16.7, o Evo confirma a falha do aceite com uma cópia dos arquivos da árvore Git candidata. A regressão passou e verificou a transição para implementação e a integração de um arquivo rastreado. O teste gerado na rodada histórica confirmou o efeito da cópia Git. A nova rodada com o modelo expirou durante a criação do aceite. Também falta medir o efeito de limitar as escritas do agente de teste ao escopo desde o início da chamada. A comparação com o modelo 27B permanece bloqueada pela indisponibilidade do provedor configurado.

## Validação de implementação sem envelope na versão 0.18.1

**Validação com agente simulado concluída.** Os 268 testes da CLI passaram em sete grupos na versão 0.18.1. A [ocorrência T003](historico-de-problemas.md#13122026--t003-parou-após-três-respostas-sem-json-legível) motivou a remoção do limite fixo e a validação por evidência independente. Os testes cobrem a quarta tentativa com e sem alterações, o aceite de uma candidata válida sem envelope, a correção após falha funcional e a rejeição de edição do teste, impedimento explícito e saída com erro.

**Validação com modelo local pendente.** Na próxima rodada, confira `attempts[].validated_without_envelope`, `criteria_results` e o resultado final. Compare separadamente as falhas de formato e as falhas funcionais. A execução anterior usou a versão 0.17.2, sem decomposição automática.

## Planejamento por tarefa na versão 0.18.0

**Teste local com o Qwen pendente.** Verificar se dividir uma tarefa com várias entregas melhora a aprovação por tarefa inteira. O plano é obrigatório por padrão no TDD isolado. Até uma tarefa curta recebe uma chamada e pode continuar inteira.

Em repositórios temporários, o agente simulado dividiu uma tarefa em duas unidades. O EvoHarness bloqueou planos incompletos ou com edição de arquivos, detectou quando a segunda unidade quebrou a primeira e retomou uma implementação parcial sem refazer a primeira unidade. Uma tarefa curta com teste de aceite configurado manteve seu comando após o agente corrigir o plano. Os testes estão em `tests/test_decomposition.py` e `tests/test_isolated.py`.

Na leitura da T012 do projeto de referência, o EvoHarness identificou sete trechos, uma introdução e seis tipos. O agrupamento depende do agente. Essa leitura ainda não mede a qualidade da implementação.

Para comparar, use duas cópias limpas do mesmo commit com o mesmo YAML e modelo. Em uma, execute `evoharness run --speckit --isolated --tdd --batch-size 1 --no-decompose`. Na outra, execute `evoharness run --speckit --isolated --tdd --batch-size 1 --decompose`. Compare a ordem em `execution_plan`, o resultado do aceite e da regressão, chamadas, tempo, falhas por fase e tokens quando disponíveis. Inclua o custo de planejamento. Mantenha o resultado inconclusivo se o modelo, a tarefa ou a base divergirem.

**Validação de 13/12/2026.** A regressão da CLI passou nos 261 testes em sete grupos. O benchmark simulado contou a fase de planejamento nos quatro cenários. Os oito diagramas do guia de execução passaram no analisador Mermaid. A regressão detectou que o prompt de teste tinha perdido a orientação de preparar só as condições iniciais. O EvoHarness voltou a exigir que a operação pública produza o resultado, inclusive após recuperação de escopo. A telemetria também passou a distinguir unidades aprovadas de primeira de novas tentativas da mesma unidade.


## Comparar reaproveitamento de candidatas na versão `0.20.0`

A T003 deixou uma candidata parcial com 35 arquivos. A consulta local confirmou que a árvore atende aos limites atuais. A suíte sintética demonstrou que uma entrega pronta dispensa chamadas ao agente e uma parcial pode seguir para correção. Em 13/12/2026, a execução `2d47d2a8abb244e095f2356de5d109a0` reutilizou a candidata sem chamadas ao agente. Os nove testes de aceite passaram em 0,279 s e a regressão em 0,534 s. A árvore publicada em `cecb16d` coincide com a preservada. O commit `bc31d6b` regularizou a T003. A versão `0.20.1` inclui a marcação no commit da entrega. Na próxima tarefa, confira `git status --short` e `git show --stat HEAD` conforme o [histórico](historico-de-problemas.md).

Na raiz do projeto com execução isolada habilitada no YAML, use `evoharness run --speckit --batch-size 1`. Confira `reused_from` no diário, os aceites, a regressão, as chamadas e a publicação. Para o controle, use uma cópia independente na mesma base com `--no-reuse-candidate`. Compare chamadas, tempo e tokens por tarefa aprovada. Preserve os diários de ambas as rodadas. A partir de `0.41.0`, confira `restored_tree` nas duas cópias. Para medir a recuperação dentro da mesma execução, compare também com a versão anterior sob o mesmo orçamento, modelo e base. Conte perdas de aceite, divergências de arquivos e recorrências por diagnóstico.

## T004 · Verificar a MEL-18 com a versão `0.21.0`

A execução `dbd7546099424e589c846cc4cc408a5f` terminou sem aceite conclusivo. Repita na raiz do projeto com `evoharness run --speckit --batch-size 1`. Mantenha o modelo e o YAML da rodada anterior. Confira no diário se houve um teste com asserções nativas, quais entradas ele verifica, as durações dos controles e o resultado da regressão. Se a validação dispensar a implementação, confira que o arquivo de configuração não mudou. Compare as chamadas com as cinco tentativas de criação anteriores. A prova automática das duas entradas explícitas não resolve sozinha quais artefatos temporários são necessários.

Em 13/12/2026, um ensaio em repositório temporário usou o objetivo e o `.gitignore` da T004 com um agente simulado e o runner Node. A chamada entregou um teste com asserções nativas para as duas entradas e omitiu `hipotese_ou_duvida`. A execução concluiu sem alterar o arquivo e deixou o Git limpo. Esse ensaio isolou o fluxo de validação. A rodada com o modelo local continua pendente.

A rodada real de 13/12/2026 com `qwen3.5-dev` e `0.21.0` bloqueou na descoberta do teste antes de executar os controles. A [ocorrência da T004](historico-de-problemas.md#13122026--nova-ocorrência-na-t004-com-a-versão-0210) registra o teste recuperado e o resultado manual. Próxima validação proposta: verificar se o adaptador identifica e explica a divergência dos títulos e se o agente corrige o teste preservado antes de qualquer implementação.

### T004 · Recuperação do aceite com a versão `0.21.1`

Em 13/12/2026, o adaptador reconheceu os quatro títulos numerados da candidata anterior em uma pasta temporária. As três exceções comuns produziram o código 2. Os testes sintéticos demonstraram que o agente pode corrigir erros diferentes no mesmo arquivo e manter o escopo.

Na próxima rodada local, use `evoharness run --speckit --batch-size 1` na raiz do projeto. Compare a descoberta dos títulos, as recusas visíveis em `permission_denials`, os arquivos entregues e as chamadas por fase. As oito recusas da execução anterior vieram do histórico do OpenCode. Compare contagens somente quando a fonte for a mesma. Confirme os controles, a regressão e a árvore limpa antes de concluir a validação.

### 13/12/2026 · T004 aprovada com o modelo local

A execução `869ba1a110574a228052d3a4bc03295a` da versão `0.21.1` com `qwen3.5-dev` aprovou a T004. Foram duas chamadas de planejamento, duas de criação do aceite e uma de implementação. O histórico do OpenCode registrou zero recusas de permissão, ante oito na rodada anterior. Os cinco testes passaram e a regressão foi aprovada. O commit `d5fee33` incluiu `.gitignore`, `tests/T004.test.js` e `tasks.md`. A árvore ficou limpa.

O comando `git check-ignore` confirmou o efeito em arquivos de `dist/`, `node_modules/`, `*.tsbuildinfo` e `*.log`. Os testes gerados buscam texto e podem aceitar comentários. O agente usou títulos convencionais e alterou o produto. Esta rodada não exercitou títulos numerados nem a dispensa de implementação. A validação da qualidade das asserções permanece pendente.

## Perfis por etapa na versão 0.22.0

Em 14/12/2026, validamos a MEL-20 para permitir que o usuário escolha agentes por etapa sem editar o YAML à mão. A CLI controla as perguntas, a prévia, a revisão dos arquivos e a gravação. No Desktop, abra os detalhes de um projeto em modo CLI e escolha **Configurar agentes por etapa**. Use **Revisar alterações** para conferir os comandos, os arquivos e os caminhos de escrita. **Aplicar alterações** confirma a gravação. Se o projeto mudou, feche e reabra o assistente. Em caso de incompatibilidade, atualize o executável configurado para 0.22.0 ou posterior.

| Verificação | Evidência |
| --- | --- |
| CLI | 324 casos aprovados em seis grupos. A suíte inclui os 17 casos de `tests/test_profiles.py` e a consulta de capacidades. |
| OpenCode | A inspeção local do OpenCode 2.4.5 reconheceu os três perfis. As regras foram verificadas sobre exemplos de caminhos. O agente simulado validou a seleção dos comandos por fase. |
| Desktop | Build e sete testes do frontend passaram. Após instalar a CLI, os dois aceites de `python -m pytest -q tests_desktop/test_agent_wizard.py` passaram. O teste Rust compara os bytes gerados e as regras de diagnóstico em diretórios temporários. |
| Documentação | O analisador Mermaid validou os dez diagramas do fluxo. |

A validação cobriu a navegação em testes de componente e a comunicação do backend com a CLI. A rodada seguinte validou a navegação na janela nativa. A comparação de custos e recusas com um modelo real permanece um experimento separado. Os perfis não corrigem sozinhos um teste de aceite que simula o produto. Para comparar resultados, mantenha o mesmo projeto, revisão, tarefa e orçamento de tentativas. Varie um perfil por rodada e consulte `evoharness configure --metrics`.

## Perfis por etapa na versão 0.22.1

Em 14/12/2026, a regressão da CLI passou em seis grupos com 328 casos. Uma rodada específica de 34 testes de perfis, recuperação e OpenCode incluiu o novo caso de herança criado após o início da regressão. Os números têm sobreposição. O caso de retentativa registrou planejamento, QA e duas chamadas ao desenvolvedor, com o arquivo parcial preservado na última chamada.

Com a CLI instalada, os três testes de `python -m pytest -q tests_desktop/test_agent_wizard.py` passaram. O WebDriver abriu a janela nativa com dados temporários, escolheu comando personalizado, voltou, trocou para manutenção dos comandos e cancelou após a prévia. O teste conferiu os arquivos antes e depois e confirmou que a reabertura descartou as respostas. A comparação de gravação entre o backend e o terminal também passou.

A consulta local no Bomber identificou três perfis e as pastas `tests`, `src` e `public`. O leitor de eventos recuperou os cinco destinos da sessão antiga da T005. Essa consulta histórica não altera os diários antigos. A correlação automática depende dos dados disponíveis nas novas execuções. Os dez diagramas Mermaid passaram na análise sintática. Nenhuma tarefa do Bomber foi iniciada.

## Retentativas na versão 0.22.2

Em 14/12/2026, a regressão da CLI teve 330 aprovações e duas expectativas antigas de interrupção antecipada. Os casos de referência repetida e impedimento no segundo critério foram atualizados para exigir o limite configurado e passaram na reexecução direcionada com sete casos. A suíte completa não foi repetida após esses ajustes. Os três cenários novos de recuperação falharam antes da mudança e passaram depois. Os dez diagramas Mermaid passaram na validação sintática.

## Revisão pelo QA na versão 0.23.0

Em 14/12/2026, a T007 repetiu 64 vezes os mesmos casos de aceite na versão 0.22.2. A decisão foi separar o reparo de um teste desconectado da correção do produto. Três casos de regressão falharam antes da correção. Os quatro casos focados iniciais passaram depois dela.

Na leitura do diário em estado `interrupted`, o novo agrupamento reconheceu uma única combinação de falhas nas 64 reprovações. A análise estática da cópia preservada apontou `tests/T007.test.js:221` e identificou o indício de isolamento. Essa verificação usou os arquivos existentes sem chamar o modelo.

Na próxima execução com o modelo local, comparar as chamadas por etapa e as recusas de edição com a [ocorrência da T007](historico-de-problemas.md). Conferir se o QA corrige a função vazia antes da implementação e se o aceite falha na base, passa na candidata e preserva a regressão. A execução anterior continua usando a versão carregada no início.

A regressão da CLI passou nos 337 casos distribuídos em seis grupos. O Mermaid validou a sintaxe dos dez diagramas. A instalação local foi confirmada fora do repositório na versão 0.23.0.
## Experimento de contrato compartilhado em 14/12/2026

**Inconclusivo para entrega completa.** A hipótese era reduzir chamadas por tarefa aprovada sem dispensar o aceite e a regressão. O experimento externo usou EvoHarness 0.23.0, OpenCode, `qwen3.5-dev` local e os três perfis do projeto em cópias temporárias. Cada variante teve uma execução, até três tentativas por etapa e 150 segundos por chamada. A árvore inicial foi `2e548cd4b7767ba6a8aa58b4003bb15e3dbfbaa9`. A tarefa exigia um novo módulo com uma função pública que limitasse a pontuação a 0–100 e lançasse `TypeError` para entradas não numéricas. O nome ficou aberto.

| Variante | Chamadas reais | Tempo total | Evidência |
|---|---:|---:|---|
| A, fluxo atual | 4 | 28,93 s | O plano separou o título como primeiro critério. O QA não entregou o teste. |
| B, plano e contrato juntos | 3 | 18,76 s | O protótipo acrescentou um segundo formato ao prompt. Duas respostas só trouxeram o plano atômico. A terceira trouxe contrato e linhas completas em vez dos índices exigidos. |
| C, plano atômico fixo sem contrato | 3 | 26,10 s | Nenhum teste salvo. |
| D, mesmo plano com contrato | 3 | 66,04 s | O QA salvou o teste na terceira chamada. A importação do módulo novo falhou antes das asserções. |
| E, desenvolvedor isolado sem contrato | 3 | 42,61 s | Duas falhas de formato. A exportação CommonJS de `limitScore` não atendeu ao projeto ESM. |
| F, desenvolvedor isolado com contrato | 1 | 32,12 s | A exportação de `scoreLimit` funcionou e passou em seis entradas numéricas e quatro inválidas. |

C e D reproduziram um plano atômico sem chamar o planner. D e F reutilizaram o contrato extraído experimentalmente de B, cujo plano foi rejeitado. E e F receberam a tarefa sem o teste do QA. O comando `node --check` verificou apenas sintaxe. O verificador independente conferiu exportação, valores e exceções depois. Ao aplicar o teste de D separadamente, E falhou na importação. F passou na regressão e em três dos seis casos do QA. Os outros três falharam em `assert.instance`, ausente no runner. Não houve medição de tokens.

**Decisão proposta.** Avaliar um único formato de planejamento e tratar separadamente a validação de módulos ainda inexistentes. Manter a exigência de evidência funcional. Repetir em outras tarefas antes de mudar o padrão. Os scripts experimentais, diários, relatórios e logs estão localmente em `.harness/benchmarks/contrato-20261214/`. Os tempos de E e F excluem planejamento e QA.

## MEL-22 no Bomber

Em 24/12/2026, comparamos o planejamento da [T009](historico-de-problemas.md#t009-no-bomber-em-24122026) na base `493d6a8b65cf6bf970fa3230a7a205e6dace1267` do Bomber. O ensaio usou uma cópia Git sem remoto. Antes de chamar o agente, conferimos a árvore, o conteúdo do arquivo de tarefas e a igualdade do objetivo, restrições, caminhos e critérios com o diário original. A tarefa tinha 21 trechos. O perfil foi `evo-planner`, com OpenCode e o modelo local `qwen3.6-35b-a3b-ud-q6_k_xl`.

O ensaio chamou somente `OrchestratorLoop._plan_task`, com o agente real e o verificador Git. O orçamento da comparação foi de oito chamadas de até 300 segundos cada, com 32.000 caracteres de contexto. O perfil e as permissões do projeto foram preservados. A rodada original usou até 150 chamadas. Os tempos da tabela somam a duração das chamadas ao agente.

| Execução | Chamadas | Tempo | Resultado do planejamento |
| --- | ---: | ---: | --- |
| Original, `0.36.0` | 150 | 14.886,336 s | `PLANNING_FORMAT`, com 75 alternâncias entre dois diagnósticos. |
| Primeira comparação, `0.37.0` em desenvolvimento | 2 | 269,398 s | A primeira entrega indicou o trecho 1 para um símbolo ausente nesse trecho. O agente corrigiu o plano na segunda chamada. |
| Comparação final, `0.37.0` | 2 | 356,032 s | A primeira resposta indicou o trecho 1. O reparo apontou o trecho 2 e o segundo plano passou. |

O primeiro ensaio usou 95,823 s e 173,575 s de agente. O segundo usou 164,653 s e 191,379 s. As durações totais da fase, incluindo as verificações, foram 269,91 s e 356,60 s. Entre os ensaios reforçamos a validação do objeto externo e incluímos a indicação do trecho quando há uma correspondência única. As duas execuções produziram o mesmo plano atômico para `src/shared/tipos/carga.ts`. As quatro entregas foram classificadas como `type` e `new`.

| Trecho | Símbolo |
| --- | --- |
| 2 | `ChargeVariant` |
| 3 | `ChargeEstado` |
| 4 | `Charge` |
| 15 | `BlastWave` |

**Decisão.** O planejamento se recuperou nos dois ensaios reais. A interrupção por `PLANNING_CYCLE` foi comprovada separadamente com [respostas simuladas](cobertura-cli.md#mel-22). A amostra não identifica a causa exata da falha original nem permite prever o resultado de outras tarefas. O ensaio terminou antes da criação de testes e da implementação. O repositório original e a cópia mantiveram o commit base, a árvore limpa e o arquivo de tarefas intacto. A T009 continua pendente.

## 31/12/2026 · Comparação das MEL-11 e MEL-19

A hipótese da MEL-11 é que `compact` reduza tokens por tarefa aprovada sem reduzir a aprovação. A hipótese da MEL-19 é que `--progressive-recovery` recupere mais tarefas, ou empate em aprovações com menor consumo por recuperação. Em cada par, manter a base Git, o aceite, o modelo, a temperatura, o orçamento de chamadas e a tarefa. Contabilizar falhas no custo total. Três pares simples por melhoria permitem decidir sobre essa amostra. Uma mudança de padrão exigiria replicação em tarefas mais variadas.

O piloto combinou duas instruções incompatíveis. O adaptador de experimento pediu o conteúdo do arquivo, mas o EvoHarness pediu um envelope de conclusão. A rodada comparável usa o envelope com o conteúdo serializado em `resumo_alteracao`. O adaptador só grava dados JSON em `settings.json` no projeto descartável. Nenhum código produzido pelo modelo é executado. A rodada avalia a implementação com aceite pronto e não mede a criação de testes pelo agente.

### Protocolo e limites

A CLI instalada foi a `1.21.1` no commit `a1696ef`, em Windows. O servidor local PolyStrata carregou `qwen3.6-35b-a3b-ud-q6_k_xl` com contexto de 8.192 tokens. Cada chamada usou temperatura zero, até 180 tokens de saída e raciocínio estendido desativado na requisição. Os tokens vêm de `usage` do provedor. Os tempos incluem preparação e validação pela CLI. Os ensaios ocorreram durante outras verificações locais. Não há medição de energia ou preço monetário.

Cada tarefa começou em uma cópia limpa do mesmo commit dentro do par. A ordem dos formatos foi invertida no segundo par. A CLI usou `run --isolated --non-interactive --no-decompose --task` com teste de aceite Python pronto. O teste compara todo o JSON gravado, inclusive tipos e ausência de chaves extras. As tarefas foram estas.

| Tarefa | Requisito |
|---|---|
| `limits` | Três retentativas, 2,5 segundos convertidos para milissegundos e ativação booleana |
| `order` | Remover duplicatas em uma lista de regiões preservando a ordem e desativar o recurso |
| `nested` | Objeto aninhado com divisão, potências de dois e versão como texto |

Cada rodada contém três pares por melhoria. O piloto incompatível fica fora das métricas comparativas. Na rodada `paired`, o agente precisa serializar o arquivo no resumo. Na rodada `tool`, o modelo é obrigado a usar a ferramenta de teste `write_settings`, que recebe uma string JSON, grava apenas o arquivo autorizado e devolve o envelope ao EvoHarness. Essa rodada separa capacidade de edição de construção do envelope. Os resultados das integrações são apresentados separadamente.

Na MEL-11, cada tarefa tem uma chamada ao Qwen. A prova da decomposição em etapas é separada e usa o teste `test_planned_units_preserve_source_and_require_all_acceptances`, com agente determinístico. Na MEL-19, a primeira tarefa recebe uma falha de aceite injetada, a segunda recebe duas e a terceira recebe três antes da única chamada real ao Qwen. Isso exercita `diagnose`, `narrow` e `replan` com o mesmo histórico do controle e formato `standard`. As chamadas injetadas não usam tokens. O custo medido é o da recuperação controlada. A amostra não estima a frequência natural de falhas, nem o desempenho de sessões longas com OpenCode.

### MEL-11 · Formatos de prompt

Com edição por ferramenta, o formato compacto reduziu o consumo total de 3.182 para 3.017 tokens (5,2%) e preservou as três aprovações. O formato padrão continua recomendado para uso geral. A interação com um adaptador que exige JSON dentro de outro JSON não demonstrou a mesma confiabilidade.

| Integração | Formato | Aprovação | Entrada | Saída | Tokens por aprovação | Tempo total | Erros de formato do arquivo |
|---|---|---:|---:|---:|---:|---:|---:|
| Resumo | Padrão | 1/3 | 2.458 | 305 | 2.763 | 34,73 s | 2 |
| Resumo | Compacto | 0/3 | 2.291 | 326 | Indefinido | 32,77 s | 3 |
| Ferramenta | Padrão | 3/3 | 3.064 | 118 | 1.060,7 | 32,94 s | 0 |
| Ferramenta | Compacto | 3/3 | 2.884 | 133 | 1.005,7 | 31,92 s | 0 |

Cada linha soma três chamadas reais. O teste de contrato do prompt confirmou a preservação dos critérios e restrições. A validação separada da decomposição e os testes de memória passaram na seleção de 75 testes da CLI. Consulte os [registros individuais com o piloto separado](evidencias/mel-11-2026-12-31.json).


### MEL-19 · Recuperação progressiva

Mantenha `--progressive-recovery` como opção. O Qwen recuperou todas as tarefas nos dois modos. A orientação progressiva consumiu 2,3% mais tokens por recuperação com o resumo e 1,9% mais com a ferramenta. A amostra não permite concluir se a opção ajuda em falhas espontâneas mais difíceis.

| Integração | Modo | Recuperadas | Tokens de entrada | Tokens de saída | Tokens por recuperação | Tempo total |
| --- | --- | --- | --- | --- | --- | --- |
| Resumo | Padrão | 3/3 | 3.080 | 348 | 1.142,7 | 52,43 s |
| Resumo | Progressivo | 3/3 | 3.150 | 356 | 1.168,7 | 54,24 s |
| Ferramenta | Padrão | 3/3 | 3.682 | 118 | 1.266,7 | 44,91 s |
| Ferramenta | Progressivo | 3/3 | 3.754 | 118 | 1.290,7 | 46,12 s |

Cada linha soma seis falhas injetadas e três chamadas reais ao modelo. Consulte os [registros individuais](evidencias/mel-19-2026-12-31.json). O piloto fica fora da comparação.
