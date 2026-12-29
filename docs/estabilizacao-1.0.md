# Estabilização do EvoHarness 1.0

Em 27/12/2026, adotamos a versão `0.42.0`, commit `b5adffc`, como referência. Durante a estabilização, priorizamos a verificação dos contratos existentes. Novas funcionalidades ficam no backlog. A publicação depende de decisão explícita.

## Escopo da versão 1.0

A versão 1.0 abrange exclusivamente a interface de linha de comando (CLI), o núcleo Python e os adaptadores necessários ao uso pelo terminal. A implementação e a entrega da [interface web](../specs/004-evoharness-web/spec.md) ficam para uma etapa futura, sem versão ou data definida.

A decisão de liberar a 1.0 independe do build, dos testes, da cobertura e da validação por plataforma da interface visual. Os protótipos, requisitos e registros de testes da interface visual ficam preservados como referência. Os contratos expostos pela CLI continuam no escopo quando verificáveis pelo terminal.

## Candidata `1.0.0`

A candidata mantém o código da CLI validado em `0.42.4`. O pacote passa a declarar a versão `1.0.0` e a classificação estável para refletir a conclusão da `EST-04`. A revisão em `main` precede a criação da tag e a publicação. Consulte os resultados da candidata no PR de `development` para `main`.

## Avaliação da versão `0.42.4` em 28/12/2026

A [MEL-13](cobertura-cli.md#resultado-da-mel-13-em-28122026) atingiu 100% de linhas e decisões e passou nos 978 casos da CLI. Os nove cenários da matriz fixa passaram separadamente. **Recomendação da EST-04 em 28/12/2026.** Submeter a CLI à aprovação como candidata à versão 1.0. Na revisão da [matriz](matriz-estabilizacao.md) e das [ocorrências recentes](historico-de-problemas.md#recorrência-da-mel-23-na-t011-em-27122026), não identificamos bloqueio P0 ou P1 reproduzível em aberto no escopo avaliado. A instalação local corresponde aos 53 arquivos Python e ao exemplo de configuração. A aprovação e a publicação dependem de decisão explícita.

| Risco revisado | Evidência em `0.42.4` | Decisão |
| --- | --- | --- |
| P0 · Aprovação indevida na T011 | Na cópia de `ea46581`, o controle rejeitou a grafia divergente de `Creature.arquétipo`. Com a grafia corrigida no produto e no teste da cópia, o aceite detectou as 11 remoções. | Correção confirmada no EvoHarness. O Bomber original continua com a divergência. |
| P1 · Revisão recusada e reuso | Os casos de `tests/test_qa_resume.py` confirmaram a recuperação na base correta, o bloqueio da renomeação e a investigação na terceira ocorrência. | Corrigido. |
| P0 · Perda de trabalho, integração fora do escopo ou checkpoint incompatível | Os testes de publicação, restauração e retomada do [inventário](cobertura-cli.md#inventário-de-fluxos-da-versão-0424) passaram. | Sem violação observada na matriz. |
| T012 · Aceite fraco com dois arquivos | `test_weak_acceptance_with_multiple_files_keeps_candidate_for_manual_review` confirmou o bloqueio e a preservação da candidata. | A revisão automática de vários arquivos permanece fora da 1.0. |

## Avaliação da versão `0.42.3` em 28/12/2026

A [MEL-24.4](backlog-de-melhorias.md#mel-24) corrigiu a aprovação indevida da T011 em interfaces TypeScript reconhecidas. A instalação local bloqueou a grafia divergente do commit `ea46581` em cópia temporária. Com a correção da grafia no produto e no teste da cópia, o aceite detectou 11 de 11 remoções. A tarefa integrada no Bomber permanece inalterada.

A regressão aprovou os 726 casos coletados no início da rodada. A validação focada aprovou 47 casos, incluindo um novo caso de nome de arquivo. Os relatórios somam 727 testes distintos da CLI. Os nove casos da matriz fixa passaram separadamente. A MEL-13 permanece aberta, sem nova medição de cobertura.

## Avaliação da versão `0.42.2` em 27/12/2026

A [correção da MEL-23](historico-de-problemas.md#recorrência-da-mel-23-na-t011-em-27122026) recupera a investigação de falhas repetidas em testes reutilizados. A regressão aprovou 721 testes da CLI e os nove casos da matriz fixa passaram separadamente. Após o ajuste do diagnóstico, repetimos 36 testes focados e confirmamos `PASSED` com `RECOVERED_AFTER_RETRY` na simulação da T011 com a instalação local. A medição de cobertura continua sendo a de `0.42.1`. A MEL-13 permanece aberta.

## Avaliação da versão `0.42.1` em 27/12/2026

**Manter a CLI em estabilização.** O bloqueio P1 da retomada foi corrigido. A CLI recupera a base correta após a rejeição da revisão e continua recusando a perda de cenários. Os 719 testes da CLI e os nove casos da matriz fixa passaram no Windows.

A [MEL-13](cobertura-cli.md#medição-da-versão-0421) ainda bloqueia a candidatura. A regressão cobriu 92,35% das linhas e 86,33% das decisões. A próxima rodada deve ampliar a evidência de aceite por tentativa, mantendo o escopo congelado.

## Decisão da primeira rodada

**Manter a referência em estabilização.** A versão `0.42.0` ainda não reúne as condições da 1.0. Os 630 testes da CLI e os nove casos da [matriz fixa](matriz-estabilizacao.md) passaram no Windows. A [medição global](evidencias/estabilizacao-b5adffc.json) não atingiu a meta de cobertura. Uma reprodução independente confirmou um bloqueio de retomada. Não há indicação para criar uma funcionalidade de interpretação de nomes de testes nem para aumentar o timeout do modelo.

| Pendência | Como encerrar | Evidência atual |
| --- | --- | --- |
| P1 · Retomada após rejeição da revisão | O teste com título preservado deve falhar na base, passar na candidata e permitir integração após os controles. Manter bloqueio para revisão que retira ou renomeia cenário. | `python -m pytest -q tests/test_qa_resume.py` falhou com a configuração atual. O diário registra quatro tentativas de demonstrar a falha inicial sobre o produto já corrigido. |
| MEL-13 · Cobertura | Comprovar os fluxos inventariados e alcançar 100% de linhas e decisões no escopo de produção. | 90,47% das linhas e 82,75% das decisões. Faltam 624 linhas e 490 decisões. |

A ordem de trabalho começa pela retomada. O caso de reprodução precisa passar para a suíte de regressão em `tests/` junto com a correção. Depois, medir os caminhos de publicação e retomada ainda descobertos antes de passar às outras áreas da MEL-13. Não tratar as 1.114 lacunas de cobertura como 1.114 defeitos. Uma única jornada pode percorrer várias delas.

## Como decidir se uma ocorrência bloqueia a versão

Registre a ocorrência no [histórico](historico-de-problemas.md). Identifique a garantia afetada, o resultado esperado e o observado. Reproduza a decisão do EvoHarness com um agente simulado e uma tarefa mínima antes de propor mudança no núcleo.

| Evidência | Decisão |
| --- | --- |
| Aprovação indevida, perda de trabalho válido, integração fora do escopo ou retomada de estado incompatível | P0. Bloquear a candidatura e exigir regressão que falhe antes e passe depois. |
| Fluxo suportado sem saída segura, limite desrespeitado ou diagnóstico que impede a recuperação | P1. Bloquear se reproduzível no contrato da versão. |
| Agente errou, mas o EvoHarness conteve a falha, preservou o trabalho e indicou uma saída segura | Registrar no benchmark. Avaliar melhorias depois da 1.0. |
| Causa desconhecida | Reproduzir e classificar. Não atribuir ao modelo ou ao núcleo sem evidência. |

## Revisão inicial

| Área | Decisão e evidência disponível |
| --- | --- |
| Escopo, validação e publicação | Manter. A T010 mostrou que a árvore Git não garante os mesmos bytes. Conferir `tests/test_checkout_validation.py` e `tests/test_isolated.py`. |
| Recuperação e memória | Manter separadas a restauração na mesma etapa, a memória do prompt e a revalidação entre execuções. Conferir `test_progress_recovery.py`, `test_retry_memory.py` e `test_candidate_reuse.py` em `tests/`. |
| Investigação e revisão do aceite | Manter a proteção de cenários. Na T011, a revisão renomeou dois testes. O diagnóstico não mostra quais nomes mudaram. A retomada simples reproduziu a falha descrita acima. A recusa da renomeação está de acordo com a regra atual. |
| Modelo e infraestrutura | As três chamadas de implementação da T011 atingiram o limite de 1.260 s. Medir custo e tempo separadamente. Não aumentar o limite por padrão. |
| Cobertura da CLI | A medição incluiu 53 arquivos de produção. Separar o desempenho de modelos reais das garantias de orquestração. |

## Ordem de trabalho e critérios de saída

| ID | Prioridade e dependência | Evidência exigida para encerrar | Estado |
| --- | --- | --- | --- |
| EST-01 | P0 · nenhuma | Mapear os fluxos do [inventário da CLI](cobertura-cli.md) para testes observáveis. Classificar lacunas, duplicações e responsabilidades de núcleo e adaptadores. | Concluído para os nove fluxos inventariados da CLI. Ver EST-01 na matriz. |
| EST-02 | P0 · EST-01 | Fixar a matriz abaixo, os comandos, as versões e os resultados esperados antes de comparar candidatas. | Matriz revisada fixada e executada. |
| EST-03 | P0 · EST-02 | Executar a regressão da CLI e medir a MEL-13. Guardar resultados e falhas por revisão. | Concluída em `0.42.4`. A MEL-13 atingiu a meta. |
| EST-04 | P0 · EST-03 | Aplicar os critérios de saída à mesma revisão e listar bloqueios com evidência. Repetir após correções. | Concluída em `0.42.4`. Candidata recomendada para aprovação. |

### Matriz de referência

Use projetos pequenos em Python e TypeScript para criação, correção e refatoração. Inclua uma tarefa com vários critérios e uma com revisão humana. Cubra as fontes `--task`, `--tasks-file` e `--speckit` em conjunto. Simule resposta inválida, violação de escopo, falha ambiental, timeout, regressão entre tentativas, troca de nomes no aceite, interrupção e retomada com árvore válida e divergente. Para cada caso, fixe o estado final, os arquivos permitidos, a evidência do runner e a ação de recuperação.

Em paralelo, use o [plano de modelos locais](plano-de-validacao-modelos-locais.md) para comparar agentes sob a mesma base e orçamento. Registre tempo, chamadas, aprovação e custo quando disponível. O Bomber é um caso real complementar. A conclusão de todas as suas tarefas não é pré-requisito da versão.

### Decisão sobre a candidata

Exigir zero aprovações indevidas, perdas de trabalho válido e violações de escopo integradas na matriz. Todos os checkpoints válidos devem retomar e os incompatíveis devem ser recusados. Cada falha prevista deve informar etapa, evidência e ação possível. Exigir todos os testes aplicáveis à CLI aprovados, sem omissões inexplicadas, e evidência de todos os fluxos críticos. A [MEL-13](cobertura-cli.md) mantém a meta de 100% de linhas e decisões da CLI. Não declarar a meta atingida com base na contagem de testes.

Com os critérios atendidos e sem P0 ou P1 bloqueante aberto, recomendar a candidata à aprovação. Uma nova sugestão de funcionalidade não reabre a matriz congelada.
