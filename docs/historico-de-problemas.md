# Histórico de problemas do EvoHarness

Registro das falhas observadas até 8 de dezembro de 2026 durante o desenvolvimento e o uso do EvoHarness. Os casos de execução usam principalmente o projeto `bomber-remake`, com OpenCode e Qwen 27B, no Windows. As propostas com escopo e critérios de conclusão estão no [backlog de melhorias](backlog-de-melhorias.md).

## Retentativas, rollback e memória

| Problema observado | Correção ou limite atual |
| --- | --- |
| O agente atingia o timeout depois de editar, enquanto ainda havia trabalho que podia ser verificado. O rollback podia descartar uma candidata útil e provocar repetição. | O EvoHarness valida pelos aceites conhecidos quando o escopo permite. Se a validação da candidata isolada expirar com um checkpoint registrado, `run --resume ID` permite repetir a validação sem nova chamada ao agente. O timeout de validação pode ser configurado separadamente. |
| No benchmark `repair-import`, o Qwen local modificou o produto durante o diagnóstico. Outro caso reproduziu um código de saída 1 com asserção presente no arquivo, mas nunca executada. | O diagnóstico isolado verifica o escopo, preserva o erro original e repete a tentativa quando possível. O aceite Python independente gerado é reprovado como inconclusivo quando a saída 1 não vem acompanhada de uma asserção observada no teste. As duas regressões falharam antes da correção. |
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
