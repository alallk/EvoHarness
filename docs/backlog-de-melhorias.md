# Backlog de melhorias do EvoHarness

Das **63 melhorias principais**, [50 estão implementadas](#implementadas), [11 estão parciais](#parciais), [1 é proposta](#propostas) e [1 aguarda avaliação](#a-avaliar). As melhorias com número decimal detalham a melhoria principal e ficam fora da contagem.

**[Eventos de execução e ordem de entrega](eventos-de-execucao.md)**. A [recuperação por evidência](recuperacao-por-evidencia.md) já conta com a simulação da MEL-47 no histórico do Bomber pela MEL-48.

**[MEL-46](#mel-46) · P0 entregue localmente.** O [compositor](compositor.md) e a sugestão justificada estão disponíveis no código. Consulte a [auditoria dos 38 requisitos](auditoria-desktop-web.md) e a matriz de validação.

Clique no identificador para consultar critérios, dependências e evidências. O [EvoHarness Web](../specs/004-evoharness-web/quickstart.md) está em testes locais. Consulte as [tarefas em ordem de entrega](../specs/004-evoharness-web/tasks.md).

## Implementadas

| Melhoria | Estado | Objetivo | O que já funciona | O que falta |
| --- | --- | --- | --- | --- |
| <a id="mel-05"></a>[`MEL-05`](detalhes-das-melhorias.md#mel-05) | **Implementada** | Configurar pausa entre tarefas em lote | Versão `1.65.0`. [Evidências](detalhes-das-melhorias.md#mel-05). | — |
| <a id="mel-12"></a>[`MEL-12`](detalhes-das-melhorias.md#mel-12) | **Implementada** | Exibir as alterações feitas na migração da configuração | Versão `1.64.0`. [Evidências](detalhes-das-melhorias.md#mel-12). | — |
| <a id="mel-042"></a>[`MEL-04.2`](detalhes-das-melhorias.md#mel-042) | **Implementada** | Explicar o bloqueio por limite de contexto | Versão `1.63.1`. [Evidências](detalhes-das-melhorias.md#mel-042). | — |
| <a id="mel-63"></a>[`MEL-63`](detalhes-das-melhorias.md#mel-63) | **Implementada** | P1 · Selecionar skills por etapa e controlar o consumo de contexto | Versão `1.62.0`. [Entrega e testes](detalhes-das-melhorias.md#mel-63). | — |
| <a id="mel-61"></a>[`MEL-61`](eventos-de-execucao.md#mel-61) | **Implementada** | P1 · Comparar execuções, modelos e configurações | Versão `1.61.0`. [Entrega e testes](eventos-de-execucao.md#mel-61). | — |
| <a id="mel-60"></a>[`MEL-60`](eventos-de-execucao.md#mel-60) | **Implementada** | P1 · Reproduzir visualmente uma execução histórica | Versão `1.60.0`. [Entrega e testes](eventos-de-execucao.md#mel-60). | — |
| <a id="mel-59"></a>[`MEL-59`](eventos-de-execucao.md#mel-59) | **Implementada** | P1 · Exibir consumo e desempenho por etapa | Versão `1.59.0`. [Entrega e testes](eventos-de-execucao.md#mel-59). | — |
| <a id="mel-57"></a>[`MEL-57`](eventos-de-execucao.md#mel-57) | **Implementada** | P1 · Agrupar operações repetidas na linha do tempo | Versão `1.58.0`. [Entrega e testes](eventos-de-execucao.md#mel-57). | — |
| <a id="mel-62"></a>[`MEL-62`](eventos-de-execucao.md#mel-62) | **Implementada** | P0 · Garantir paridade operacional entre CLI e Web | Versão `1.57.0`. [Entrega e testes](eventos-de-execucao.md#mel-62). | — |
| <a id="mel-58"></a>[`MEL-58`](eventos-de-execucao.md#mel-58) | **Implementada** | P0 · Validar recuperação e compatibilidade entre versões | Versão `1.56.0`. [Entrega e testes](eventos-de-execucao.md#mel-58). | — |
| <a id="mel-56"></a>[`MEL-56`](eventos-de-execucao.md#mel-56) | **Implementada** | P0 · Recuperar eventos após desconexão | Versão `1.55.0`. [Entrega e testes](eventos-de-execucao.md#mel-56). | — |
| <a id="mel-54"></a>[`MEL-54`](diario-de-comandos.md#mel-54) | **Implementada** | P0 · Acompanhar todos os comandos e suas saídas em uma linha do tempo na Web | Versão `1.54.0`. [Entrega e testes](diario-de-comandos.md#mel-54). | — |
| <a id="mel-55"></a>[`MEL-55`](eventos-de-execucao.md#mel-55) | **Implementada** | P0 · Unificar o contrato de eventos de execução | Versão `1.53.0`. [Entrega e testes](eventos-de-execucao.md#mel-55). | — |
| <a id="mel-53"></a>[`MEL-53`](recuperacao-por-evidencia.md#mel-53) | **Implementada** | P1 · Verificar o ambiente antes da execução | Versão `1.52.0`. [Evidências](recuperacao-por-evidencia.md#mel-53). | — |
| <a id="mel-51"></a>[`MEL-51`](recuperacao-por-evidencia.md#mel-51) | **Implementada** | P1 · Gerir hipóteses descartadas | Versão `1.50.0`. [Evidências](recuperacao-por-evidencia.md#mel-51). | — |
| <a id="mel-44"></a>[`MEL-44`](detalhes-das-melhorias.md#mel-44) | **Implementada** | P1 · Justificar cada recomendação de recuperação | Versão `1.49.0`. [Evidências](recuperacao-por-evidencia.md#mel-44). | — |
| <a id="mel-50"></a>[`MEL-50`](recuperacao-por-evidencia.md#mel-50) | **Implementada** | P0 · Explicar transições da execução | Versão `1.48.0`. [Evidências](recuperacao-por-evidencia.md#mel-50). | — |
| <a id="mel-49"></a>[`MEL-49`](recuperacao-por-evidencia.md#mel-49) | **Implementada** | P0 · Revisar falhas com contexto independente | Versão `1.45.0`. [Evidências](recuperacao-por-evidencia.md#mel-49). | — |
| <a id="mel-48"></a>[`MEL-48`](recuperacao-por-evidencia.md#mel-48) | **Implementada** | P0 · Simular decisões sobre diários históricos | Versão `1.44.0`. [Evidências](recuperacao-por-evidencia.md#mel-48). | — |
| <a id="mel-47"></a>[`MEL-47`](recuperacao-por-evidencia.md#mel-47) | **Implementada** | P0 · Detectar estagnação e sinais de contradição | Versão `1.52.2`. A MEL-47.3 detectou a recorrência inconclusiva após a tentativa 19 na [simulação da T017](recuperacao-por-evidencia.md#mel-47). | — |
| <a id="mel-043"></a>[`MEL-04.3`](detalhes-das-melhorias.md#mel-043) | **Implementada** | P1 · Memória estruturada entre tentativas da mesma etapa | O agente recebe um resumo das tentativas da etapa. | — |
| <a id="mel-11"></a><a id="mel-11--decompor-tarefas-e-avaliar-um-protocolo-compacto-para-modelos-pequenos"></a>[`MEL-11`](detalhes-das-melhorias.md#mel-11) | **Implementada** | Decompor tarefas e avaliar um protocolo compacto para modelos pequenos | Decomposição e comparação com Qwen validadas. Com ferramenta de edição, os dois formatos aprovaram 3/3 e o compacto usou 5,2% menos tokens. [Evidência](evidencias/mel-11-2026-12-31.json). | — |
| <a id="mel-19"></a>[`MEL-19`](detalhes-das-melhorias.md#mel-19) | **Implementada** | Avaliar recuperação progressiva de falhas repetidas | O Qwen recuperou 3/3 tarefas por modalidade em cada integração. A opção consumiu de 1,9% a 2,3% mais tokens. [Evidência](evidencias/mel-19-2026-12-31.json). | — |
| <a id="mel-45"></a>[`MEL-45`](detalhes-das-melhorias.md#mel-45) | **Implementada** | P0 · Comparar cada comando enviado pelo EvoHarness com o resultado | [Diário](diario-de-comandos.md) na CLI e na Web. Testes com Python e Node, comparação no celular, reconexão e revogação durante a leitura. | — |
| <a id="mel-42"></a>[`MEL-42`](detalhes-das-melhorias.md#mel-42) | **Implementada** | P1 · Distinguir mudança de asserção de repetição real | O teste com Node e Git passou na quinta tentativa. 24 cenários da matriz passaram. | — |
| <a id="mel-41"></a>[`MEL-41`](detalhes-das-melhorias.md#mel-41) | **Implementada** | P1 · Reavaliar a origem da falha após revisar o teste | Nova investigação, revisão limitada e revalidação sobre a candidata preservada. 201 testes selecionados da CLI passaram. | — |
| <a id="mel-40"></a>[`MEL-40`](detalhes-das-melhorias.md#mel-40) | **Implementada** | P1 · Explicar dúvidas e apoiar a decisão do usuário | Objetivo, critérios, hipótese anterior e rascunhos editáveis. 77 testes selecionados da CLI e 46 da Web passaram. | — |
| <a id="mel-38"></a>[`MEL-38`](detalhes-das-melhorias.md#mel-38) | **Implementada** | P0 · Recuperar testes de aceite insuficientes | Revisão limitada, diagnóstico parcial na Web e revalidação em cópia da T015 com agente determinístico. 41 testes da Web passaram. | — |
| <a id="mel-08"></a>[`MEL-08`](detalhes-das-melhorias.md#mel-08) | **Implementada** | Mostrar o plano de tarefas ao montar o comando de execução | Ordem, lote e motivos de plano vazio ou inválido verificados na API e no navegador. | — |
| <a id="mel-37"></a>[`MEL-37`](detalhes-das-melhorias.md#mel-37) | **Implementada** | P1 · Acompanhar a execução na Web | Resumo da atividade, diagnóstico e histórico anterior. 39 testes da Web e conferência de 28 tentativas do Bomber. | — |
| <a id="mel-36"></a>[`MEL-36`](detalhes-das-melhorias.md#mel-36) | **Implementada** | P1 · Evitar edições inúteis após aceite aprovado | Comparação com a base, preservação, revalidação automática e retomada sem agente. 162 testes direcionados passaram. | — |
| <a id="mel-34"></a>[`MEL-34`](detalhes-das-melhorias.md#mel-34) | **Implementada** | P1 · Entender comandos, logs e recuperação na Web | Prévia comparada ao processo, eventos filtráveis e diagnóstico por tentativa. Aceite em tela estreita com duas contas e reconexão. | — |
| <a id="mel-35"></a>[`MEL-35`](detalhes-das-melhorias.md#mel-35) | **Implementada** | P1 · Distribuir e iniciar a Web pela CLI | `evoharness serve` e `evoharness web` testados fora do repositório, com backup e recursos estáticos. | — |
| <a id="mel-09"></a>[`MEL-09`](detalhes-das-melhorias.md#mel-09) | **Implementada** | Guiar a implementação por critério no Spec Kit isolado | O agente trabalha por critério com testes de aceite independentes. | — |
| <a id="mel-13"></a><a id="mel-13--atingir-100-de-cobertura-de-código-e-dos-fluxos-da-cli-python"></a>[`MEL-13`](detalhes-das-melhorias.md#mel-13) | **Implementada** | Atingir 100% de cobertura de código e dos fluxos da CLI Python | 100% das linhas e decisões no escopo da CLI e fluxos verificados. | — |
| <a id="mel-16"></a>[`MEL-16`](detalhes-das-melhorias.md#mel-16) | **Implementada** | Revalidar candidatas entre execuções isoladas | O EvoHarness confere a candidata antes de reutilizá-la. | — |
| <a id="mel-20"></a>[`MEL-20`](detalhes-das-melhorias.md#mel-20) | **Implementada** | P1 · Configurar perfis por etapa com orientação na CLI | A CLI permite configurar agentes por etapa com `evoharness configure`. | — |
| <a id="mel-21"></a>[`MEL-21`](detalhes-das-melhorias.md#mel-21) | **Implementada** | P1 · Separar adaptadores de tecnologia do núcleo | Os adaptadores identificam os comandos nativos do projeto. | — |
| <a id="mel-22"></a>[`MEL-22`](detalhes-das-melhorias.md#mel-22) | **Implementada** | P1 · Recuperar planos inválidos e interromper ciclos sem progresso | O EvoHarness pede correções e detecta ciclos de planos inválidos. | — |
| <a id="mel-23"></a>[`MEL-23`](detalhes-das-melhorias.md#mel-23) | **Implementada** | P1 · Investigar falhas repetidas no teste de aceite | O EvoHarness investiga falhas recorrentes no teste de aceite. | — |
| <a id="mel-24"></a>[`MEL-24`](detalhes-das-melhorias.md#mel-24) | **Implementada** | P0 · Verificar a eficácia do aceite e barrar temporários | O EvoHarness verifica se o teste detecta a falha e barra arquivos temporários. | — |
| <a id="mel-25"></a>[`MEL-25`](detalhes-das-melhorias.md#mel-25) | **Implementada** | P0 · Preservar o progresso entre tentativas | O EvoHarness preserva o progresso da tarefa ao tentar novamente. | — |
| <a id="mel-26"></a>[`MEL-26`](detalhes-das-melhorias.md#mel-26) | **Implementada** | P0 · Validar o checkout e explicar o tempo do aceite | O EvoHarness verifica o checkout e detalha o tempo do teste de aceite. | — |
| <a id="mel-27"></a>[`MEL-27`](detalhes-das-melhorias.md#mel-27) | **Implementada** | P1 · Prevenir testes frágeis diante de finais de linha diferentes | A CLI orienta a escrita, compara LF e CRLF e pede revisão do teste elegível sem perder a implementação. | — |
| <a id="mel-28"></a>[`MEL-28`](detalhes-das-melhorias.md#mel-28) | **Implementada** | P1 · Recuperar erros repetidos na criação do teste | A CLI reconhece a repetição e muda a orientação do agente até obter uma falha funcional ou atingir o limite da etapa. | — |
| <a id="mel-07"></a>[`MEL-07`](detalhes-das-melhorias.md#mel-07) | **Implementada** | Encaminhar dúvidas bloqueantes por hook e responder na Web | A CLI `1.2.0` publica `question.pending` e a Web `0.2.0` recebe uma decisão por dúvida. Testes cobrem notificador, reinício, resposta única, parada e aceite independente. | — |
| <a id="mel-15"></a>[`MEL-15`](detalhes-das-melhorias.md#mel-15) | **Implementada** | Orientar a recuperação de execuções na Web sem LLM | `test_recovery.py` verificou interrupção, checklist, arquivos preservados e mudança de base. A CLI decide a retomada. A Web `0.1.4` distingue o bloqueio por alterações locais de falhas sem etapa registrada. Ver `test_dirty_checkout_blocks_start_before_spawn`. | — |
| <a id="mel-32"></a>[`MEL-32`](detalhes-das-melhorias.md#mel-32) | **Implementada** | P1 · Validar o contrato sem exigir nomes auxiliares | Testes comprovaram revisão de nome livre, reprovação por campo ausente, investigação com arquivo auxiliar, alternância de falhas e decisão humana após revisão. | — |
| <a id="mel-33"></a>[`MEL-33`](detalhes-das-melhorias.md#mel-33) | **Implementada** | P1 · Observar consultas durante a chamada | Agente simulado e sessões locais confirmaram a distinção entre repetição e consultas diferentes. O EvoHarness orienta a tentativa seguinte. | — |
| <a id="mel-31"></a>[`MEL-31`](detalhes-das-melhorias.md#mel-31) | **Implementada** | P0 · Recuperar omissões na declaração de arquivos | O Git confirma arquivos de produto permitidos ou preservados. A CLI registra a recuperação e executa os testes. | — |
| <a id="mel-30"></a>[`MEL-30`](detalhes-das-melhorias.md#mel-30) | **Implementada** | P1 · Limitar as ferramentas do OpenCode por perfil | O servidor privado filtra o catálogo dos perfis gerenciados compatíveis. | — |
| <a id="mel-29"></a>[`MEL-29`](detalhes-das-melhorias.md#mel-29) | **Implementada** | P1 · Separar idiomas de interação e trabalho | `configure --languages` separa comunicação, trabalho, documentação e novos identificadores. | — |

## Parciais

| Melhoria | Estado | Objetivo | O que já funciona | O que falta |
| --- | --- | --- | --- | --- |
| <a id="mel-02"></a>[`MEL-02`](detalhes-das-melhorias.md#mel-02) | **Parcial** | Transformar o histórico em sugestões verificáveis | Versão `1.67.0`. [Evidências](detalhes-das-melhorias.md#mel-02). | Medir ganhos reais, ampliar a comparação para tarefas semelhantes e consolidar estatísticas por tipo de comando. |
| <a id="mel-01"></a>[`MEL-01`](detalhes-das-melhorias.md#mel-01) | **Parcial** | Estruturar as métricas de execução | Versão `1.66.0`. [Evidências](detalhes-das-melhorias.md#mel-01). | Vincular comparações pareadas e consolidar início e fim por fase quando o diário estiver indisponível. |
| <a id="mel-43"></a>[`MEL-43`](detalhes-das-melhorias.md#mel-43) | **Parcial** | P0 · Controlar tempo ativo por tarefa | Versão `1.63.2`. [Evidências](detalhes-das-melhorias.md#mel-43). | Validar pausas durante a criação de testes e entre critérios. |
| <a id="mel-041"></a>[`MEL-04.1`](detalhes-das-melhorias.md#mel-041) | **Parcial** | Fatiar o contexto do agente de forma determinística | Versão `1.63.0`. [Evidências](detalhes-das-melhorias.md#mel-041). | Comparar rodadas equivalentes com o mesmo modelo e vincular as medições. |
| <a id="mel-52"></a>[`MEL-52`](recuperacao-por-evidencia.md#mel-52) | **Parcial** | P1 · Comparar candidatas | Versão `1.68.0`. [Prévia, confirmação e revalidação na CLI](recuperacao-por-evidencia.md#mel-52). | Selecionar outras árvores da mesma rodada além do checkpoint preservado. |
| <a id="mel-46"></a>[`MEL-46`](detalhes-das-melhorias.md#mel-46) | **Parcial** | P0 · Explicar e recomendar o comando e completar a migração funcional para a Web | [Compositor](compositor.md), recomendação, parada, reserva, perfis, diretórios, retenção e diagnóstico. Testes no Windows e Ubuntu via WSL. | Aceite remoto T017 e MEL-46.9 condicionada à MEL-02.1 e MEL-05. |
| <a id="mel-04"></a>[`MEL-04`](detalhes-das-melhorias.md#mel-04) | **Parcial** | Melhorar a memória e a seleção de contexto reutilizável por tarefa | `test_related_hints_only_from_matching_project_context` confirmou o descarte após mudança de arquivo ou comando. | Concluir a avaliação pareada da MEL-04.1. MEL-04.2 entregue. |
| <a id="mel-06"></a>[`MEL-06`](detalhes-das-melhorias.md#mel-06) | **Parcial** | Aceitar checklists auxiliares em arquivos de tarefas do Spec Kit | O leitor reconhece legendas como `[P]` e `[Story]`. | Ignorar checkboxes auxiliares sem ocultar erros nas tarefas. |
| <a id="mel-14"></a>[`MEL-14`](detalhes-das-melhorias.md#mel-14) | **Parcial** | Avaliar e adaptar mecanismos portáveis do ECC | O EvoHarness limita o escopo e protege testes de aceite por critério. | Validar o ciclo completo com Qwen local e avaliar os demais mecanismos. |
| <a id="mel-18"></a>[`MEL-18`](detalhes-das-melhorias.md#mel-18) | **Parcial** | Avaliar validação por tipo de tarefa | Controles para configuração e documentação em texto. | Cobrir integrações e formatos estruturados e medir decisões incorretas. |
| <a id="mel-03"></a>[`MEL-03`](detalhes-das-melhorias.md#mel-03) | **Parcial** | Operar o EvoHarness Web com acesso remoto autenticado | Backend único, painel, contas e execução local. 41 testes Web aprovados, incluindo Chrome e Brave. Login via Tailscale confirmado. | Concluir operações remotas do [aceite T017](../specs/004-evoharness-web/tasks.md). |
| <a id="mel-39"></a>[`MEL-39`](detalhes-das-melhorias.md#mel-39) | **Parcial** | P1 · Tornar a Web clara e fácil de usar no celular | Estado e próxima ação no topo, evento da tentativa e controles de toque em 320, 360 e 390 pixels. 45 testes da Web passaram. | Confirmar os fluxos em celular real, incluindo o teclado virtual. |

## Propostas

| Melhoria | Estado | Objetivo | O que já funciona | O que falta |
| --- | --- | --- | --- | --- |
| <a id="mel-10"></a>[`MEL-10`](detalhes-das-melhorias.md#mel-10) | **Proposta** | Verificar segurança durante implementação e aceite | — | Integrar verificações de segurança ao fluxo de aceite. |

## A avaliar

<a id="mel-17"></a>[`MEL-17`](detalhes-das-melhorias.md#mel-17) · **Avaliar decomposição semântica pelo agente**. Comparar com o fluxo atual.

## Escopo e atualização

Desde 27/12/2026, o [plano de estabilização da 1.0](estabilizacao-1.0.md) orienta a triagem. O escopo funcional fica congelado na versão `0.42.0`. Registrar uma ocorrência não cria automaticamente uma entrega. A [matriz da primeira rodada](matriz-estabilizacao.md) concentra a evidência de regressão, a MEL-13 e a análise de retomada da MEL-23.

Melhorias propostas para entender como as tarefas são executadas, usar essa evidência para melhorar as próximas rodadas e facilitar o desenvolvimento com a CLI. As propostas se aplicam a projetos de qualquer tecnologia e a qualquer fonte de tarefas.

A 1.0 é exclusiva da CLI, do núcleo e dos adaptadores. A entrega Web tem validação independente. Essa decisão vale também para a parte visual das melhorias que combinam CLI e Web. Os registros anteriores de protótipos e testes permanecem como histórico.

Ao criar ou alterar um MEL, revise também os itens relacionados. Atualize nos dois sentidos as dependências, os dados compartilhados e os critérios de conclusão que a mudança afetar. Identifique o que é pré-requisito e o que é integração posterior.

Quando todos os critérios de conclusão de uma melhoria forem atendidos e validados, mova a linha para [Implementadas](#implementadas) e atualize o estado para **Implementada** no mesmo conjunto de alterações. Registre a evidência de validação na descrição do item. Para entregas parciais, indique o que foi implementado e o que ainda falta.
