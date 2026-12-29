# Backlog de melhorias do EvoHarness

Das **26 melhorias principais**, **10 estão implementadas** e **16 ainda têm trabalho em aberto**. Dessas 16, cinco têm entrega parcial, oito são propostas, duas aguardam avaliação e uma ficou para uma entrega futura.

A tabela mostra primeiro o que falta. Clique no identificador para consultar critérios, dependências e evidências. As linhas com número decimal detalham a melhoria principal e ficam fora da contagem. A parte visual do Desktop está fora da versão 1.0.

| Melhoria | Estado | Objetivo | O que já funciona | O que falta |
| --- | --- | --- | --- | --- |
| <a id="mel-04"></a>[`MEL-04`](detalhes-das-melhorias.md#mel-04) | **Parcial** | Melhorar a memória e a seleção de contexto reutilizável por tarefa | Diagnóstico entre rodadas e memória entre tentativas. | Avaliar pistas entre tarefas semelhantes e concluir `MEL-04.1` e `MEL-04.2`. |
| <a id="mel-041"></a>[`MEL-04.1`](detalhes-das-melhorias.md#mel-041) | **Proposta** | Fatiar o contexto do agente de forma determinística | — | Dividir o contexto em trechos reproduzíveis. |
| <a id="mel-042"></a>[`MEL-04.2`](detalhes-das-melhorias.md#mel-042) | **Proposta** | Explicar o bloqueio por limite de contexto | — | Informar o limite e como reduzir o contexto. |
| <a id="mel-043"></a>[`MEL-04.3`](detalhes-das-melhorias.md#mel-043) | **Implementada** | P1 · Memória estruturada entre tentativas da mesma etapa | O agente recebe um resumo das tentativas da etapa. | — |
| <a id="mel-06"></a>[`MEL-06`](detalhes-das-melhorias.md#mel-06) | **Parcial** | Aceitar checklists auxiliares em arquivos de tarefas do Spec Kit | O leitor reconhece legendas como `[P]` e `[Story]`. | Ignorar checkboxes auxiliares sem ocultar erros nas tarefas. |
| <a id="mel-11"></a><a id="mel-11--decompor-tarefas-e-avaliar-um-protocolo-compacto-para-modelos-pequenos"></a>[`MEL-11`](detalhes-das-melhorias.md#mel-11) | **Parcial** | Decompor tarefas e avaliar um protocolo compacto para modelos pequenos | Planejamento e retomada no modo TDD isolado. | Comparar formatos, custo e resultados com modelos locais. |
| <a id="mel-14"></a>[`MEL-14`](detalhes-das-melhorias.md#mel-14) | **Parcial** | Avaliar e adaptar mecanismos portáveis do ECC | O EvoHarness limita o escopo e protege testes de aceite por critério. | Validar o ciclo completo com Qwen local e avaliar os demais mecanismos. |
| <a id="mel-18"></a>[`MEL-18`](detalhes-das-melhorias.md#mel-18) | **Parcial** | Avaliar validação por tipo de tarefa | Controles para configuração e documentação em texto. | Cobrir integrações e formatos estruturados e medir decisões incorretas. |
| <a id="mel-01"></a>[`MEL-01`](detalhes-das-melhorias.md#mel-01) | **Proposta** | Estruturar as métricas de execução | — | Padronizar os dados das execuções. |
| <a id="mel-02"></a>[`MEL-02`](detalhes-das-melhorias.md#mel-02) | **Proposta** | Transformar o histórico em sugestões verificáveis | — | Incluir a calibração automática da MEL-02.1. |
| <a id="mel-05"></a>[`MEL-05`](detalhes-das-melhorias.md#mel-05) | **Proposta** | Configurar pausa entre tarefas em lote | — | Permitir definir o intervalo entre tarefas. |
| <a id="mel-07"></a>[`MEL-07`](detalhes-das-melhorias.md#mel-07) | **Proposta** | Encaminhar dúvidas bloqueantes por hook e responder no Desktop | — | Enviar a dúvida e receber a resposta do usuário. |
| <a id="mel-08"></a>[`MEL-08`](detalhes-das-melhorias.md#mel-08) | **Proposta** | Mostrar o plano de tarefas ao montar o comando de execução | `run --speckit --plan-only` na CLI. | Exibir a prévia no Desktop. |
| <a id="mel-10"></a>[`MEL-10`](detalhes-das-melhorias.md#mel-10) | **Proposta** | Verificar segurança durante implementação e aceite | — | Integrar verificações de segurança ao fluxo de aceite. |
| <a id="mel-12"></a>[`MEL-12`](detalhes-das-melhorias.md#mel-12) | **Proposta** | Exibir as alterações feitas na migração da configuração | Migração do YAML. | Mostrar as diferenças. |
| <a id="mel-15"></a>[`MEL-15`](detalhes-das-melhorias.md#mel-15) | **Proposta** | Orientar a recuperação de execuções no Desktop sem LLM | — | Indicar como retomar a execução com base no estado local. |
| <a id="mel-17"></a>[`MEL-17`](detalhes-das-melhorias.md#mel-17) | **A avaliar** | Avaliar decomposição semântica pelo agente | — | Comparar com o fluxo atual. |
| <a id="mel-19"></a>[`MEL-19`](detalhes-das-melhorias.md#mel-19) | **A avaliar** | Avaliar recuperação progressiva de falhas repetidas | — | Comparar com o fluxo atual. |
| <a id="mel-03"></a>[`MEL-03`](detalhes-das-melhorias.md#mel-03) | **Entrega futura** | Criar o aplicativo de apoio do EvoHarness | `capabilities --json` na CLI e protótipos do Desktop. | Validar a integração em entrega futura. |
| <a id="mel-09"></a>[`MEL-09`](detalhes-das-melhorias.md#mel-09) | **Implementada** | Guiar a implementação por critério no Spec Kit isolado | O agente trabalha por critério com testes de aceite independentes. | — |
| <a id="mel-13"></a><a id="mel-13--atingir-100-de-cobertura-de-código-e-dos-fluxos-da-cli-python"></a>[`MEL-13`](detalhes-das-melhorias.md#mel-13) | **Implementada** | Atingir 100% de cobertura de código e dos fluxos da CLI Python | 100% das linhas e decisões no escopo da CLI e fluxos verificados. | — |
| <a id="mel-16"></a>[`MEL-16`](detalhes-das-melhorias.md#mel-16) | **Implementada** | Revalidar candidatas entre execuções isoladas | O EvoHarness confere a candidata antes de reutilizá-la. | — |
| <a id="mel-20"></a>[`MEL-20`](detalhes-das-melhorias.md#mel-20) | **Implementada** | P1 · Configurar perfis por etapa com orientação na CLI e no Desktop | A CLI permite configurar agentes por etapa com `evoharness configure`. | — |
| <a id="mel-21"></a>[`MEL-21`](detalhes-das-melhorias.md#mel-21) | **Implementada** | P1 · Separar adaptadores de tecnologia do núcleo | Os adaptadores identificam os comandos nativos do projeto. | — |
| <a id="mel-22"></a>[`MEL-22`](detalhes-das-melhorias.md#mel-22) | **Implementada** | P1 · Recuperar planos inválidos e interromper ciclos sem progresso | O EvoHarness pede correções e detecta ciclos de planos inválidos. | — |
| <a id="mel-23"></a>[`MEL-23`](detalhes-das-melhorias.md#mel-23) | **Implementada** | P1 · Investigar falhas repetidas no teste de aceite | O EvoHarness investiga falhas recorrentes no teste de aceite. | — |
| <a id="mel-24"></a>[`MEL-24`](detalhes-das-melhorias.md#mel-24) | **Implementada** | P0 · Verificar a eficácia do aceite e barrar temporários | O EvoHarness verifica se o teste detecta a falha e barra arquivos temporários. | — |
| <a id="mel-25"></a>[`MEL-25`](detalhes-das-melhorias.md#mel-25) | **Implementada** | P0 · Preservar o progresso entre tentativas | O EvoHarness preserva o progresso da tarefa ao tentar novamente. | — |
| <a id="mel-26"></a>[`MEL-26`](detalhes-das-melhorias.md#mel-26) | **Implementada** | P0 · Validar o checkout e explicar o tempo do aceite | O EvoHarness verifica o checkout e detalha o tempo do teste de aceite. | — |

## Escopo e atualização

Desde 27/12/2026, o [plano de estabilização da 1.0](estabilizacao-1.0.md) orienta a triagem. O escopo funcional fica congelado na versão `0.42.0`. Registrar uma ocorrência não cria automaticamente uma entrega. A [matriz da primeira rodada](matriz-estabilizacao.md) concentra a evidência de regressão, a MEL-13 e a análise de retomada da MEL-23.

Melhorias propostas para entender como as tarefas são executadas, usar essa evidência para melhorar as próximas rodadas e facilitar o desenvolvimento com a CLI. As propostas se aplicam a projetos de qualquer tecnologia e a qualquer fonte de tarefas.

A 1.0 é exclusiva da CLI, do núcleo e dos adaptadores. A interface gráfica (Desktop) fica para uma entrega futura. Essa decisão vale também para a parte visual das melhorias que combinam CLI e Desktop. Os registros anteriores de protótipos e testes permanecem como histórico.

Ao criar ou alterar um MEL, revise também os itens relacionados. Atualize nos dois sentidos as dependências, os dados compartilhados e os critérios de conclusão que a mudança afetar. Identifique o que é pré-requisito e o que é integração posterior.

Quando todos os critérios de conclusão de uma melhoria forem atendidos e validados, atualize seu estado na tabela para **Implementada** no mesmo conjunto de alterações. Registre a evidência de validação na descrição do item. Para entregas parciais, indique o que foi implementado e o que ainda falta.
