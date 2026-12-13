# Histórico de problemas do EvoHarness

Registro das falhas observadas durante o desenvolvimento e o uso do EvoHarness. As propostas com escopo e critérios de conclusão estão no [backlog de melhorias](backlog-de-melhorias.md).

## 13/12/2026 · T003 parou após três respostas sem JSON legível

O EvoHarness `0.17.2` encerrou a T003 de `bomber-remake-reinicio` em `PARTIAL` com `AGENT_FORMAT_ERROR`. O diário `.harness/state/743e0f99de9742039f116afbc9e5c342.json` registra a criação do teste por `muse-ember-1.1-free` e quatro chamadas de implementação a `qwen3.5-dev`. Nas tentativas globais 2, 3 e 5, o EvoHarness não encontrou um objeto JSON legível. Na 4, os arquivos declarados divergiram das mudanças reais.

O contador de erros de formato encerrou a etapa na terceira ocorrência, mesmo com `max_retries: 15`. O erro de escopo intermediário não zerou o contador. A worktree preservou 35 arquivos no índice, cuja árvore coincide com o checkpoint `9d4dcec9be7667b384f993c1d6565c6b55f47387`. A implementação ficou sem aprovação e sem integração. A causa das respostas ilegíveis permanece em aberto.

**Correção na versão 0.18.1.** O EvoHarness removeu o limite fixo de três erros de formato para respeitar o orçamento configurado. Para que uma resposta sem JSON não descarte trabalho verificável, a implementação isolada pode seguir para os aceites conhecidos quando o agente encerra com sucesso e o diff passa nas verificações de escopo. O teste `test_isolated_format_recovery_respects_yaml_and_requires_valid_evidence` reproduziu quatro falhas antes da correção e passou nos sete cenários depois dela. A execução original continua preservada.

Para preservar a evidência mesmo quando a correção ficar pendente, o `AGENTS.md` passou a exigir o registro de cada problema e de cada implementação, incluindo motivo e validação. Esta ocorrência foi conferida no relatório, no diário, no Git e na condição de parada de `core/loop.py`.

## Retentativas, rollback e memória

| Problema observado | Correção ou limite atual |
| --- | --- |
| O agente atingia o timeout depois de editar, enquanto ainda havia trabalho que podia ser verificado. O rollback podia descartar uma candidata útil e provocar repetição. | O EvoHarness valida pelos aceites conhecidos quando o escopo permite. Se a validação da candidata isolada expirar com um checkpoint registrado, `run --resume ID` permite repetir a validação sem nova chamada ao agente. O timeout de validação pode ser configurado separadamente. |
| No benchmark `repair-import`, o Qwen local modificou o produto durante o diagnóstico. Outro caso reproduziu um código de saída 1 com asserção presente no arquivo, mas nunca executada. | O diagnóstico isolado verifica o escopo, preserva o erro original e repete a tentativa quando possível. O aceite Python independente gerado é reprovado como inconclusivo quando a saída 1 não vem acompanhada de uma asserção observada no teste. As duas regressões falharam antes da correção. |
| No Bomber, o Qwen local editou `rooms.js` em duas chamadas de criação de aceite de 660 segundos, sem chegar ao runner. | A nova chamada destaca o arquivo de teste e a restrição de escrita. Se os mesmos caminhos forem alterados na tentativa seguinte, a etapa termina com `REPEATED_ACCEPTANCE_SCOPE`. A regressão também cobre códigos de saída diferentes entre tentativas. |
| Uma rodada local deixou um teste na worktree, mas uma resposta sem envelope adiou sua execução. Em outras tentativas, a escrita fora de escopo só apareceu depois do timeout. | A criação isolada verifica o teste descoberto quando falta o envelope e o diff fica dentro do escopo. Uma asserção ausente continua inconclusiva. A chamada pode ser interrompida ao detectar escrita fora de `tests/`, com registro separado do timeout. |
| Na rodada local que confirmou a interrupção em 36 s, o teste corrigido não conseguiu importar um módulo da raiz. Na tentativa seguinte, o agente capturou a asserção e saiu com código de erro de ambiente. | O verificador Python inclui a raiz nas importações. Quando observa uma asserção e o script sai com código 2, orienta o agente a deixar a asserção propagar e preserva a classificação inconclusiva. |
| O Qwen local ficou bloqueado tentando escrever o aceite de C01 no benchmark de dois critérios. | Com exemplos versionados para cada função Python, o Evo comprovou as duas falhas iniciais e o Qwen local implementou os dois critérios em duas chamadas. [Evidência com o Qwen local](benchmark-de-prompts.md#evidência-com-o-qwen-local) |
| Duas tentativas da T-032-C01 expiraram sem diff na worktree isolada. No mesmo intervalo, quatro arquivos apareceram alterados ou criados no checkout principal. | A execução isolada confere o checkout antes e depois dos comandos e bloqueia o lote com `ORIGINAL_CHECKOUT_CHANGED` quando detecta divergência. A regressão escreve no checkout por caminho absoluto, expira e confirma que o Evo preserva ambas as árvores. [Proteção do checkout principal](fluxo-de-execucao.md#proteção-do-checkout-principal) |
| O OpenCode registrou limite por chave perto do fim de uma tentativa. O encerramento local deixava sem evidência a interrupção da sessão. | Em timeout e `Ctrl+C`, o adaptador do OpenCode v2 solicita a interrupção da sessão privada e verifica seu estado antes de encerrar o processo. A suíte cobre cancelamento confirmado e falha da API. [Fluxo de cancelamento](fluxo-de-execucao.md#cancelamento-do-agente) |
| Em uma nova rodada, o agente repetia a exploração embora a causa anterior estivesse no registro. Isso aconteceu após uma reinicialização durante a criação do aceite da T-032. | O primeiro prompt de cada etapa recupera o último diagnóstico compatível quando contrato, fonte, branch e commit base coincidem. Uma nova rodada parte do commit base. A retomada da tentativa exata interrompida em `running_agent` continua pendente. |
| Resumos longos foram rejeitados antes que a CLI verificasse o trabalho. O caso ocorreu com limites de 500 e 1000 caracteres, tanto na criação do aceite quanto na implementação. | O resumo passou a ser opcional. `max_envelope_text_chars` controla apenas a exibição, com padrão de 500. Para erros de formato, a CLI pede a correção do envelope com o diff preservado quando ele está dentro do escopo. Se o erro persistir, o diagnóstico final é `AGENT_FORMAT_ERROR`. |
| O agente expirou sem produzir uma asserção e o estado final exibiu `UNKNOWN_FAILURE`. Duas tentativas chegaram ao limite de 660 segundos cada. | A criação isolada do aceite registra `agent_timeout` e pode terminar com `TIMEOUT_EXCEEDED`. Na recuperação de contexto, o código 124 também permite interpretar os registros legados desse caso. |

[Fluxo e retomada](fluxo-de-execucao.md) · [Regressões da execução isolada](../tests/test_isolated.py)

## Definição da tarefa e evidência de aceite

| Problema observado | Correção ou limite atual |
| --- | --- |
| O leitor estrito do Spec Kit bloqueou em `checkbox sem tarefa associada` ao encontrar um checklist constitucional antes da lista de tarefas. | No projeto piloto, os cinco itens auxiliares foram convertidos em marcadores comuns. O suporte a checklists auxiliares continua no backlog como MEL-06. |
| A T-032 foi aprovada sem chamada ao agente porque `tests/T-032.test.js` passava. O teste exercitava movimento autoritativo. A tarefa era sobre o sistema de bombas. | A aprovação foi reaberta no projeto piloto. No Spec Kit isolado, a validação inicial usa aceites declarados. A descoberta durante a criação de aceite considera os arquivos alterados nessa etapa. Um ID coincidente deixa de ser evidência suficiente. |
| O checklist da T-032 pedia uma explosão em quadrante 3×3 com centro livre. A especificação do mesmo projeto descrevia uma cruz em quatro direções. | O commit `2bb23e3` do projeto piloto alinhou os critérios do checklist à especificação. A solicitação de decisão ao usuário pelo Desktop continua proposta na MEL-07. |
| O agente criou um teste que falhava ao importar um módulo ausente, antes de executar a asserção. Em outra tentativa, um teste com lógica simulada passou antes de existir implementação. | O teste precisa exercitar o requisito na interface do projeto e chegar a uma falha funcional. No fluxo guiado, o próximo prompt recebe o erro observado e pede a correção do teste. Quando o diff atende às restrições, o teste é preservado para essa correção. |
| Uma rodada recebeu `--verify "node --test tests/T-032-bombas.test.js"` sem que o arquivo existisse. O Node reportou a ausência em 0,131 s, mas a CLI interpretou o código 1 como falha funcional e chamou o agente duas vezes por 660 s. | A CLI registra o aceite como inconclusivo e bloqueia com `ACCEPTANCE_TEST_NOT_FOUND`, antes de chamar o agente. A regressão cobre tanto o arquivo ausente quanto um teste executável com falha de asserção. |
| O agente recebia uma tarefa agrupada inteira, relia documentos extensos e consumia o tempo de criação do aceite sem chegar à implementação. | A MEL-09 passou a guiar o Spec Kit isolado com TDD por critério quando a tarefa não tem um `--verify` explícito. O prompt usa o objetivo do critério, os trechos referenciados da especificação e a falha relevante. O ciclo avança após validar o critério atual e reexecuta todos os aceites antes da publicação. |

[Backlog de melhorias](backlog-de-melhorias.md) · [Diagnóstico do aceite](fluxo-de-execucao.md#diagnóstico-do-aceite)

## Uso no Windows e saída da CLI

- A execução isolada foi bloqueada quando a correção do `tasks.md` ainda estava como alteração local. A CLI passou a indicar que a árvore do Git está suja, informar branch e repositório e mostrar até 20 linhas no formato de `git status --short`.
- O Windows bloqueou a substituição do `evoharness.exe` quando uma rodada estava em uso. Durante o bloqueio, a instalação em um ambiente separado permitiu verificar a versão nova sem encerrar a execução. Use `evoharness --version` e `Get-Command evoharness` para distinguir a versão e o executável realmente em uso.
- A preparação do Desktop exigiu distinguir o build da interface do build nativo. O comando `npm run tauri -- build --no-bundle -- --locked` foi validado no Windows e gerou o executável. Os testes gráficos e os testes sem janela usam comandos próprios. [Build do Desktop](../README.md#gerar-o-evoharness-desktop-no-windows)

## Evidências do caso T-032

Os IDs abaixo correspondem a arquivos em `.harness/state/` no projeto piloto. Eles permitem localizar a evidência local quando os registros estiverem disponíveis.

| Execução | Evidência |
| --- | --- |
| `135d3aa4bfd14e819c18b50a508d6ecd` | A primeira tentativa falhou ao carregar `bombs.js`. Após a reinicialização, o estado permaneceu em `running_agent`, na segunda tentativa de criação do aceite. |
| `e10f18018d9b471ba41049db9a9fa756` | Duas chamadas atingiram 660 s. O diagnóstico final foi `UNKNOWN_FAILURE`, embora o agente tenha retornado 124. |
| `b8cdc0f047864cfd9aa797943744cbf3` | Após corrigir os critérios da T-032, duas chamadas ainda expiraram durante a criação do teste. A CLI registrou `TIMEOUT_EXCEEDED` e a implementação não começou. |
| `4bde4a821129472fa7f2a8277ecae7c1` | O caminho passado em `--verify` não existia. A CLI antiga chamou a implementação e terminou com `TEST_ASSERTION_FAILURE`. |
| `cd5b649a095d4dc080df84561ec87185` | No fluxo por critério, a primeira resposta do Qwen excedeu o limite do envelope. A tentativa seguinte confirmou a falha funcional do aceite da T-032-C01. Na consulta de 8 de dezembro, o registro já indicava a chamada de implementação desse critério. |

O avanço da T-032-C01 comprova que o fluxo chegou à implementação após corrigir o formato da resposta. A aprovação do critério e a conclusão da T-032 ainda exigem evidência de aceite e integração.

## Teste de aceite sem interface definida no Bomber

Na execução `67cc7b5093504400869433b127eff250`, o primeiro critério de T-032 teve um erro de execução no teste, um falso positivo em simulação e um bloqueio após alteração no checkout original. Na execução seguinte (`87fe8c2417904ab3b676286ded47ddbf`), a versão 0.14.1 bloqueou C01 antes da primeira chamada por falta de metadados extras no checklist. A correção transferiu essa investigação para a etapa de criação do aceite. A regressão executa o ciclo de falha e aprovação usando o critério original e verifica que o Evo registra uma eventual dúvida de produto no critério correspondente.

## Caminho absoluto de um arquivo de regras em execução isolada

Em um repositório descartável, uma sessão aberta na worktree recebeu o caminho absoluto de `AGENTS.md` no checkout principal. O agente de teste gravou ao lado desse arquivo e o EvoHarness registrou `ORIGINAL_CHECKOUT_CHANGED`. Agora o EvoHarness usa o caminho correspondente na worktree. O teste em `tests/test_opencode.py` confirma a escrita na árvore da tarefa e a integração depois da validação. O OpenCode 2.4.5 informou a worktree como diretório da sessão no teste local. O Bomber usa caminhos relativos em `rules_files`, portanto essa reprodução não identifica a origem da escrita registrada na execução `7b7d8f87f749404ea51c12eb1a66302d`.

## Teste novo que passa ao simular o servidor

No Bomber, a execução `9ce8a670ca874d28b0921620c3f23b95` preservou o teste de C01 na worktree. O teste passava porque simulava a resposta do servidor. A segunda chamada terminou com `AGENT_FORMAT_ERROR`, antes de verificar um aceite corrigido. Agora o Evo informa o caminho preservado e pede que a asserção exercite o ponto de entrada real. Durante a criação do aceite, o Evo também pode rodar um teste descoberto quando a transcrição contém apenas JSON alheio ao protocolo de resposta. A regressão comprova a falha do teste corrigido contra o código existente e a aprovação após a implementação.

Na rodada `bfb18407211f467985a1e118f90cb0e0`, o teste chegou a importar o código do servidor, mas atribuiu diretamente o valor que a asserção verificava. O runner aprovou esse teste antes da implementação e o Evo recusou o aceite. A orientação inicial e a de reparo agora pedem que o teste prepare o estado inicial, chame a operação real e confira o efeito produzido pela chamada. A regressão reproduz tanto a simulação quanto a atribuição direta com uma tarefa descartável de alteração de estado.

## Teste que chama uma operação ausente

Na execução `32fedb6e096148bfb23a55ff3ed508f0`, a CLI 0.14.6 encontrou um erro de execução em C01 porque o teste chamava uma operação ausente. Na tentativa seguinte, o teste aprovava a ausência da operação. A terceira tentativa alterou código de produção durante a criação do aceite e foi interrompida. Quando o runner indica erro de execução, o Evo agora aponta o teste preservado e orienta o reparo por uma interface existente. A regressão cobre o reparo seguido de falha funcional e o bloqueio que registra a decisão de produto necessária.

## Referência inválida encerrou a investigação na primeira chamada

Na execução `bf6f698951e94073b6745990c9f218a5`, a versão 0.15.0 recusou um caminho inventado pelo agente e encerrou antes de criar o teste. A investigação agora pode usar as tentativas de `max_retries` para corrigir a resposta. A regressão confere a passagem da referência rejeitada e de caminhos rastreados ao agente, a criação do aceite após o reparo e a parada quando o erro se repete.

Na rodada `bc492b8e094f496cbfb971660b51efee`, a lista de caminhos permitiu ao agente citar um arquivo existente, mas ele ainda descreveu uma operação ausente no código. Agora a investigação recebe trechos numerados de arquivos rastreados desde a primeira chamada. O teste de regressão verifica a busca por um identificador compartilhado e o reaproveitamento do recorte na recuperação.

## Falha incondicional em aceite liberou a implementação

Na execução `4ac8f2e631e240d9a7813156240e5d3d`, a versão 0.15.2 liberou a implementação depois que um teste de C01 falhou. O teste preservado continha um `assert.fail()` no fim do cenário, que impediria a aprovação até com o comportamento implementado. As três tentativas de implementação expiraram. O Evo agora encaminha esses casos para reparo quando o adaptador reconhece a falha incondicional. Testes de regressão exercitam a correção e a passagem de um cenário que falha somente sob condição.

Na execução `58b88d205b1f4994b45bb1b667d16a4f`, três respostas inválidas na investigação impediram a primeira tentativa de escrever o aceite. O fluxo padrão do Spec Kit isolado agora entrega os trechos diretamente à criação do teste. A regressão registra os trechos e confirma a sequência de criação, falha funcional e implementação sem uma chamada intermediária.

## Implementação parcial descartada entre tentativas

Na execução `4ac8f2e631e240d9a7813156240e5d3d`, o agente deixou mudanças antes do timeout, mas o aceite continuou reprovado e o Evo restaurou o estado anterior. A implementação isolada agora preserva a candidata dentro do escopo e concentra a retentativa na primeira falha do aceite. A regressão cobre recuperação com e sem timeout, parada quando a árvore volta a falhar e restauração da candidata preservada após alteração indevida do teste. A rodada `08f24b7e85f54041857ebaaefe49bae3` foi interrompida enquanto o agente ainda escrevia o aceite e preservou o teste para inspeção.
