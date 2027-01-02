# Recuperação por evidência

A ocorrência de [146 falhas do mesmo aceite](historico-de-problemas.md) no Bomber motivou esta sequência em 01/01/2027. Priorizar decisões do núcleo independentes de tecnologia, modelo e fonte. O agente pode propor uma correção, mas a prova continua com o runner e o EvoHarness.

A ordem de entrega é MEL-47, MEL-48, MEL-49, CT01, [MEL-43](detalhes-das-melhorias.md#mel-43), MEL-50, [MEL-44](detalhes-das-melhorias.md#mel-44), MEL-51, MEL-52 e MEL-53. As tarefas abaixo são propostas até receberem evidência explícita.

## CT01 · P0 · Contrato público mínimo

Depois da MEL-49, comparar o [protocolo experimental](contrato-publico-minimo.md) à produção. CT01.1 preserva a origem, as restrições e cada obrigação separadas da proposta do agente. CT01.2 exige que representações equivalentes passem e que omissões e contradições não sejam aprovadas. Uma dúvida exige revisão independente. Não ativar o protocolo experimental por padrão sem evidência.

**CT01.1 · Implementada. CT01.2 · Avaliação parcial.** Passaram 68 verificações de contexto, validação de contrato e casos Python e Node. A instrução de equivalência e a preservação do trecho de origem foram verificadas no prompt. Na versão `1.52.3`, a [verificação de comportamento](contrato-publico-minimo.md#ct01-comportamento) passou a rejeitar padrões de inspeção textual em testes de operações executáveis. Ainda falta medir o efeito sobre a qualidade do teste escrito por modelos reais.

<a id="mel-47"></a>

## MEL-47 · Detectar estagnação e sinais de contradição

| Etapa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-47.1 | MEL-42 | Comparar tarefa, etapa, árvore, critério e asserção. Na terceira repetição idêntica, mudar de etapa. |
| MEL-47.2 | MEL-47.1 | Conservar a candidata e impedir a quarta edição cega. Uma nova asserção deve permitir prosseguir. |
| MEL-47.3 | MEL-47.2 e MEL-49 | P0 · Investigar o mesmo erro inconclusivo em três árvores diferentes. Revalidar uma revisão comprovada, orientar a correção do produto ou preservar a candidata sem aprovação. |

**MEL-47.3 · Implementada em 1.52.2**. A [ocorrência da T017](historico-de-problemas.md) revelou que alterações de arquivos ocultavam a recorrência. A simulação de `bd1916822b634d06a45774be80268d8b` passou de nenhuma ação para `inconclusive_repeated` após a tentativa 19. O teste independente `test_inconclusive_across_distinct_trees` passou de seis edições sem diagnóstico para três antes de investigar. Verifica revisão e revalidação, diagnóstico de produto, origem desconhecida e revisão rejeitada.

**MEL-47 · Implementada em 1.43.0**. A regressão com Git passou de dez chamadas a quatro e preservou a candidata. 102 testes de decisões, diário e referências passaram, além da verificação de mudança de árvore, etapa, tarefa e asserção. A repetição é um sinal para diagnóstico, não uma conclusão sobre a causa.

<a id="mel-48"></a>

## MEL-48 · Simular decisões sobre diários históricos

| Etapa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-48.1 | MEL-47 | Ler o histórico sem agente e indicar onde a política interviria. |
| MEL-48.2 | MEL-48.1 | Conferir a T017 e um controle aprovado. Separar custo observado de projeção. |

**MEL-48 · Implementada em 1.44.0**. Doze testes passaram. No arquivo de 01/01/2027 com final 5b4bb7a0353749f59c0cc5e76bd58c97, a T016 aprovada não gerou intervenção. Na T017 a regra indicou diagnóstico após a tentativa 15. As 142 tentativas posteriores registraram 36.460,627 segundos de agente e validação. Isso não mede economia garantida.

<a id="mel-49"></a>

## MEL-49 · Revisar falhas com contexto independente

| Etapa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-49.1 | MEL-47 e MEL-48 | Separar evidência do teste, produto, ambiente, contrato e dúvida. Usar somente perfil autorizado. |
| MEL-49.2 | MEL-49.1 | Revalidar correções com todos os critérios ou encaminhar dúvida. Rejeitar edição durante diagnóstico. |

**MEL-49 · Implementada em 1.45.0**. 112 testes de recuperação e decisões passaram. O cenário com Git e investigador controlado revalidou a revisão de teste, rejeitou escrita durante diagnóstico e preservou a candidata nas respostas de contrato, ambiente e origem desconhecida. Não houve nova execução do Bomber.

<a id="mel-50"></a>

## MEL-50 · Explicar transições da execução

| Etapa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-50.1 | MEL-49 e MEL-43 | Registrar regra, etapa, decisão e evidência sanitizada. |
| MEL-50.2 | MEL-50.1 | Vincular a decisão ao diário e à Web, incluindo reconexão e ausência de prova. |

**MEL-50 · Implementada em 1.48.0**. O diário registra regra, critérios e casos com próxima etapa observada ou indisponível. Trinta verificações da CLI e referências e dois testes Web de acesso, reconexão e tela móvel passaram.

<a id="mel-51"></a>

## MEL-51 · Gerir hipóteses descartadas

| Etapa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-51.1 | MEL-50 | Identificar estratégias descartadas no contexto da tarefa. |
| MEL-51.2 | MEL-51.1 | Reutilizar somente evidência relevante. Reabrir hipótese após mudança material. |

**MEL-51 · Implementada em 1.50.0**. A memória da etapa sinaliza a abordagem repetida apenas com escopo e evidência iguais. Mudança de asserção remove o sinal. Dezesseis testes de memória e recorrência passaram.

<a id="mel-52"></a>

## MEL-52 · Comparar candidatas

| Etapa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-52.1 | MEL-50 e MEL-45 | Identificar a melhor e a última árvore por critérios e suíte. |
| MEL-52.2 | MEL-52.1 | Exibir diferenças autorizadas e exigir confirmação para restaurar. Revalidar antes de aprovar. |

**MEL-52.2 · Implementada em `1.71.0`.** No projeto, use `--restore-candidate ID:N` para escolher uma árvore anterior. Conte os registros de `attempts` no diário da execução a partir de 1, inclusive planejamento e testes. Somente registros elegíveis de implementação ou revalidação permitem restaurar por posição. O EvoHarness verifica a área antiga contra o último checkpoint e usa apenas as evidências até a posição escolhida. A confirmação mostra a árvore e os arquivos. O novo diário guarda `selected_candidate`. Passaram 32 testes, incluindo seleção anterior, rejeição por escopo e publicação em repositório temporário.

**MEL-52.2 · Parcial em `1.68.0`.** Nove testes de restauração passaram, incluindo um projeto Git temporário. A regressão selecionada passou em 137 casos após a correção de compatibilidade da MEL-43. A seleção manual alcança o checkpoint preservado de cada execução.

No projeto, repita o comando original de uma tarefa isolada com `--restore-candidate ID`. Retire `--non-interactive`. Use o nome do arquivo em `.harness/state/` sem `.json`. O ID identifica uma execução, não uma revisão Git arbitrária. A prévia mostra a tarefa, a árvore e o resumo por arquivo. Responda `s` para autorizar o uso do checkpoint preservado. Qualquer outra resposta cancela a restauração. A área antiga é preservada. Após confirmar, o EvoHarness verifica a cópia, os testes recuperados e o aceite atual. A rodada pode chamar o agente e publicar após aprovação. A Web mantém a comparação sem restaurar.

**MEL-52 · Parcial em 1.51.0**. Doze verificações de comparação e diário e dois testes Web passaram. A comparação usa identificadores de árvore da mesma tarefa e diferenças de critérios. Uma ausência de evidência não seleciona a candidata por duração ou ordem.

<a id="mel-53"></a>

## MEL-53 · Verificar o ambiente antes da execução

| Etapa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-53.1 | MEL-49 | Identificar dependências locais verificáveis pelo adaptador antes de chamar o agente. |
| MEL-53.2 | MEL-53.1 | Simular runner ausente, recusa e recuperação. Não instalar dependências automaticamente. |

**MEL-53 · Implementada em 1.52.0**. Passaram 164 testes selecionados da CLI, incluindo bloqueio sem chamada, recuperação após corrigir o programa e preservação da evidência inicial.

<a id="mel-43"></a>

## MEL-43 · Orçamento por tarefa

**MEL-43 · Parcial em 1.47.0**. Passaram 172 verificações selecionadas e dois testes Web de saldo e prévia. O limite é opcional. A pausa não cancela uma chamada em andamento.

**MEL-43 · Parcial em 1.52.1**. Passaram 25 verificações selecionadas da CLI e os 63 testes Web. Na implementação guiada com falha de aceite, retomar preservou o teste, renovou o saldo e repetir a retomada manteve o mesmo commit.

<a id="mel-44"></a>

## MEL-44 · Explicar alternativas

**MEL-44 · Implementada em 1.49.0**. 19 testes de dúvidas na CLI e três na Web passaram. O evento inclui tentativa, critério afetado, mudança de estado e consequências das alternativas. O usuário pode editar ou ignorar o rascunho. O envio é explícito e único.
