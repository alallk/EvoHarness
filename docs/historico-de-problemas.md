# Histórico de problemas do EvoHarness

Registro das falhas observadas durante o desenvolvimento e o uso do EvoHarness. As propostas com escopo e critérios de conclusão estão no [backlog de melhorias](backlog-de-melhorias.md).

## 13/12/2026 · Reinicialização local do EvoHarness

**Implementado na versão 0.19.0.** Para repetir experimentos em um projeto sem carregar memória, configuração nem candidatas antigas, `reset` mostra uma prévia e `reset --apply` recria a instalação padrão. O comando usa o bloqueio do projeto e o instalador existente. A marcação do Spec Kit e os commits integrados são preservados.

Durante os testes, a primeira implementação aceitou `--app` como confirmação e permitiu apagar arquivos rastreados pelo repositório superior ao indicar um subdiretório. Os testes `test_abbreviated_apply_cannot_discard_data` e `test_reset_refuses_nested_project_with_tracked_data` falharam antes da correção e passaram depois. A CLI agora exige a opção completa e verifica o índice do Git também nos subdiretórios. A suíte `tests/test_reset.py` cobre ainda worktrees com alterações ou ausentes, branches órfãs, bloqueios, personalizações e vínculos externos. O projeto de referência recebeu apenas a prévia.

## 13/12/2026 · T003 parou sem entregar o teste de aceite

Na execução `20261213T074659728870Z-b6531822acf746239916044ecc0b38f5` do EvoHarness `0.18.1`, o diário `47c766a295484c05883453cac23f74aa.json` registrou `BLOCKED / INCONCLUSIVE_ACCEPTANCE`. O planejamento corrigiu uma resposta inválida e manteve a tarefa inteira. O separador de trechos preservou a lista entre parênteses como uma única unidade.

Na tentativa 3, o agente `qwen3.5-dev` criou cinco arquivos `index.ts` com comentários e `export {}` em `tests/`. A declaração de arquivos divergiu do Git. Nas tentativas 4 e 5, a árvore coincidiu com a base e o EvoHarness registrou `acceptance_not_delivered`. A regra de falha repetida em `core/loop.py` encerrou a etapa antes do limite de 15 tentativas. A implementação não começou. O EvoHarness removeu a worktree vazia e preservou a execução parcial anterior.

**Pendente.** Avaliar se o planejador deve expor listas entre parênteses e como orientar outra tentativa quando o agente cria arquivos da própria entrega em vez do teste. A última rodada não permite concluir se a implementação anterior passa nos testes.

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
| No Bomber, o Qwen local editou `rooms.js` em duas chamadas de criação de aceite de 660 segundos, sem chegar ao runner. | A nova chamada destaca o arquivo de teste e a restrição de escrita. A partir da CT05-09, a repetição pode encerrar a etapa com `REPEATED_ACCEPTANCE_SCOPE` quando o saldo acabar. A regressão também cobre códigos de saída diferentes entre tentativas. |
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

Em 14/12/2026, a revisão das rodadas de 13/12 da T007 (0.21.1) identificou dois bloqueios por ORIGINAL_CHECKOUT_CHANGED, em e1f0a633 e 5993b4aa. Na última, o histórico do OpenCode confirma escritas fora da worktree em grade.ts, superficie.ts, estado-colapso.ts e index.ts. O Git também mostra alterações nos dois manifestos npm. A origem da escolha do caminho permanece em investigação. O bloqueio impediu a integração, mas o checkout ficou alterado. Pendente.

Em um repositório descartável, uma sessão aberta na worktree recebeu o caminho absoluto de `AGENTS.md` no checkout principal. O agente de teste gravou ao lado desse arquivo e o EvoHarness registrou `ORIGINAL_CHECKOUT_CHANGED`. Agora o EvoHarness usa o caminho correspondente na worktree. O teste em `tests/test_opencode.py` confirma a escrita na árvore da tarefa e a integração depois da validação. O OpenCode 2.4.5 informou a worktree como diretório da sessão no teste local. O Bomber usa caminhos relativos em `rules_files`, portanto essa reprodução não identifica a origem da escrita registrada na execução `7b7d8f87f749404ea51c12eb1a66302d`.

## Teste novo que passa ao simular o servidor

Em 14/12/2026, na rodada em andamento `d7499fe473124f618038b5e157e62e67` da versão 0.22.2, a T007 voltou a receber um aceite desconectado do produto. O plano agrupou os 13 fragmentos em uma unidade. Até a chamada 142, houve 36 chamadas de QA e 102 de implementação. As 64 validações da implementação reprovaram os mesmos casos 4, 5 e 12. O arquivo `tests/T007.test.js` verifica objetos locais e espera uma exceção de uma função vazia. O perfil de implementação recebeu 132 recusas ao tentar editar o teste. Na versão 0.23.0, o adaptador identifica verificações de exceção com função vazia. O EvoHarness também solicita [revisão pelo QA](fluxo-de-execucao.md#revisão-do-teste-de-aceite) quando encontra indícios de um teste desconectado após falhas recorrentes. A validação na T007 com o modelo local continua pendente.

Em 14/12/2026, na execução `ed496f001ff84546a2ca9a0c5ddfa29d` da versão 0.23.0, a T007 voltou ao QA após três reprovações. Até a tentativa 49, houve 33 revisões, 31 erros de escopo e 143 recusas de permissão. Houve uma consulta ao checkout principal e criação de `tests/T007_grade.test.js` fora do arquivo permitido. O aviso de escopo também ocorre quando a árvore não muda. O QA não entregou uma revisão válida nesse intervalo. Pendente distinguir as causas no feedback e verificar o efeito das recusas na repetição.

Investigação em 14/12/2026, até a tentativa 49 da mesma rodada. Das 31 ocorrências de `agent_scope` na revisão, 28 mantiveram a árvore anterior, incluindo 21 sem recusas. Apenas três produziram arquivos extras. A condição em `core/loop.py` trata ausência de mudança como violação e substitui a orientação anterior pelo erro genérico. O arquivo novo de produto existe na candidata 16 e está ausente na base apresentada ao QA. O agente tentou editar `src/shared/tipos/grade.ts` por caminho relativo 38 vezes. A falta de contexto sobre a candidata pode contribuir para essas tentativas, mas a causa de cada chamada sem alteração permanece desconhecida. Proposta pendente de validação em tarefa genérica com módulo novo e revisão sem edição. Preservar o diagnóstico, distinguir falta de progresso de saída do escopo e fornecer a interface pública da candidata para leitura sem alterar a base do teste.

O contador `failure_occurrence` registrou 1 nas 64 reprovações. O agrupamento depende da árvore e da mensagem completa, incluindo durações variáveis do TAP. A contagem atual não permite identificar a recorrência pelos casos reprovados. Corrigido na versão 0.23.0. A implementação agrupa falhas por critério e nomes dos casos reprovados em TAP. A regressão em `tests/test_acceptance_recovery.py` reproduziu a contagem incorreta com árvores diferentes e confirmou a sequência 1, 2, 3 após a correção.

Em 14/12/2026, a revisão da T007 de 13/12 (0.21.1) confirmou a variante em que a simulação falha. Em d6bd1ee5, tests/T007.test.js importa apenas o runner e as asserções, cria os dados localmente e espera exceções de três funções vazias. As quatro rodadas seguintes reutilizaram o aceite 47f948a39aaaeb1b858ae051c0d6384f29dbf6a4. Cinco validações registraram as mesmas cinco falhas e nove das onze tentativas de implementação registraram saída 124. Pendente validar o vínculo do teste com o produto antes de congelar ou reutilizar o aceite.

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


## 13/12/2026 · Nova execução repetia trabalho já preservado na T003

**Estado** · [MEL-16](backlog-de-melhorias.md) implementada. Validação da T003 concluída em 13/12/2026.

A execução `743e0f99de9742039f116afbc9e5c342` preservou 35 arquivos e 308 linhas alteradas após `agent_format`. A rodada seguinte partiu da mesma base sem aproveitar a candidata. O histórico transferia o diagnóstico e a nova worktree começava do commit base.

A versão `0.20.0` verifica a compatibilidade e revalida o trabalho antes de planejar. Em `tests/test_candidate_reuse.py`, o caso de entrega pronta falhou antes da correção e passou depois sem chamar o agente. A seleção local reconheceu a árvore da T003 em leitura. A execução `2d47d2a8abb244e095f2356de5d109a0` aprovou a T003 sem chamadas ao agente. O commit `cecb16d` reproduziu a árvore preservada.


## 13/12/2026 · Falha ao carregar o diagnóstico sem reaproveitar a candidata

Durante a implementação da MEL-16, uma nova execução na mesma base parou com `name 'path' is not defined` antes de enviar o diagnóstico ao agente. A função de leitura passou a devolver o identificador da execução, mas a montagem da mensagem ainda usava a variável removida `path`.

**Estado** · Corrigido na versão `0.20.0`. A mensagem usa o identificador devolvido pela leitura. O novo caso `test_new_isolated_round_recovers_feedback_only_for_matching_base[disabled]` reproduziu a falha com `--no-reuse-candidate` antes da correção. Os três casos passaram após a correção, incluindo a troca de base, que impede o uso do diagnóstico antigo.


## 13/12/2026 · Checkbox da T003 ficou fora do commit

**Estado** · Corrigido na versão `0.20.1`. Após a execução isolada `2d47d2a8abb244e095f2356de5d109a0`, o Git registrou 35 arquivos em `cecb16d`. O único diff local troca `[ ]` por `[x]` na T003 de `tasks.md`. A árvore suja impede a próxima execução isolada. A causa foi confirmada. O EvoHarness marcava o checklist no checkout principal depois de integrar o commit. Um teste também exigia que a tarefa permanecesse aberta em `HEAD`.

O EvoHarness agora marca a tarefa na worktree após a validação e inclui a marcação no commit. O caso `published` de `tests/test_candidate_reuse.py` falhou com `M tasks.md` antes da correção. Depois, confirmou a árvore limpa, o conteúdo de `HEAD` e uma nova execução sem chamadas ao agente. A T003 já integrada recebeu apenas a marcação pendente no commit `bc31d6b`.

Durante a validação, uma importação ausente de `SpecKitProgress` bloqueou a publicação e o repositório temporário de um teste expôs `?? .harness/`. A importação foi corrigida e o teste passou a ignorar os dados locais do EvoHarness como no projeto instalado.

O cenário de validação inicial confirmou que o commit pode conter apenas o checklist. O teste consultava `attempts` na raiz do diário, onde o campo pode estar ausente quando o agente não é chamado. A verificação usa `result.attempts`. Os 291 casos da CLI passaram considerando as reexecuções dos casos corrigidos. A retomada após interrupção do registro de progresso preservou o commit com a marcação.

## 13/12/2026 · T004 bloqueada na criação do teste de aceite

**Estado** · Mitigação parcial na versão `0.21.0`. Na versão `0.20.1`, a execução `dbd7546099424e589c846cc4cc408a5f` com `qwen3.5-dev` terminou em `INCONCLUSIVE_ACCEPTANCE`. Das cinco chamadas de criação do teste, três não entregaram arquivo. Uma omitiu `hipotese_ou_duvida` e outra declarou arquivos divergentes do diff. As duas últimas categorias produziram a mesma árvore `66d364799e247946c9aa50dc4f3fdbab21b4ccda`. A execução não chegou à implementação nem à publicação.

O teste recuperado do Git passou na base `bc31d6b`. Ele exige sete linhas já presentes no arquivo, inclusive nomes locais do OpenCode. O comando `git check-ignore -v --no-index` confirmou as regras para `dist/`, `node_modules/`, `.harness/` e `__pycache__/`. Os exemplos `temp.tmp` e `file.log` ficaram de fora. A tarefa não especifica essas duas extensões. Ainda falta confirmar quais artefatos temporários o projeto exige. O resultado manual não demonstra cobertura completa. Avaliar pela MEL-18 como verificar o comportamento já existente sem exigir uma falha artificial.

A instrução para ignorar configurações estáticas conflitou com o objetivo da T004. O conflito é confirmado, mas sua influência em cada resposta do modelo é uma hipótese. A [MEL-18](backlog-de-melhorias.md) corrige o prompt, permite omitir a dúvida em uma entrega de teste válida e verifica cada entrada em cópias separadas. O caso `present` da suíte `tests/test_declarative_acceptance.py` reproduziu o bloqueio antes da mudança e passou depois.

Em 13/12/2026, o cenário `snapshot` mostrou uma aprovação indevida durante o desenvolvimento. Uma comparação com a cópia integral do arquivo detectava todas as remoções. O controle positivo passou a exigir que o teste tolere uma linha em branco adicional. O teste de regressão do projeto usa `--verify-suite` porque `--verify` fornece um aceite explícito e dispensa a criação do teste. A execução real da T004 com a nova versão continua pendente.

Em 13/12/2026, a regressão `test_speckit_ignores_unbound_preflight_and_preserves_test_on_format_error` revelou que a tolerância ao campo ausente também se aplicava a testes rastreados. O EvoHarness agora consulta a árvore de origem e limita essa exceção a arquivos novos em `tests/`. O cenário `format` cobre a entrega nova e o teste anterior continua cobrindo o reparo de um teste existente.

### 13/12/2026 · Nova ocorrência na T004 com a versão `0.21.0`

**Estado** · Correção da CLI na versão `0.21.1`. Validação com o modelo local pendente. Na execução `67f3407edd4d43c4b3b2bda135ef3cc9`, o `qwen3.5-dev` concluiu o planejamento na terceira chamada. A criação do aceite terminou em quatro chamadas com `UNKNOWN_FAILURE`. O teste salvo na árvore `b1932753ad6a8721b607be50848a120048a5f51f` usa títulos `T004-01:` a `T004-04:`. O adaptador Node exige `T004:`. A descoberta falhou antes dos controles da MEL-18. Seguiram-se resposta sem JSON legível e divergência entre arquivos declarados e o Git. A mesma árvore se repetiu nas três últimas chamadas e a condição de parada por candidata repetida encerrou a etapa antes do limite de 15.

A execução manual do teste extraído do Git teve um sucesso e três falhas. Duas expressões com `$` sem modo multilinha procuram entradas apenas no fim do arquivo. A terceira falha exige `*.tsbuildinfo`, `.next/` e `coverage/`, sem referência explícita localizada em `specs/`. O teste usa `throw new Error` em vez de asserções nativas. A árvore principal ficou limpa em `bc31d6b`. A versão `0.21.1` aceita os sufixos numéricos e informa o caminho ou a asserção esperada. A decisão de repetição considera a falha e a árvore. Quando a declaração diverge do Git mas o teste está dentro do escopo, a próxima tentativa recebe os caminhos reais e o teste preservado. Os cenários numerados e a sequência de reparos falharam antes e passaram depois em `tests/test_acceptance_recovery.py`. O adaptador atualizado executou os quatro casos do arquivo original em cópia temporária e devolveu código 2 pelas exceções genéricas, impedindo uma falsa indicação de falha funcional.

### 13/12/2026 · Permissões recusadas na criação do teste da T004

**Estado** · Proteção mantida e orientação corrigida em `0.21.1`. O histórico local das sessões do OpenCode da mesma execução registrou oito recusas de edição do perfil `evo-qa`. Sete atingiram `.gitignore` e uma atingiu `tasks.md`. Três escritas do teste funcionaram. Também houve duas chamadas à ferramenta indisponível `run`. Isso consumiu chamadas de ferramentas sem produzir o reparo. O efeito de cada instrução sobre as decisões do modelo é desconhecido.

O prompt sugeria comandos PowerShell e pedia ao agente para executar novamente o teste, apesar da restrição do perfil. A CLI agora deixa a execução com o EvoHarness, resume recusas visíveis e reduz o contexto da tentativa seguinte. O caso `test_authoring_does_not_request_shell_or_product_edits` detectou a orientação conflitante antes da correção. Os testes de recuperação confirmaram o contador e o próximo pedido. [Guia de diagnóstico](fluxo-de-execucao.md#recusas-de-edição-no-agente-de-testes).

### 13/12/2026 · T004 aprovada com o modelo local

A execução `869ba1a110574a228052d3a4bc03295a` da versão `0.21.1` com `qwen3.5-dev` aprovou a T004. Foram duas chamadas de planejamento, duas de criação do aceite e uma de implementação. O histórico do OpenCode registrou zero recusas de permissão, ante oito na rodada anterior. Os cinco testes passaram e a regressão foi aprovada. O commit `d5fee33` incluiu `.gitignore`, `tests/T004.test.js` e `tasks.md`. A árvore ficou limpa.

O comando `git check-ignore` confirmou o efeito em arquivos de `dist/`, `node_modules/`, `*.tsbuildinfo` e `*.log`. Os testes gerados buscam texto e podem aceitar comentários. O agente usou títulos convencionais e alterou o produto. Esta rodada não exercitou títulos numerados nem a dispensa de implementação. A validação da qualidade das asserções permanece pendente.

### 13/12/2026 · T005 bloqueada na criação do aceite de HTML e CSS

Na execução `7d57910e1eb9412a8d3ed639ea981465` (0.21.1, qwen3.5-dev), o planejamento passou na terceira chamada. O histórico local do OpenCode confirma cinco recusas de edição fora de `tests/` na primeira tentativa de aceite (três em `public/index.html`, uma em `public/index.ts` e uma em `temp.txt`). Na segunda não houve recusa. O agente informou `informacao_insuficiente` por não identificar uma operação pública executável para testar HTML e CSS. O diário classificou ambas como `acceptance_not_delivered`, com a mesma árvore e saída 0. O controle de repetição encerrou a etapa antes do limite de 15. A implementação não começou. Estado pendente. Avaliar como preservar o diagnóstico do agente e reconhecer artefatos observáveis no aceite sem ampliar as permissões de QA.

### 14/12/2026 · Configuração dos perfis e validação da MEL-20

Durante a construção do assistente, uma regra de negação bloqueava inclusive a pasta autorizada do desenvolvedor. O teste de edição permitida detectou a falha. A regra foi ajustada e os testes de produto, testes protegidos e especificações passaram. A gravação do YAML também exigiu corrigir a apresentação do backup e a sintaxe do comando da CLI. Os testes de instalação, colisão e restauração passaram.

A primeira integração da telemetria usou o mesmo nome de uma variável local e interrompeu o agente simulado. O teste de execução por fase passou depois de distinguir a função de coleta. A tentativa de aplicar uma revisão vencida expôs uma importação local de JSON que impedia relatar o erro. A CLI passou a importar o módulo no escopo do arquivo e o teste do contrato confirmou a rejeição sem gravação.

O compilador do Desktop detectou o tipo incorreto da condição de uma pergunta simulada e uma chave adicional no componente de prévia. Após os ajustes, o build e os testes passaram. Estado corrigido. Consulte o [registro da validação](plano-de-validacao-modelos-locais.md#perfis-por-etapa-na-versão-0220).

Na revisão de 14/12/2026, o assistente ofereceu `keep` no Bomber sem destacar que só o perfil de testes estava selecionado. A confirmação preservou os dois comandos genéricos. Uma nova entrevista com `opencode` permitiu habilitar os três perfis. O diagnóstico lista regras, mas não identifica a causa de cada recusa da execução. Os testes de navegação verificam as perguntas e a tela inicial sem acionar o cancelamento na interface. A MEL-20 voltou ao estado parcial durante a revisão.

Em 14/12/2026, os testes de reprodução falharam pela ausência da contagem de perfis e do diagnóstico por caminho. A versão 0.22.1 passou a recomendar os papéis ausentes, diferenciar comandos herdados, listar pastas e registrar a regra local compatível com cada recusa identificável. Os testes de contagem e de sessão passaram. A leitura local dos eventos da T005 recuperou os cinco destinos recusados. O simulador de retentativa precisou declarar os dois arquivos do diff preservado. O teste confirmou que o agente de implementação retomou o trabalho sem chamar novamente o planejador ou o QA.

### 14/12/2026 · T007 dividida em duas unidades e bloqueada no reparo de C01

Na execução `c1b6261bf1eb4001b76822ff3a8e0b76` (0.22.1, qwen3.5-dev), o planejador entregou dois grupos na sétima tentativa. O teste do primeiro grupo falhou antes das asserções em `path.fileURLToPath`. Na tentativa 9 o agente declarou bloqueio com lista vazia, enquanto a árvore preservava o teste. O Evo registrou `agent_scope`. Nas tentativas 10 e 11 o OpenCode registrou respostas de alteração aplicada sem chamadas de ferramenta e o Git não registrou entrega. A repetição encerrou a rodada com `INCONCLUSIVE_ACCEPTANCE`. Não houve recusas de permissão, timeout ou implementação. O efeito dessa classificação na resposta posterior do modelo é incerto.

**Correção em 14/12/2026 na versão 0.22.2.** A condição de parada comparava o código de saída, a etapa, a mensagem e a árvore Git. Uma segunda falha idêntica podia desperdiçar o restante de `max_retries`. O EvoHarness agora registra a ocorrência e pede outra abordagem dentro do limite da etapa. Uma declaração de impedimento com lista vazia preserva o teste anterior quando o Git confirma que a chamada não editou nada. A entrega ainda precisa declarar o diff acumulado e passar pela validação.

Os três cenários de `test_repeated_acceptance_uses_configured_budget` falharam antes da correção. Depois, o agente simulado conseguiu entregar o teste na terceira tentativa após duas chamadas sem entrega, reparar o teste preservado após informar um impedimento e terminar com três erros registrados quando nenhuma tentativa entregou o teste. O cenário de falha funcional repetida usa as três tentativas configuradas. A reincidência de escritas fora da pasta de testes continua protegida. A T007 real ainda precisa de nova execução para avaliar o resultado do modelo.

## Contrato de módulo novo e validação do QA

Em 14/12/2026, no [experimento com o modelo local](plano-de-validacao-modelos-locais.md#experimento-de-contrato-compartilhado-em-14122026), o protótipo pediu dois formatos de planejamento no mesmo prompt. Nenhuma das três respostas satisfez o formato combinado. A influência das instruções concorrentes é hipótese. O plano atual também aceitou o título isolado como unidade na variante A.

Em D, após duas declarações de entrega sem mudança na árvore, o QA gravou um teste que importa o módulo ainda ausente. O erro de carga impediu verificar o comportamento e iniciar a implementação. Em F, com o módulo presente, três casos falharam por uso de uma asserção inexistente. O teste ainda exigia uma mensagem específica sem requisito correspondente. Em E, o comando de sintaxe passou apesar de uma exportação incompatível. O verificador independente flagrou o erro. Pendentes a validação do contrato para módulos novos e a recuperação dos erros do QA. Nenhuma dessas ocorrências autoriza aprovar um erro de importação como falha funcional.

Em 14/12/2026, durante a CT03, três testes adicionais da primeira versão do validador falharam. Uma paráfrase de efeito gerava contradição, a ausência de uma restrição da referência gerava apenas revisão e a análise parava em um efeito compatível antes de identificar um conflito explícito posterior. Esses diagnósticos poderiam direcionar o reparo à causa errada. Corrigido em `core/contracts.py` na versão 0.24.0. O validador distingue diferenças de texto, identifica a restrição ausente e continua procurando conflitos após uma dúvida. Os três casos passaram em `tests/test_contract_validation.py`. A recuperação da execução com o modelo permanece fora desta unidade.

## Diagnóstico dos controles da CT04

Em 14/12/2026, a primeira versão de `scripts/benchmark_contracts.py` rejeitou os controles negativos de T01 e T07. O Node.js 24.22.1 acrescentou `Missing expected exception` antes de `C02`. O leitor esperava o identificador imediatamente após o tipo da asserção. Um terceiro caso em Python mostrou falso sucesso quando uma asserção anterior aparecia no traceback de um erro de execução posterior. Os três casos falharam antes da correção.

Corrigido na versão 0.25.0. O executor reconhece a mensagem de exceção ausente no formato do Node e exige que a asserção seja o diagnóstico final no Python. Em `tests/test_benchmark_contracts.py`, os casos de T01 e T07 e o teste `test_prior_assertion_does_not_hide_final_execution_error` passaram após a mudança. A validação completa da unidade está no [plano de avaliação](avaliacao-de-contratos.md#resultado-ct04-01).

## Planner local e formato do contrato público

Em 14/12/2026, na CT05 com `qwen3.5-dev`, sete das dez tarefas esgotaram as três chamadas antes de chegar à revisão semântica inicial. A T01 devolveu `interface.access` como objeto e combinou `returns` com `effect`. A T02 inventou identificadores como `zero case`. A T03 enviou chaves de resultado não usadas com valor nulo. A T10 repetiu um campo extra `files`. A T04 declarou nova uma função já presente e a primeira resposta de T08 restringiu o domínio da chave sem exigência na tarefa. O validador de estrutura sozinho não identificou esses dois últimos problemas.

O pedido do experimento descreveu o conteúdo de `access` sem declarar o tipo texto. Quando um caso falhou, a mensagem do validador agrupou causas diferentes. A resposta com delimitadores Markdown recebeu um pedido genérico de JSON. A influência de cada fator permanece uma hipótese. O experimento não mediu o efeito de mudar o formato do pedido. A comparação e as decisões constam na [avaliação CT05](avaliacao-de-contratos.md#resultado-ct05-01). Pendente repetir a avaliação antes de entregar os contratos ao QA.

Em 14/12/2026, na [CT05-02](avaliacao-de-contratos.md#resultado-ct05-02), sete contratos chegaram à revisão e nenhum cumpriu todos os requisitos em três chamadas. T02 repetiu a proposta após orientação, T05 excedeu 150 segundos e T06, T07 e T08 encerraram com Markdown. T04 mudou o valor padrão, uma divergência de conteúdo que a simples leitura do JSON não resolveria. O impacto confirmado foi o consumo de 30 chamadas sem atingir a meta de 9/10. A hipótese de que repetir dados já disponíveis na origem prejudica o modelo continua pendente de avaliação. A versão `0.27.0` removeu a exigência de descrição em termos de código no validador experimental v2. A CT05 permanece aberta.

Em 14/12/2026, a [auditoria CT05-03](avaliacao-de-contratos.md#resultado-ct05-03) confirmou que o campo `files` da segunda resposta de T03 difere da entrada preservada. Confiar nessa cópia poderia substituir evidência original por conteúdo do agente. A auditoria rejeitou a divergência. Em T05 e T10, três respostas omitiram caminhos disponíveis na tarefa. Mesmo com a recuperação simulada de formato e metadados, só oito cenários teriam propostas revisáveis. A separação dos dados de origem permanece proposta para CT05-04. Não há evidência de alteração dos arquivos do projeto.

Em 14/12/2026, a [CT05-05](avaliacao-de-contratos.md#resultado-ct05-05) começou com conexão recusada em `127.0.0.1:11434`. Após iniciar o Ollama, dez tentativas preliminares registraram `Unsupported package for ollama/qwen3.5-dev` no OpenCode. Ao interromper o lote preliminar, a saída padrão de T04 fechou e o processo registrou `OSError: [Errno 22]` ao imprimir. O arquivo de resultado e a linha do histórico já estavam salvos. O lote preliminar foi separado da medição. Uma resposta chegou a ser produzida em T04 com a configuração inicial. Uma cópia com o pacote compatível explícito funcionou em toda a série seguinte. Contorno validado no laboratório. A causa da intermitência permanece em aberto.

Na mesma data, T03 manteve código de implementação no contrato, T04 manteve o padrão incorreto, T05 perdeu a garantia de preservar a entrada durante a revisão e T09 acrescentou comportamento fora do domínio. Esses quatro casos limitaram a aprovação a 6/10. O protocolo v3 preserva os critérios originais separadamente, o que permite detectar as divergências durante a revisão. A preservação de obrigações na resposta revista continua pendente.

### T007 no Bomber em 14/12/2026

No projeto de reinício, o diário `8128428911d04fd0a6d528b07b7e615b.json` registrou seis chamadas de planejamento, 19 de QA e um registro final sem agente. O resultado foi `BLOCKED / UNKNOWN_FAILURE`. O último registro identifica `diff_limit`. A função `_subdivide` encerra a fase `test_first` nesse caminho, embora o orçamento fosse de 150 tentativas. O Git confirmou 23 arquivos e 1.099 linhas adicionadas com `git diff --numstat --no-renames 0c74bb49521e6105ed4b2d55291d70e1183235aa cd17ffc13963387821363bfdd171576cbbcbb178`. O campo `diff` da tentativa 25 mostra apenas dois arquivos. A discrepância dificulta o diagnóstico. A execução não chegou ao desenvolvedor.

O diário contabilizou 54 negativas de permissão, incluindo edições de produto pelo QA. O teste importou um módulo da pasta de testes. O documento citado sem crases existe em `specs/001-blast-grid-chronos-escape/data-model.md`, mas não consta em `context_files`. O adaptador Spec Kit identifica referências entre crases e inclui automaticamente `spec.md` e `plan.md`. É hipótese que a falta desse contexto tenha contribuído para o desvio. As negativas não são a causa terminal registrada. Diagnóstico e recuperação pendentes conforme [CT05-06](avaliacao-de-contratos.md#resultado-ct05-06).

Em 14/12/2026, a [CT05-07](avaliacao-de-contratos.md#resultado-ct05-07) corrigiu a classificação genérica e a ausência dos totais do Git na versão `0.28.1`. O registro terminal antigo usava `diff_limit` e o classificador não reconhecia essa etapa. O novo teste reproduziu o diagnóstico antigo e passou nos três cenários após a mudança. A conferência com as árvores de T007 confirmou as contagens sem executar o agente. A resolução de referências e a recuperação do aceite ainda estão pendentes.

Em 14/12/2026, a [CT05-08](avaliacao-de-contratos.md#resultado-ct05-08) corrigiu a omissão de documentos citados sem crases. A leitura por lote e a leitura alternativa do Spec Kit não resolviam o nome relativo à pasta de tarefas. Além disso, o filtro por caminho completo podia excluir um documento citado pelo nome curto. A versão `0.29.0` separa referências documentais dos arquivos de produto e lê a cópia da etapa. As referências ambíguas, externas, ilegíveis ou ausentes ficam sinalizadas no pedido. A simulação de T007 confirmou o recebimento das duas seções pelo QA. Permanece pendente verificar se o modelo usa os trechos corretamente e se recupera de uma violação de escopo.

Em 14 e 15/12/2026, a [CT05-09](avaliacao-de-contratos.md#resultado-ct05-09) reproduziu três problemas da criação isolada do aceite. A etapa encerrava no primeiro excesso do diff e na segunda alteração dos mesmos arquivos de produto. Uma entrega com arquivo homônimo ao alvo em `tests/` podia ser preservada para revisão, com risco de exercitar a cópia. Antes da correção os três cenários falharam. Desde `0.30.0`, o EvoHarness restaura a árvore, registra a ocorrência e volta ao QA com o saldo existente. O teste simulado confirmou a passagem pelo produto real após duas rejeições. O limite de tentativas e as permissões foram mantidos. A comparação por nome ainda pode rejeitar uma amostra legítima ou deixar passar uma cópia renomeada. Falta medir o efeito no modelo local.

Em 15/12/2026, a [CT05-10](avaliacao-de-contratos.md#resultado-ct05-10) esgotou 150 tentativas de teste na T007. Em 12 tentativas apareceu `ERR_MODULE_NOT_FOUND`. O teste preservado em `tests/T007.test.js` importa `src/shared/tipos/grade.ts`, ainda ausente, e exige a interface `GridCell` como valor em tempo de execução. O QA não pode criar o módulo de produção. A execução terminou sem implementação ou publicação. O teste ficou na worktree isolada. A hipótese de que um aceite de tipos resolve esse impasse aguarda validação na CT05-11.

Em 15/12/2026, a [CT05-11-02](avaliacao-de-contratos.md#resultado-ct05-11-02) confirmou em projeto mínimo que a ausência do módulo solicitado e a de uma dependência alheia mantêm o agente na criação do teste. Também reproduziu o risco inverso. O adaptador aceita como falha funcional uma asserção que exige uma interface TypeScript como valor JavaScript. Isso pode induzir uma alteração indevida no produto. A simulação não demonstra que esse segundo caminho ocorreu na T007. Correção pendente.

Em 15/12/2026, a [CT05-11-03](avaliacao-de-contratos.md#resultado-ct05-11-03) passou a registrar a natureza e a disponibilidade sugeridas para os símbolos públicos no planejamento. Antes, o plano só representava a divisão dos trechos. Testes com agente simulado confirmaram o registro e a rejeição de classificações inválidas. A classificação das falhas do teste de aceite ainda está pendente. A T007 continua aberta.

Em 15/12/2026, a [CT05-11-04](avaliacao-de-contratos.md#resultado-ct05-11-04) separou o resultado do teste da decisão de cada tentativa. Antes, o diário não distinguia esses conceitos em um campo próprio. Na reprodução da T007, a ausência de um módulo ainda resulta em `INCONCLUSIVE`. O classificador exige evidência estruturada antes de atribuir essa falha ao contrato. Falta obter essa evidência nos adaptadores e avaliar a passagem à implementação.

Em 24/12/2026, a [CT05-11-05](avaliacao-de-contratos.md#resultado-ct05-11-05) confirmou que o verificador ainda não recebia as entregas do plano. O teste inicial falhou com `unexpected keyword argument 'deliveries'`. A versão `0.33.0` passou a distinguir um tipo ausente de uma dependência alheia nos diagnósticos cobertos. No primeiro ensaio isolado, o comando estava fora de `allowed_commands`. O bloqueio esperado cessou ao declarar o comando no teste. A T007 permanece aberta até validar a passagem de fase e repetir a execução no Bomber.

Em 24/12/2026, a [CT05-11-06](avaliacao-de-contratos.md#resultado-ct05-11-06) confirmou dois bloqueios. A descoberta ignorava `tests/acceptance/T01.ts` e o núcleo pedia reparo mesmo com `CONTRACT_MISSING`. Antes da mudança, três testes falharam. Na versão `0.34.0`, o teste isolado e a CLI demonstraram a passagem à implementação e o bloqueio de dependências alheias. Ao ampliar a cobertura, um teste de presença passou por engano a exigir `id` da interface vazia e recebeu `TS2339`. O teste voltou a verificar presença e o caso de estrutura ficou separado na CLI. A reprodução da T007 no Bomber continua pendente.

Em 24/12/2026, a consulta ao repositório `bomber-remake-reinicio` confirmou que o EvoHarness já havia marcado a T007 no commit `a6338fa`. A reprodução parcial em diretório temporário usou o compilador do Bomber e uma entrega de tipo fornecida ao núcleo. Sem `src/shared/tipos/grade.ts`, como em `a6338fa^`, a importação de `GridCell` gerou `TS2307` e `CONTRACT_MISSING`, com passagem à implementação. O teste de `GridCell['tipo']` passou com o arquivo de `a6338fa` e de `493d6a8`. A verificação não repetiu o planejamento nem os demais critérios da tarefa.

### Modelo remoto na execução local de 15/12/2026

Na execução isolada `63cc8e2db2b34c969470812fbacac2bc` do EvoHarness `0.30.0`, o projeto e a worktree indicavam `ollama/qwen3.5-dev`. O modelo estava instalado. As mensagens de resposta do OpenCode em `session_message` para `evo-planner` e `evo-qa` registraram `providerID=opencode` e `id=deepseek-v4.1-flash-free`. Os comandos não fixaram `--model`, os perfis não declararam modelo e a abertura da sessão enviou apenas o diretório. O motivo interno da escolha pelo OpenCode permanece indeterminado. Houve processamento externo e a rodada não serve para medir o Qwen local. Pendente testar a seleção explícita nas três fases e impedir chamadas a outro provedor quando o modelo solicitado não estiver disponível.

Na repetição de 15/12/2026, `7d0b2493591d496da3716c0608d1251c`, o OpenCode registrou `ollama/qwen3.5-dev` nas três sessões de planejamento e nas 150 de QA. Os comandos continuam sem `--model`. A escolha local foi confirmada nesta rodada. A fase de implementação e a garantia de uso exclusivo do provedor local seguem sem validação.

### Acoplamento na descoberta de aceites

Em 24/12/2026, na revisão após a CT05-11-06, a inspeção confirmou que `core/context.py` chama `node_reference_test` e `core/acceptance_investigation.py` usa `node_reference_locations`. O arquivo `adapters/task_acceptance.py` também concentra convenções de Python, Node.js e TypeScript. Hoje a preparação do contexto depende de funções específicas de Node.js. O risco de regressão ao acrescentar tecnologias é uma hipótese. A revisão não demonstrou falha funcional. Estado aberto, com sequência de validação proposta na [MEL-21](backlog-de-melhorias.md#mel-21).

Em 24/12/2026, a [MEL-21.1](cobertura-cli.md#mel-211) encontrou dois bloqueios de ambiente. O OpenCode retornou `ENOTFOUND waymodels.virtus.ufcg.edu.br` e a consulta DNS independente também falhou. As duas chamadas foram interrompidas após retentativas. A auditoria registrou `AGENT_FORMAT_ERROR` pela ausência de resposta válida. A causa da indisponibilidade do endereço permanece desconhecida. A execução alternativa usou um script local para aplicar a matriz escrita pelo Codex.

A primeira execução local passou em 11 casos e ignorou quatro porque a árvore Git não continha o compilador em `node_modules`. O aceite recusou a entrega parcial. A execução seguinte recebeu o caminho externo em `EVO_MEL21_TSC`, variável exclusiva do teste, e passou nos 15 casos. A instalação do projeto original também permitiu executar todos os casos sem a variável. O acesso ao provedor continua pendente.


Em 24/12/2026, durante a MEL-21.2, a comparação das configurações confirmou que a falha DNS da MEL-21.1 se restringe ao endereço consultado. O Bomber seleciona `polystrata/qwen3.6-35b-a3b-ud-q6_k_xl`. O servidor local respondeu em `127.0.0.1:8081`. A rodada usou `OPENCODE_CONFIG` somente no processo de validação, sem editar os arquivos de configuração dos projetos.

Na primeira cópia da MEL-21.2, a instrução adicional com checkbox sem identificador virou uma tarefa separada `T03`. A execução de referência usou apenas `T002`, com a descrição completa em uma linha. O OpenCode local identificou o perfil `evo-developer`, leu os testes e pesquisou arquivos. Após mais de sete minutos sem alterações, o Codex interrompeu as chamadas duplicadas. A auditoria registrou `AGENT_FORMAT_ERROR` porque não recebeu o resultado final. A interrupção impede concluir se o modelo terminaria a tarefa. Na segunda cópia, o EvoHarness aprovou a implementação de referência escrita pelo Codex e aplicada por um script local. Os dois resultados pertencem a rodadas distintas.
Na conferência da instalação em 24/12/2026, a primeira comparação omitiu o caminho do repositório e terminou com `IndexError`. Ao informar o caminho, a comparação fora do projeto confirmou os três módulos da versão `0.35.0`. Verificação concluída.

Em 24/12/2026, a revisão da [MEL-21](backlog-de-melhorias.md#mel-21) identificou também a consulta direta de `package.json` no loop, a leitura de falhas TAP pelo núcleo e a classificação de manifestos em `core/validation_defaults.py`. Essas dependências exigiam mudanças em pontos compartilhados para acrescentar convenções. A versão `0.36.0` transferiu essas decisões aos adaptadores. A [prova de extensão](cobertura-cli.md#mel-215) executou a CLI com um novo formato de teste sem alterar arquivos de produção após a criação do registro. Estado do acoplamento descrito nesta seção: corrigido. Os registros de ambiente das rodadas anteriores são independentes.

### T009 no Bomber em 24/12/2026

O EvoHarness `0.36.0` bloqueou a T009 em `planning` com `PLANNING_FORMAT`. O relatório `.harness/run_log.json` da rodada `20261224T095735543671Z-04537b17ec3949fa8b1d73a11c55fb0d` e o diário `.harness/state/5b776c83e0f4441cbb83a65c47236819.json` registram 150 chamadas ao `evo-planner` com o modelo `qwen3.6-35b-a3b-ud-q6_k_xl`. Todas terminaram com código zero. As tentativas ímpares rejeitaram `deliveries[0].kind` e as pares rejeitaram a estrutura do plano. O ciclo repetiu-se 75 vezes. As chamadas somaram 14.886,336 segundos. Nenhuma chegou à criação de testes ou à implementação. A árvore Git permaneceu igual à base e a tarefa continua pendente.

Os dois diagnósticos foram `deliveries[0]: kind must be type, value, both or unknown.` e `Return only shared and units, or atomic=true.`. O primeiro indica uma classificação de símbolo inválida. O segundo indica que o plano não correspondeu à estrutura aceita para uma tarefa indivisível ou para uma divisão em unidades. O código de saída zero confirma que o processo terminou sem sinalizar erro. A aprovação do plano depende de validação própria.

Na versão observada, o EvoHarness inclui no pedido de reparo a mensagem da rejeição anterior. Os registros confirmam a alternância dos diagnósticos, mas não preservam as respostas rejeitadas. Não sabemos qual valor o agente enviou em `kind`, quais campos retornou na tentativa seguinte ou se repetiu os mesmos planos. A hipótese de que uma correção tenha desfeito a outra exige nova evidência.

**Correção em 24/12/2026.** Na reprodução determinística com orçamento de 150 chamadas, a versão `0.36.0` consumiu o limite. A versão `0.37.0` bloqueou na sexta chamada ao confirmar a terceira repetição do par de planos. Se o conteúdo muda, a coincidência de mensagens não basta para interromper. A [MEL-22](backlog-de-melhorias.md#mel-22) também acrescentou evidência estrutural protegida e reparo com erros recentes. A execução original não permite afirmar que os conteúdos eram idênticos.

Durante a implementação, `test_multiline_plans_must_validate_the_outer_object` mostrou que a leitura por linha aceitava um objeto atômico aninhado como plano, ignorando o objeto externo inválido. O efeito inverso também era possível, com um item de entrega interpretado como plano inteiro. Três casos adicionais confirmaram a aceitação indevida de um objeto dentro de uma lista, de uma chave duplicada e de uma vírgula final. O leitor específico de planejamento passou a conferir a estrutura completa. Não há evidência para atribuir a T009 original a esse defeito.

Na revisão da telemetria, o diagnóstico apontava `units` quando `shared` era inválido e não distinguia `atomic` inválido. O agente também não recebia a posição de um símbolo presente em outro trecho único. Os casos de `tests/test_planning_recovery.py` falharam antes dos ajustes e passaram depois. O relatório de auditoria sugeria reparar testes mesmo quando só o plano havia falhado. O caso de `tests/test_auditor.py` reproduziu essa orientação e a correção foi conferida também em cópia do relatório original. Consulte a [comparação com o modelo local](plano-de-validacao-modelos-locais.md#mel-22-no-bomber).

**Estado da melhoria em 24/12/2026.** Implementada. Nos dois ensaios em cópia da base original, a primeira resposta vinculou o primeiro símbolo ao trecho 1, onde aparece o caminho do arquivo. Após o reparo, o agente indicou o trecho 2 e o plano passou em duas chamadas. O checkbox da T009 permanece pendente. O bloqueio por ciclo foi validado em simulação.
