# Detalhes das melhorias do EvoHarness

Consulte a [tabela do backlog](backlog-de-melhorias.md) para comparar estados e pendências.

<a id="mel-21"></a>

## MEL-21 · Separar adaptadores de tecnologia do núcleo

**Dependências e referências.** Sem pré-requisito externo. Integração posterior com MEL-18.

Desde a versão `0.36.0`, uma integração Python pode [registrar um adaptador de aceite](fluxo-de-execucao.md#registro-de-um-adaptador-de-aceite) sem alterar o núcleo nem os adaptadores instalados. A prioridade foi alta porque a preparação do contexto dependia de convenções de Node.js. Consulte o [diagnóstico](historico-de-problemas.md#acoplamento-na-descoberta-de-aceites).

Cada adaptador declara as capacidades disponíveis para descobrir o comando nativo, orientar o agente e traduzir diagnósticos. Leitores de relatório como TAP permanecem reutilizáveis entre tecnologias. O EvoHarness mantém a autorização e a execução dos comandos, as decisões por critério, as retentativas, o Git e a telemetria. A MEL-18 poderá usar as capacidades para escolher evidências por tipo de tarefa. Em 24/12/2026, passaram os 552 casos da CLI. A [prova de extensão](cobertura-cli.md#mel-215) acrescentou somente dois arquivos de teste à versão com o registro disponível.

| Ordem | Depende de | Resultado e critério de aceite | Decisão e evidência |
| --- | --- | --- | --- |
| MEL-21.1 | Nenhuma | Caracterizar Python, Node.js e TypeScript em testes da CLI. Registrar comandos, fases e resultados para sucesso, falha e ausência de runner. | Concluída em 24/12/2026. [15 casos e decisões](cobertura-cli.md#mel-211). |
| MEL-21.2 | MEL-21.1 | Definir o contrato e a seleção de adaptadores. Testar projeto misto, comando explícito e ausência de suporte sem substituir o aceite obrigatório. | Concluída em 24/12/2026. [Seleção e regressão](cobertura-cli.md#mel-212). |
| MEL-21.3 | MEL-21.2 | Extrair referências e instruções de Node.js do núcleo. Confirmar que os mesmos testes de referência entram no contexto. | Concluída em 24/12/2026. [Referências e escopo](cobertura-cli.md#mel-213). |
| MEL-21.4 | MEL-21.3 | Separar a descoberta por tecnologia e reutilizar os leitores por formato. Repetir MEL-21.1 sem alterar decisões nem permissões. | Concluída em 24/12/2026. [Matriz e TAP](cobertura-cli.md#mel-214). |
| MEL-21.5 | MEL-21.4 | Registrar um adaptador de teste independente e executar a CLI com ele. Verificar pelo diff que a extensão dispensa mudanças no núcleo e nos demais adaptadores. | Concluída em 24/12/2026. [Execução pela CLI e comparação Git](cobertura-cli.md#mel-215). |


<a id="mel-20"></a>

## MEL-20 · Configuração guiada de perfis por etapa

A [MEL-30](#mel-30) limita ferramentas dos perfis gerenciados. A [MEL-63](#mel-63) propõe selecionar skills nesses perfis. A [MEL-29](#mel-29) usa o mesmo contrato de configuração para idiomas.

**Dependências e referências.** CLI 0.22.1 e assistente do Desktop. [Guia](fluxo-de-execucao.md#perfis-por-etapa).

**Prioridade P1, alta.** Execute `evoharness configure` ou abra um projeto em modo CLI no Desktop e escolha **Configurar agentes por etapa**.

Na [ocorrência da T004](historico-de-problemas.md#13122026--permissões-recusadas-na-criação-do-teste-da-t004), o agente tentou escrever fora de `tests/` oito vezes. A configuração manual dificultava localizar e revisar o perfil. O assistente mostra as restrições antes da aplicação.

### Responsabilidades dos perfis

O perfil define a função, as instruções e as ferramentas disponíveis. O modelo pode ser o mesmo nas três fases. O núcleo escolhe o papel e o adaptador configura a sessão no provedor. Os nomes abaixo são exemplos para OpenCode.

| Papel | Entrega e contexto necessário | Limites |
| --- | --- | --- |
| Planejamento, `evo-planner` | Lê objetivo, critérios, restrições e referências pertinentes. Devolve uma tarefa indivisível ou um plano verificável. | Somente leitura. O EvoHarness valida a cobertura dos critérios antes de avançar. |
| Testes, `evo-qa` | Recebe o critério atual, o destino do teste, a interface pública e a falha relevante. Cria ou corrige o teste de aceite e os dados de teste autorizados. | Escreve apenas nos caminhos de teste autorizados. O EvoHarness executa os testes. |
| Implementação, `evo-developer` | Recebe o critério, o teste preservado, a saída da validação e as mudanças parciais pertinentes. Implementa ou corrige o comportamento. | Escreve apenas no produto dentro do escopo permitido. Preserva os testes e os documentos protegidos. |

Cada chamada, inclusive uma retentativa, começa em sessão nova quando o adaptador oferece essa garantia. O EvoHarness transmite a evidência necessária e conserva o trabalho válido na worktree. Não reenvia toda a conversa. Ele controla os limites, executa a validação e a regressão, decide a próxima fase e publica o commit com o checklist aprovado. O adaptador informa quando uma restrição depende apenas de orientação no prompt. O usuário pode manter a configuração existente ou cancelar se faltar uma capacidade.

### Perguntas do assistente

Na inicialização ou reconfiguração, identificar a configuração atual e apresentar uma pergunta por vez no idioma escolhido. Mostrar a origem do valor, o padrão recomendado e o motivo. Depois de cada resposta, explicar o efeito, permitir voltar e omitir perguntas irrelevantes. Os padrões abaixo se aplicam a projetos novos. Em projetos existentes, preservar os valores atuais até o usuário decidir alterá-los.

| Pergunta ao usuário | Por que perguntar e como orientar a resposta |
| --- | --- |
| Em qual projeto você quer configurar os agentes? | Mostrar a raiz Git detectada, a localização do YAML e os arquivos que poderão mudar. Escolher outra pasta refaz a detecção. Cancelar mantém tudo intacto. |
| Qual ferramenta vai chamar o modelo? | Listar adaptadores disponíveis e o comando atual. OpenCode permite instalar perfis quando compatível. Um comando personalizado mantém o controle com o usuário. Se faltar a ferramenta, explicar como instalá-la ou selecionar outra. |
| Quer separar o trabalho em perfis? | Recomendar os três papéis quando suportados e explicar cada limite. Permitir selecionar apenas algumas etapas ou manter os comandos atuais. Mostrar qual comando atenderá cada etapa sem perfil próprio. |
| Qual modelo deve atender cada etapa? | Recomendar inicialmente um único modelo para simplificar. Permitir escolher modelos diferentes por etapa quando disponíveis. Mostrar provedor, execução local ou remota, dados enviados e possíveis custos. Não inventar estimativas. |
| Onde o agente pode escrever? | Mostrar os caminhos detectados para testes e produto, explicar o que ficará bloqueado e permitir correções. Uma permissão ausente deve indicar a ação afetada e como revisar o caminho. Nunca oferecer liberação geral como correção automática. |
| Como o EvoHarness vai validar a entrega? | Mostrar o comando detectado, explicar teste de aceite e regressão e permitir corrigir a seleção. Se não houver validação suficiente, identificar a pendência antes de iniciar a execução. |
| O que fazer com perfis já existentes? | Mostrar diferenças por arquivo. Oferecer manter, instalar em outro nome ou substituir explicitamente com cópia de segurança. Explicar como restaurar a versão anterior. |
| Deseja aplicar esta configuração? | Exibir resumo por fase, permissões efetivas, limitações e arquivos criados, modificados ou removidos. Permitir aplicar, voltar ou cancelar. Depois de gravar, confirmar os caminhos e oferecer um diagnóstico local e o próximo comando. Não iniciar uma tarefa automaticamente. |

### Entregas pequenas e verificáveis

A tabela relaciona as entregas à evidência de validação.

| ID | Estado | Depende de | Entrega e critério de aceite |
| --- | --- | --- | --- |
| MEL-20.01 | Implementada · `test_profile_inventory` | — | Inventariar a configuração efetiva. Em projeto novo e existente, mostrar origem, comando e modelo conhecidos por etapa, ocultando segredos e indicando valores desconhecidos. |
| MEL-20.02 | Implementada · `test_question_contract` | 20.01 | Definir o contrato versionado das perguntas. Cada opção traz identificador, texto traduzível, finalidade, padrão, consequência, condição de exibição e validação. Testar o contrato sem interface gráfica. |
| MEL-20.03 | Implementada · `test_local_capabilities` | 20.02 | Consultar capacidades do adaptador sem chamar o modelo. Distinguir suporte confirmado, indisponível e desconhecido para perfis, sessões, modelos e permissões. |
| MEL-20.04 | Implementada · `test_guided_navigation` | 20.03 | Conduzir as perguntas na CLI. Testar respostas válidas, inválidas, retorno à pergunta anterior e cancelamento sem escrita. |
| MEL-20.05 | Implementada · `test_preview_read_only` | 20.04 | Gerar a prévia por fase e por arquivo. Conferir que os valores sensíveis estão ocultos e o Git permanece intacto. |
| MEL-20.06 | Implementada · `test_unattended_parity` | 20.05 | Resolver a mesma configuração sem diálogo. Entradas equivalentes geram a mesma prévia. Uma decisão obrigatória ausente retorna erro acionável sem aguardar entrada. |
| MEL-20.07 | Implementada · `test_planning_profile` | 20.03 | Preparar o perfil de planejamento no adaptador OpenCode. Validar leitura, saída estruturada e proibição de escrita. |
| MEL-20.08 | Implementada · `test_qa_profile` | 20.03 | Preparar o perfil de testes. Verificar que cria um teste nos caminhos permitidos e não altera produto, checklist ou especificação. |
| MEL-20.09 | Implementada · `test_developer_custom_folder` | 20.03 | Preparar o perfil de implementação. Verificar escrita no produto e proteção de testes, configuração do EvoHarness e especificações. |
| MEL-20.10 | Implementada · `test_install_idempotent` | 20.06–20.09 | Gravar apenas as escolhas autorizadas no YAML e nos arquivos do adaptador. Repetir a mesma configuração sem gerar diferenças. Preservar projetos com comandos personalizados. |
| MEL-20.11 | Implementada · `test_unattended_install` | 20.10 | Tratar colisões e falhas de escrita. Testar manutenção, renomeação, substituição autorizada, restauração após erro e preservação de edições concorrentes. |
| MEL-20.12 | Implementada · `test_phase_commands[True]` | 20.11 | Selecionar o perfil por fase na execução. Um agente simulado comprova a sequência, sessões independentes, contexto mínimo e preservação do trabalho válido nas retentativas. |
| MEL-20.13 | Implementada · `test_session_rejection_scoped_and_check` | 20.12 | Diagnosticar a configuração sem LLM. Mostrar perfil, caminho, restrição e ação possível para cada recusa, sem ampliar permissões. Confirmar a aplicação em projeto temporário. |
| MEL-20.14 | Implementada · `test_profile_comparison` | 20.13 | Registrar modelo e perfil por fase, tentativas, duração, tokens e custo quando disponíveis. Comparar perfis com o mesmo modelo e com modelos diferentes por tarefa aprovada, incluindo correções. |
| MEL-20.15 | Implementada · `test_desktop_contract` | 20.13 | Anunciar a capacidade e expor perguntas, prévia, validação e aplicação em formato estruturado pela CLI. Testar compatibilidade de versão sem instalar o Desktop. |
| MEL-20.16 | Implementada · `test_native_wizard_back_and_cancel` | 20.15 e MEL-03.1 | Exibir o assistente no Desktop. Reutilizar o contrato da CLI e explicar como atualizar uma CLI incompatível. Validar navegação e cancelamento. |
| MEL-20.17 | Implementada · `test_desktop_agent_files_and_diagnostics_match_terminal` | 20.16 e MEL-03.3 | Aplicar as escolhas pelo Desktop delegando a escrita à CLI. Comparar arquivos e diagnósticos com os da execução equivalente no terminal. |

**Conclusão em 14/12/2026.** A versão 0.22.1 identifica perfis herdados, recomenda os papéis ausentes, sugere pastas e explica os limites da identificação do provedor. A execução preserva a seleção por fase nas retentativas. O diagnóstico associa recusas à regra local compatível quando há evidência. A interface nativa permite voltar e cancelar sem alterar o projeto.

**Validação em 14/12/2026.** A regressão passou em seis grupos com 328 casos. A rodada específica de 34 testes incluiu um novo caso de herança. Os três aceites em `tests_desktop/test_agent_wizard.py` passaram. Consulte o [plano de validação](plano-de-validacao-modelos-locais.md#perfis-por-etapa-na-versão-0221).

**Integrações posteriores.** A MEL-01 amplia as comparações da etapa 20.14. A MEL-12 pode reutilizar a prévia de diferenças da etapa 20.05. Nenhuma das duas bloqueia o assistente inicial.

<a id="mel-01"></a>

## MEL-01 · Estruturar as métricas de execução

**Implementada em `1.69.0`**. O histórico associa os dois IDs ao primeiro cartão de cada atividade sob o mesmo contrato, modelo e limites. As fases instrumentadas preservam horários mesmo sem diário. Passaram 38 testes de histórico, telemetria, calibração e comandos.

**Parcial em `1.66.0`**. O bloco versionado metrics associa tentativas em ordem ao projeto, à tarefa original e ao diário de comandos. Os 28 testes de telemetria e diário cobrem reinício, atividade interna, timeout, interrupção e leitura legada. Vincular comparações pareadas e consolidar início e fim por fase quando o diário estiver indisponível.

A MEL-20.14 registra o perfil e o modelo quando identificáveis. A MEL-01 amplia as comparações.

**Objetivo.** Conseguir reconstruir o que aconteceu numa rodada e comparar execuções futuras, mesmo quando a tarefa tiver retentativas, reinícios ou atividades internas.

O EvoHarness já grava o último resultado em `.harness/run_log.json` e arquiva rodadas em `.harness/runs/`. A proposta é definir um esquema versionado para esse histórico, com unidades, identificadores e uma ordem que permita reconstituir a execução. [Telemetria atual](../core/telemetry.py)

**Escopo inicial**

- Identificar projeto, rodada, tarefa original, atividade interna e tentativa. Relacionar pais e filhos pelo ID e ordenar os registros dentro da rodada.
- Registrar início, fim, duração, limite configurado e resultado por fase. Incluir código de saída, timeout, interrupção, recomeço e causa observada do bloqueio, quando disponíveis.
- Registrar a identidade disponível do EvoHarness, do agente e do modelo, além dos limites e da política de execução efetivamente usados. Representar valores indisponíveis de forma explícita.
- Manter o histórico legível por ferramentas, com retenção configurável e tratamento de informação sensível. Documentar campos, unidades e leitura de arquivos antigos.
- Registrar os limites efetivos por fase e a origem da decisão de calibração de MEL-02.1, inclusive quando a CLI prevalecer. Expor esses dados ao dashboard de MEL-03.5 e associar a seleção de contexto de MEL-04 à tentativa em que foi usada.
- Para avaliar MEL-04.1, vincular à tentativa o modo de montagem, o tamanho observado do cartão e a referência à evidência da comparação pareada.
- Para avaliar MEL-11, registrar o formato do prompt, a identidade do modelo e a origem da contagem de tokens. Vincular as chamadas de planejamento, teste, implementação e correção à tarefa original.

**Critérios de conclusão**

- Uma rodada com uma atividade interna e um reinício pode ser reconstituída em ordem a partir dos registros.
- Uma tarefa aprovada, uma bloqueada por timeout e uma interrompida pelo usuário preservam estados e durações distinguíveis.
- O leitor trata registros legados com campos ausentes e mantém as métricas disponíveis.

<a id="mel-02"></a>

## MEL-02 · Transformar o histórico em sugestões verificáveis

**Parcial em `1.70.0`**. A calibração aceita variação de título e ID de uma tarefa com objetivo e aceite explícitos idênticos. A telemetria calcula mediana e P90 por fase e tipo de comando. Passaram 18 testes de calibração, métricas e histórico. Medir ganhos com o modelo real em rodadas comparáveis.

**Parcial em `1.67.0`**. A MEL-02.1 oferece ajuste opcional por fase para o mesmo contrato. O EvoHarness registra a amostra e reverte após piora. Passaram 87 testes da CLI, mais 13 na revisão e 19 da Web. Medir ganhos reais, ampliar a comparação para tarefas semelhantes e consolidar estatísticas por tipo de comando.

**30/12/2026 · Parcial.** Use `evoharness audit --history` no projeto para comparar variantes de recuperação, formato e pistas por contrato, fase, modelo e perfil. O relatório indica rodadas, aprovações, bloqueios, tempo sem timeouts, caracteres e chamadas ou tokens por aprovação incluindo o esforço das falhas. Com três rodadas distintas com a mesma falha, sugere uma hipótese sem aplicá-la. `test_history_compares_equivalent_attempts_and_preserves_missing_values` verificou separação, referências e dados ausentes.

**Dependências e referências.** MEL-01 para as novas análises

**Objetivo.** Identificar por que as execuções demoram ou falham e sugerir mudanças que possam ser avaliadas nas próximas rodadas.

`audit`, `audit --history` e `learn` já fornecem caminhos para examinar execuções e revisar orientações. A proposta é evoluir esses mecanismos para quantificar padrões, identificar a evidência de cada sugestão e comparar o resultado antes e depois de uma mudança. [Auditoria e aprendizado atuais](../README.md#ver-logs-e-melhorar-as-pr%C3%B3ximas-rodadas)

**Escopo inicial**

- Comparar rodadas equivalentes por projeto, tipo de tarefa, fase e perfil do agente. Mostrar os filtros e o tamanho da amostra ao lado do resultado.
- Medir aprovação na primeira tentativa, chamadas por tarefa aprovada, duração das fases e frequência de bloqueios e timeouts. Mostrar separadamente execuções que bateram no limite, pois sua duração real até a conclusão ficou desconhecida.
- Sugerir ações ligadas aos dados, como ajustar o limite de uma fase, investigar falhas de ambiente ou revisar a granularidade de tarefas com retentativas recorrentes.
- Registrar decisão, hipótese e métrica de comparação. Aplicar orientações aprendidas após aprovação explícita e apenas à etapa pertinente.
- Para MEL-04.1, propor ajustes nas janelas, na compactação ou nos limites de leitura a partir da terceira execução distinta com o mesmo padrão de falha.
- Para MEL-11, comparar tokens por tarefa aprovada, taxa de aprovação e retentativas entre formatos, incluindo o custo das tarefas que falharam.

**Critérios de conclusão**

- Um relatório identifica onde o tempo se concentrou e referencia as rodadas que sustentam cada sugestão.
- O relatório indica quando há poucos dados ou quando duas amostras têm condições diferentes.
- Uma mudança aprovada pode ser avaliada em rodadas equivalentes, com comparação de tempo, chamadas ao agente e resultado dos aceites.

### MEL-02.1 · Calibração automática da execução

Entrega parcial. Consulte os [limites implementados](compositor.md#calibração-do-tempo). Os requisitos abaixo incluem os próximos passos.

**Objetivo.** Ajustar progressivamente as próximas rodadas com base no histórico do projeto, mantendo a qualidade do aceite.

Usar os registros estruturados de MEL-01 como evidência das decisões. O app exibe os controles e a precedência em MEL-03.3 e consulta o valor efetivo e a justificativa em MEL-03.5. Nas comparações com MEL-04, indicar quando a seleção do contexto também mudou.

- Calcular automaticamente, ao fim de cada rodada, mediana e P90 de duração por fase e tipo de comando. Cruzar esses dados com timeouts, aprovação na primeira tentativa, chamadas por tarefa aprovada, bloqueios de ambiente e aceites que passam após o timeout do agente.
- Comparar amostras recentes de tarefas semelhantes, com modelo, fase e verificações compatíveis. Contabilizar timeouts separadamente. Com pouca evidência, manter o valor vigente e registrar o motivo.
- Distinguir os sinais antes de agir. Timeouts recorrentes com avanço verificável podem justificar mais tempo. Falhas de ambiente pedem diagnóstico. Retentativas sem avanço podem indicar que a tarefa precisa de mais contexto ou de uma divisão em passos menores.
- Controlar a calibração automática pela opção `auto_calibration` no YAML e pelas flags `--auto-calibration` e `--no-auto-calibration` no terminal. A flag da CLI prevalece na rodada. Sem flag, vale a configuração do projeto.
- Se o usuário informar `--timeout` ou `--extend-timeout`, inclusive `--extend-timeout 0`, suspender a calibração para toda a execução. Usar os tempos resultantes da precedência normal entre CLI, YAML e padrões internos, mesmo se `--auto-calibration` também estiver presente. A telemetria registra que o tempo foi definido pelo usuário.
- Quando estiver habilitada e nenhum tempo for informado na CLI, aplicar os ajustes dentro dos limites configurados e em passos pequenos. Preservar o YAML durante `run`. Mudanças de escopo e novas orientações para o agente continuam sujeitas à aprovação explícita.
- Registrar o valor anterior, o valor efetivo, a amostra e a justificativa. Comparar o efeito em rodadas equivalentes e reverter o ajuste automático se os resultados dos aceites piorarem.

**Critérios de conclusão**

- Com histórico suficiente e calibração habilitada, o EvoHarness ajusta a janela de uma fase sem intervenção manual e mostra as evidências usadas.
- Com amostra insuficiente ou falha de ambiente, mantém a janela vigente e registra a causa da decisão.
- A calibração pode ser ligada ou desligada no YAML e na CLI. Uma flag explícita substitui o valor do YAML somente naquela rodada.
- Uma execução com tempo explícito na CLI usa esse valor durante toda a rodada, sem aplicar ajustes automáticos. O YAML permanece intacto e cada aprovação continua sustentada pelos próprios aceites.

<a id="mel-03"></a>

## MEL-03 · Criar o EvoHarness Web com acesso remoto autenticado

A [MEL-39](#mel-39) prevê melhorar a apresentação desses recursos no celular.

**T017 parcial em 31/12/2026.** A matriz local em Chrome e Brave conferiu `localhost` e acesso direto por IPv4, recusa de acesso cruzado, reconexão e histórico contra os relatórios da CLI `1.18.1`. A auditoria confirmou o login via Tailscale em 30/12/2026 às 19h41. A validação operacional entre dispositivos pela VPN continua pendente, conforme o [roteiro da entrega 004](../specs/004-evoharness-web/quickstart.md#validar-a-t017-pela-vpn).

**Entrega parcial.** Em 29/12/2026, a interface planejada passou a ser uma aplicação web acessível pela internet com autenticação. Consulte a [especificação](../specs/004-evoharness-web/spec.md) e as [tarefas da entrega 004](../specs/004-evoharness-web/tasks.md). A primeira entrega cobre as fases 1 a 4. A fase 5 reúne os recursos complementares.

**Dependências.** A Web usará os contratos versionados da CLI, incluindo `capabilities --json` e a configuração guiada da [MEL-20](#mel-20). A MEL-01 e a MEL-02 ampliam as métricas e análises disponíveis.

**Objetivo.** Configurar projetos e acompanhar execuções pelo navegador em português do Brasil ou inglês. O backend único mantém o acesso ao Git, aos agentes e aos repositórios na máquina do servidor. CLI e Skill continuam independentes.

**Escopo.** As operações remotas dependem de autorização por conta, máquina e projeto. A especificação da Web prevalece sobre os requisitos anteriores de janela, bandeja e instalação nativa.

### Implementação Web em 29/12/2026

O usuário pediu uma arquitetura simples. Um backend Python serve HTML, JavaScript, CSS e a API v1. Ele mantém sessões e preferências em SQLite e executa a CLI na mesma máquina. A autenticação, as prévias de uso único, o acompanhamento e a parada são independentes do navegador. O [guia](../specs/004-evoharness-web/quickstart.md) descreve a inicialização e os limites da entrega. Os [aceites por tarefa](../specs/004-evoharness-web/tasks.md#evidências-e-pendências) registram o que foi validado e o que falta.

### Entregas planejadas para a Web

**Validação do planejamento em 29/12/2026.** Na raiz do repositório, `evoharness run --speckit specs/004-evoharness-web/tasks.md --plan-only --batch-size 22 --non-interactive` selecionou as 22 tarefas em ordem. A comparação com o Git confirmou que as 69 tarefas do Desktop mantiveram os textos e as marcações. A validação cobre a lista de trabalho. Os resultados da implementação estão registrados separadamente.

| ID | Entrega | Critérios de conclusão |
| --- | --- | --- |
| MEL-03.1 | Assistente e modos por projeto | Com zero projetos, o assistente orienta o cadastro, valida o caminho e configura o primeiro projeto. A inicialização dos arquivos do EvoHarness e da regra do Git é delegada à CLI. No modo CLI, uma instalação ausente abre a escolha de instalação automática, se suportada, ou manual. No modo Skill, o app oferece configuração, mantém um aviso persistente, impede a execução de atividades pela CLI e mostra estados da Skill somente quando verificáveis. |
| MEL-03.2 | Cadastro e recuperação de projetos | Com um projeto cadastrado, o app o abre automaticamente. Com vários, lista os projetos e indica a execução ativa. Verifica a acessibilidade dos caminhos sempre que mostra a lista. Um projeto movido pode ter o caminho substituído após validação, preservando perfil e histórico. A remoção exige confirmação e elimina apenas os dados do app associados ao projeto, incluindo backups. |
| MEL-03.3 | Configuração e prévia da execução | Projetos novos começam com perfil global. Ao ativar o perfil local pela primeira vez, o app copia os valores globais vigentes. O perfil local permanece independente e reaparece se for reativado. Na preparação de uma execução, o app explica flags compatíveis, valida parâmetros e dependências e mostra um resumo e a prévia do comando com segredos ocultos. Opções incompatíveis ficam preservadas e inativas. A configuração usa os controles da interface. |
| MEL-03.4 | Execução, parada e reconexão | Uma execução ativa por máquina. Fechar a aba ou sair da conta mantém o processo local. Ao voltar, o usuário autenticado recupera o estado comprovado pela CLI. A parada exige confirmação. Sem conexão, o painel mostra a última evidência datada e bloqueia comandos. |
| MEL-03.5 | Dashboard e histórico | Exibe estado do projeto, modo, tarefas e etapas, validações, erros, bloqueios, tentativas, arquivos alterados, linha do tempo e histórico. Modelo, provedor, duração e tokens aparecem quando a origem os disponibiliza. Dados sem evidência são apresentados como indisponíveis. O dashboard inicial usa as informações já expostas pelo EvoHarness e incorpora métricas adicionais à medida que MEL-01 e MEL-02 avançarem. |
| MEL-03.6 | Notificações | A conta escolhe eventos e marca avisos internos como lidos individualmente ou em lote. O navegador só notifica com permissão. Se ela for negada, a lista interna continua disponível. Reconectar não repete avisos antigos. |
| MEL-03.7 | Dados, migrações e perfis portáveis | Os perfis locais ficam em YAML versionado fora dos repositórios, sem sincronização automática. Migrações criam backup, validam o resultado e preservam valores existentes. Novas opções entram com seus padrões. YAML inválido é preservado e pode ser recuperado a partir de uma cópia válida. Os padrões são 10 backups e 90 dias de histórico, com retenção configurável. A importação valida e mostra diferenças antes de substituir o perfil. A exportação pela Web omite segredos. |
| MEL-03.8 | Diagnóstico, ajuda e atualização do app | O diagnóstico apresenta a evidência, o impacto provável e os campos da correção proposta. A aplicação exige aprovação explícita e é seguida de validação. O app oferece documentação e ajuda contextual para CLI e Skill. A Web mostra versões e compatibilidade do backend e CLI. |
| MEL-03.9 | Ciclo de auditoria e aprendizado | Permite auditar o histórico, acompanhar sinais, revisar propostas, aprovar ou desativar orientações e avaliar o que mudou nas execuções. O app apresenta evidências e oferece as ações. O EvoHarness detecta os sinais, registra as decisões e aplica as orientações. |

A MEL-07 usa o acompanhamento de MEL-03.4 e o canal de decisão necessária de MEL-03.6 para abrir a dúvida da tarefa e receber uma orientação diretamente na Web.

A MEL-15 usa o estado recuperado pela MEL-03.4 para explicar o que aconteceu e oferecer ações locais compatíveis com a CLI instalada.

A MEL-08 amplia a prévia de MEL-03.3 com a lista ordenada de tarefas que o EvoHarness seleciona para o lote Spec Kit.

A MEL-12 fornece ao diagnóstico de atualização da MEL-03.8 um resumo das mudanças efetivamente aplicadas ao YAML.

### Histórico do protótipo Desktop

Os resultados abaixo pertencem às entregas 001 e 002. As tarefas web exigem validação própria.

Na MEL-03.3, a tela do projeto em modo CLI já oferece a seleção da fonte das tarefas, o
resumo com origem e encaminhamento e a prévia mascarada. A confirmação usa o identificador
da preparação, e o Desktop revalida a compatibilidade da CLI antes de iniciar.

Na MEL-03.4, o controle de execução do Desktop já consulta a evidência vigente da Skill nos
projetos cadastrados. Uma atividade Skill verificável bloqueia a reserva CLI e identifica o
projeto e a rodada para acompanhamento. Quando há evidências conflitantes, a consulta global
indica indisponibilidade.

O IPC do Desktop já consulta o estado por projeto, a execução ativa global e o histórico
terminal do projeto. O histórico aceita um limite e retorna as rodadas verificadas mais
recentes primeiro. A configuração e as saídas brutas dos relatórios ficam fora dos DTOs.

O acompanhamento já mostra tarefa, etapa, tentativas e resultados conforme a evidência disponível.
Uma execução ativa bloqueia um novo início e permite abrir o acompanhamento do projeto ativo.
No modo CLI, a interface delega a parada segura e a retomada ao EvoHarness e informa se o resultado
foi verificado. A parada durante uma pausa informa que nenhuma nova tarefa foi iniciada.

O Desktop já mantém a janela oculta ao fechar e oferece **Abrir janela** e **Sair** na
bandeja. **Sair** encerra o aplicativo quando a consulta confirma que não há execução ativa.
Com execução ativa, o diálogo oferece **Deixar rodando**, **Parar e aguardar** e **Cancelar**.
Se o resultado da parada for inconclusivo, o diálogo informa que a parada não foi verificada
e volta a oferecer as três escolhas. Enquanto o Desktop está aberto, o código de saída
da CLI iniciada por ele confirma o fim do processo e libera a execução ativa.
O IPC já emite `desktop://tray-state` quando a janela é mostrada ou ocultada e quando a
consulta detecta uma mudança no estado da execução ativa. O campo `activeExecution` vale
`null` quando a consulta é inconclusiva. Ao reabrir a janela pela bandeja, a interface
consulta novamente o estado da execução para atualizar o acompanhamento.
O domínio já verifica a rodada conhecida por PID e hora de criação ou pelo relatório
terminal vinculado ao registro durável. Quando a evidência é insuficiente, retorna
estado indisponível. Na abertura do aplicativo, a verificação inicial encaminha uma
execução comprovadamente ativa ao acompanhamento. As consultas posteriores podem
atualizar o histórico quando chega um resultado verificável e respeitam a navegação
do usuário.

### Integrações futuras da Web

Quando MEL-02.1 estiver disponível, a preparação da execução expõe a opção de calibração e indica quando um tempo explícito impede seu uso na rodada. O dashboard consulta a telemetria de MEL-01 para exibir o limite efetivo e a justificativa registrada pelo EvoHarness.

Os segredos ficam em texto plano no YAML local, conforme a especificação. A interface informa que os arquivos e backups podem conter valores legíveis e oculta esses valores nas prévias, telas comuns, registros, notificações e diagnósticos.

#### Ciclo de aprendizado no app

1. **Auditar o histórico.** Permitir iniciar uma auditoria do projeto, consultar o último relatório e abrir as rodadas que sustentam os achados. Agrupar as falhas por fase e etapa e mostrar quantas rodadas foram analisadas.
2. **Acompanhar sinais e propostas.** Mostrar a diferença entre um sinal observado, uma proposta pronta para revisão e uma orientação aprovada. Exibir quantas ocorrências e quantas rodadas distintas sustentam cada item. Quando a evidência ainda for insuficiente, explicar o que falta segundo a regra do EvoHarness.
3. **Revisar a proposta.** Mostrar o texto que entrará nos prompts, o projeto e as etapas em que se aplica. Permitir navegar até as tarefas e tentativas de origem antes de decidir.
4. **Decidir.** Permitir aprovar, deixar pendente ou desativar uma orientação aprovada. A aprovação e a desativação exigem ação explícita e são delegadas ao EvoHarness. O app confirma o resultado consultando o estado registrado.
5. **Acompanhar a aplicação.** Mostrar em quais tentativas a orientação entrou no prompt. Quando houver rodadas equivalentes, comparar aprovações, tentativas, duração e a frequência do sinal antes e depois. Quando faltarem dados, explicar quais condições ainda impedem a comparação.

**Critério de conclusão.** A partir de uma execução registrada, o usuário consegue auditar o projeto, chegar às evidências de uma proposta, aprová-la, confirmar que ela foi aplicada numa rodada posterior e desativá-la pelo app. A tela distingue, por exemplo, **aprovada**, **14 ocorrências em 2 rodadas** e **ainda sem comparação**. Cada estado é sustentado pelo registro correspondente do EvoHarness.

### Decisões técnicas e validação

- Inventariar quais versões, flags, eventos, validações e estados de processos a CLI expõe e quais dados da Skill são verificáveis.
- Validar acesso entre dispositivos, revogação, perda da conexão e reconciliação com o processo local. Verificar o isolamento entre contas em cada operação e fluxo de eventos.
- Definir contratos de armazenamento e migração para os YAMLs do app e testes dos fluxos de sucesso, erro, recuperação e compatibilidade. Verificar em repositórios de tecnologias diferentes e confirmar que a CLI funciona de forma independente.

### Evolução futura

- Android e iOS.
- Execuções simultâneas em projetos diferentes.
- Verificação de novas versões da CLI, quando houver uma fonte confiável de releases.

<a id="mel-04"></a>

## MEL-04 · Melhorar a memória e a seleção de contexto reutilizável por tarefa

**30/12/2026 · Parcial.** Use `--related-context` em `evoharness run` para comparar até 30 rodadas locais da implementação. O EvoHarness compara termos do objetivo e exige compatibilidade de contexto, regras, critérios explícitos e comandos. Verifica as revisões das referências e registra a origem ou o descarte em `retry_memory`. A opção fica desativada por padrão. `test_related_hints_only_from_matching_project_context` confirmou o descarte após mudança de arquivo ou comando.

**Dependências e referências.** Histórico atual para a primeira versão. MEL-01 e MEL-02 apoiam a comparação dos resultados.

**Implementado.** Uma nova rodada isolada da mesma tarefa recupera o diagnóstico da última tentativa registrada por etapa quando o contrato, a revisão da fonte, a branch e o commit base coincidem. O primeiro prompt de cada etapa recebe essa evidência. A recuperação da tentativa que estava em execução no momento da interrupção continua proposta.

A MEL-07 amplia o contexto da próxima chamada com a orientação dada pelo usuário para uma dúvida bloqueante da mesma tarefa.

No caso da T-032 do `bomber-remake`, duas chamadas atingiram 660 segundos e o diagnóstico antigo atribuiu o bloqueio à falta de asserção. O EvoHarness passou a registrar o timeout durante a criação do aceite e a interpretar esse registro legado pelo código de saída 124 quando recuperar o contexto.

**Objetivo.** Reduzir a repetição de investigações, diagnósticos e buscas por contexto. Para cada tarefa e etapa, o EvoHarness seleciona o material relevante já conhecido e o inclui em um prompt novo, dentro do orçamento de contexto.

**Escopo inicial**

- Registrar memória estruturada por projeto, tarefa, etapa e critério de aceite. Guardar referências aos arquivos e revisões consultados, comandos de verificação, resultados observados e decisões aprovadas. Incluir a origem de cada registro.
- Priorizar correspondências exatas, como a mesma tarefa em uma nova tentativa. Verificar se os arquivos relevantes, as regras e os comandos de aceite continuam compatíveis com o registro antes de reaproveitá-lo.
- Para uma tarefa parecida, comparar objetivo, critérios, componentes afetados e etapa. Usar os registros mais relevantes como pistas para investigação. Se os candidatos forem fracos ou o contexto tiver mudado, coletar contexto atualizado.
- Registrar quais itens entraram no prompt e o motivo da seleção, descarte ou revalidação. Preservar os limites de contexto, a separação entre projetos e o tratamento de dados sensíveis.
- Vincular essas decisões à tentativa no histórico de MEL-01. Na avaliação com MEL-02, identificar quais rodadas usaram o reaproveitamento e se também houve ajustes de tempo de MEL-02.1.
- Manter os aceites executáveis como fonte de aprovação. Aplicar orientações aprendidas somente após aprovação explícita e na etapa em que se aplicam.

**Critérios de conclusão**

- Uma nova tentativa da mesma tarefa reaproveita informações pertinentes sem incluir o histórico completo.
- Uma mudança relevante em arquivos, regras ou comandos provoca descarte ou nova verificação do registro afetado.
- Uma tarefa semelhante recebe pistas com origem rastreável e passa pelos próprios aceites antes da aprovação.
- Uma comparação de rodadas equivalentes mostra o efeito da seleção na quantidade de contexto, nas chamadas ao agente e no resultado dos aceites.

<a id="mel-041"></a>

### MEL-04.1 · Fatiar o contexto do agente de forma determinística

**Parcial em `1.63.0`**. A opção `--slice-context` inclui cabeçalhos e janelas identificadas por linha e hash. A tentativa registra modo e tamanho do cartão. Passaram 71 testes selecionados da CLI e seis do compositor Web. Comparar rodadas equivalentes com o mesmo modelo e vincular as medições.

**Dependências e referências.** O cartão inicial usa a montagem atual. MEL-01 e MEL-02 apoiam a avaliação. A leitura e a edição mediadas dependem de integração com a CLI do agente.

**Objetivo.** Enviar ao agente os trechos pertinentes à tarefa e à falha observada, preservando os critérios de aceite e as restrições da etapa. Referência de origem disponível no arquivo local `especifica_o_montagem_de_contexto_em_3_camadas_v3_zero_depend_ncias.md`.

Sem a opção, o EvoHarness monta um prompt novo por chamada e inclui arquivos de contexto a partir do início, com truncamento por caracteres. A proposta usa os arquivos selecionados pela tarefa e, quando disponível, pela memória de MEL-04. [Montagem atual](../core/context.py)

**Escopo inicial**

- Oferecer o fatiamento como opção para qualquer fonte de tarefas. Incluir cabeçalho e janela de linhas em torno de uma localização explícita da tarefa ou do diagnóstico. Definir ordem estável para vários alvos e fallback para arquivos novos ou sem localização. Identificar cada linha com número e hash curto.
- Garantir um teto em caracteres para o cartão completo. Preservar requisitos, restrições e critérios, seguidos pelo alvo. Sob pressão de espaço, compactar ou omitir primeiro a última falha e depois os contratos auxiliares, quando disponíveis. Subdividir quando for possível preservar critérios independentes e bloquear com diagnóstico quando o conteúdo obrigatório ainda exceder o teto.
- Usar a stdlib no módulo de fatiamento. Avaliar a extração de funções, classes e assinaturas vizinhas por `ast` como complemento para Python. Usar janelas de linhas como opção universal e aproveitar o `fast_check` que o projeto já configura para sua tecnologia.
- Aplicar a política de caminhos e o mascaramento ao contexto incluído no cartão. Conter leituras na raiz resolvida, bloquear arquivos sensíveis e links externos e delimitar código e logs como dados.

**Critérios de conclusão**

- Com os mesmos arquivos locais, configuração, tarefa e diagnóstico, duas montagens produzem cartões idênticos byte a byte. O teste cobre um alvo localizado, um arquivo novo e um alvo sem localização.
- O teto e a ordem de compactação são verificáveis. Quando o conteúdo obrigatório excede o limite, a execução registra a subdivisão ou o bloqueio.
- A comparação pareada usa o mesmo commit inicial, especificação, testes, modelo e ambiente e guarda evidências em um registro somente de acréscimo. Compara tamanho do cartão, tempo, chamadas e resultados dos aceites. Registra tokens como `not observable` quando o provedor não os reportar. MEL-01 fornece os vínculos com as tentativas e MEL-02 usa os registros para avaliar recorrência.

**Integração posterior.** Avaliar por CLI o suporte a `read_range`, com limite por chamada e por passo, e a edição ancorada. Fazer cumprir os limites também nas ferramentas nativas do agente quando a integração oferecer leitura e escrita mediadas. Validar a revisão do arquivo ou o digest do intervalo inteiro antes da escrita. Para dar retorno imediato ao agente, avaliar validadores declarados pelo projeto ou fornecidos pelo adaptador, com escopo por arquivo ou grupo de arquivos. Reutilizar ferramentas já disponíveis no projeto, como `node --check` para JavaScript, e usar parsers da stdlib quando aplicáveis. Se a CLI não oferecer retorno na mesma sessão, usar o `fast_check` após a chamada do agente. Registrar quando a checagem não estiver disponível. Os aceites continuam independentes dessas verificações.

A MEL-11 investiga como serializar o contexto selecionado por MEL-04.1 sem perder requisitos ou evidências.

<a id="mel-042"></a>

### MEL-04.2 · Explicar o bloqueio por limite de contexto

**Implementada em `1.63.1`**. A CLI identifica a tarefa, o tamanho obrigatório, o teto, a opção `--max-context-chars` e o registro. Os 13 testes selecionados cobrem o planejamento e a criação do aceite com os dois modos, sem chamada ao agente.

**Dependências e referências.** Montagem de contexto atual

**Objetivo.** Mostrar no terminal por que a preparação do contexto bloqueou uma tarefa e como ajustar o limite.

Na execução da T001 da entrega 002, o terminal exibiu `UNKNOWN_FAILURE`. O registro da tentativa identificou `context_limit`: o contexto obrigatório excedeu os 14.000 caracteres configurados e o agente não foi chamado. A melhoria se aplica à montagem atual e pode ser entregue independentemente do fatiamento de MEL-04.1.

**Critérios de conclusão**

- Ao exceder `max_context_chars`, `evoharness run` identifica a tarefa, informa que o bloqueio ocorreu antes da chamada ao agente e exibe o tamanho do contexto obrigatório e o limite efetivo em caracteres.
- A mensagem indica como ajustar `--max-context-chars` e preserva o caminho do registro de execução.
- Um teste de regressão verifica a mensagem no terminal e confirma que o agente não é chamado nesse cenário.

<a id="mel-043"></a>

### MEL-04.3 · Memória estruturada entre tentativas da mesma etapa

**Dependências e referências.** MEL-04 e registros de tentativa. Comparação com a versão `0.39.0`.

A versão `0.40.0` inclui até três falhas distintas da mesma sequência em cada prompt novo, respeitando o espaço disponível. A prioridade é P1 porque a [T009](historico-de-problemas.md#25122026--teste-da-t009-ignora-identificador-com-acento) repetiu diagnósticos e a versão anterior não preservava a sequência de abordagens relatadas. Consulte a [seleção e o descarte de evidências](fluxo-de-execucao.md#memória-entre-tentativas).

| Ordem | Dependência | Decisão e evidência de aceite |
|---|---|---|
| M04.3-A | Registros de tentativa | Separar hipótese e abordagem de resultados observáveis, com referência à tentativa. Em `tests/test_retry_memory.py`, o resumo passou a chegar ao segundo prompt, sem a transcrição nem o valor sensível de teste. |
| M04.3-B | M04.3-A | Descartar duplicatas, limitar a três observações e respeitar o orçamento. Os testes alteram regras, critério, comando e arquivos, conferem os motivos de descarte e mantêm a instrução final de resposta. |
| M04.3-C | M04.3-B | Registrar a seleção em `retry_memory`. O teste de planejamento confirma que as tentativas 2 e 1 chegaram à terceira chamada e que QA e implementação começaram sem essa memória. O aceite permanece obrigatório. |

Em 26/12/2026, duas cópias do mesmo commit usaram o mesmo script de agente local e o mesmo comando de aceite. As duas tiveram duas falhas e aprovação na terceira chamada. O último prompt tinha 2.521 caracteres em `0.39.0` e 3.315 em `0.40.0`. Na versão nova, a memória acrescentou 450 caracteres na segunda chamada e 743 na terceira. A orientação sobre arquivos citados também mudou. O script produziu a mesma sequência por construção. A comparação comprova o transporte das evidências e mede o custo em caracteres. O impacto sobre o número de chamadas de um modelo real ainda precisa ser medido.

A regressão da CLI passou nos 613 casos coletados no início da execução. Os 43 testes finais de memória, planejamento e contexto incluíram dois casos novos, totalizando 615 testes distintos. A instalação local retornou `evoharness 0.40.0`. Fora do repositório, a conferência dos quatro módulos instalados e a execução de `evoharness audit` confirmaram a atualização.

<a id="mel-05"></a>

## MEL-05 · Configurar pausa entre tarefas em lote

**Implementada em `1.65.0`**. Para reduzir sobreposição de requisições, lotes aguardam 30 segundos entre tarefas por padrão. A CLI e a Web aceitam zero. Passaram 15 testes da CLI e 7 do compositor, incluindo interrupção e rejeição em tarefa avulsa.

**Objetivo.** Espaçar o início de tarefas consecutivas para reduzir a chance de atingir o limite de requisições simultâneas do provedor. A motivação é uma retentativa do agente que recebeu `max_parallel_requests`, com limite de 4 e nenhuma vaga disponível. A pausa pode ajudar quando requisições ainda estão ativas no provedor e continua sujeita à concorrência de outros clientes que usam a mesma chave.

- Use `task_delay_sec` no YAML e `--task-delay` na CLI, em segundos inteiros. Usar 30 segundos como padrão inicial e aceitar `0` para desativar. A flag prevalece na rodada e valores negativos são rejeitados.
- Aplicar a pausa depois que uma tarefa termina e antes de iniciar a próxima, tanto em `--tasks-file` quanto em `--speckit`. As retentativas da mesma tarefa seguem a política vigente.
- Informar a duração da espera no terminal e permitir que uma solicitação de parada interrompa a espera sem iniciar a próxima tarefa.

**Critérios de conclusão**

- Um lote de duas tarefas espera uma vez com o valor padrão ou o valor configurado. A flag pode reduzir, ampliar ou desativar a pausa definida no YAML.
- Uma tarefa única, o final do lote, a prévia com `--plan-only` e uma execução encerrada antes da próxima tarefa não introduzem espera.

<a id="mel-06"></a>

## MEL-06 · Aceitar checklists auxiliares em arquivos de tarefas do Spec Kit

**Implementada em `1.72.1`**. Seções auxiliares explícitas ficam fora da seleção e da marcação. Passaram 52 testes com prévia estrita, publicação, preservação de bytes e diagnóstico de órfãos.

**Dependências e referências.** Leitor atual do Spec Kit

**Objetivo.** Permitir que um `tasks.md` mantenha checklists de conformidade e tarefas de implementação no mesmo documento.

No projeto `bomber-remake`, `evoharness run --speckit --isolated --non-interactive` bloqueou antes de selecionar tarefas com a mensagem `Linha 23: checkbox sem tarefa associada.` O arquivo começava com cinco checkboxes no checklist de conformidade constitucional e depois definia as tarefas sob títulos como `#### T-032: Sistema de Bombas`. O leitor estrito exigiu que o primeiro checkbox auxiliar pertencesse a uma tarefa. [Leitor atual do Spec Kit](../adapters/speckit_batch.py)

Como solução temporária, os cinco itens auxiliares foram convertidos em marcadores comuns. A prévia com `--batch-size 1 --plan-only` selecionou `T-032` após a alteração. A execução isolada também exige que o usuário guarde as alterações locais antes de iniciar a tarefa.

**Critérios de conclusão**

- Um teste de regressão cobre um checklist auxiliar antes da lista de tarefas. A prévia e a execução selecionam a primeira tarefa pendente elegível.
- Os itens auxiliares ficam fora da seleção, do registro de progresso e da marcação automática de checkboxes, com o texto original preservado.
- Um checkbox órfão dentro da lista de tarefas continua gerando diagnóstico com o número da linha. Os formatos de tarefas em lista simples e agrupada continuam aceitos.

**Entrega parcial na 0.17.2.** O leitor estrito reconhece legendas de marcadores como `- [P]` e `- [Story]` como notas, inclusive o caso da linha 572 de `specs/001-blast-grid-chronos-escape/tasks.md`. A regressão cobre a leitura sem reescrever o arquivo e a rejeição de um checkbox malformado. Os critérios para checkboxes auxiliares continuam em aberto.

<a id="mel-07"></a>

## MEL-07 · Encaminhar dúvidas bloqueantes por hook e responder na Web

A [MEL-40](#mel-40) detalha a pergunta e mantém a resposta única deste canal.

**Implementada em 30/12/2026.** A CLI `1.2.0` anuncia `questions:1`. A Web `0.2.0` registra as pendências automaticamente nas execuções compatíveis. A integração independe da tecnologia e do agente. O escopo é a implementação isolada antes de novas edições. As perguntas do planejamento e a criação do teste mantêm seus fluxos próprios.

| Ordem | Entrega | Evidência |
|---|---|---|
| 1 | MEL-07.1 · Persistir a pergunta e publicar o evento antes de aguardar | `tests/test_questions.py` verifica entrega única, falha do notificador e leitura após reabrir o banco. |
| 2 | MEL-07.2 · Aguardar e reaplicar a decisão na mesma tentativa | Uma resposta recuperada chegou ao primeiro prompt e o aceite rejeitou o resultado incorreto. |
| 3 | T019 · Responder pela Web | `test_web_questions.py` verificou sessão nova, recusa de outra conta, vínculo com a tarefa, resposta única, parada e aceite. `test_browser.py` verificou o aviso no Chrome. |

A validação final aprovou 1.047 testes da CLI em 60 grupos e, em seguida, 28 testes Web. Os 17 casos de `tests/test_questions.py` cobriram 100% das linhas e decisões de `core/questions.py`, incluindo a disputa entre duas respostas simultâneas.

Consulte o [uso pela CLI](fluxo-de-execucao.md#dúvidas-de-implementação) e o [guia da Web](../specs/004-evoharness-web/quickstart.md#responder-a-uma-dúvida).

**Dependências e referências.** MEL-03.4 e MEL-03.6 para acompanhamento e notificação. MEL-04 para reaproveitar o contexto.

**Objetivo.** Quando o agente encontrar uma dúvida que o impede de prosseguir na implementação, pedir uma decisão ao usuário e carregar a resposta na próxima chamada da tarefa.

**Escopo inicial**

- O agente declara a dúvida bloqueante em uma resposta estruturada, com a pergunta e o contexto mínimo para decidir. O EvoHarness registra a pendência com o projeto, a tarefa, a etapa e a tentativa, e suspende novas chamadas daquela tarefa enquanto aguarda a resposta.
- Ao registrar a pendência, o EvoHarness dispara um hook configurável com um evento versionado e um identificador da dúvida. A primeira implementação usa o canal de notificação da Web. O usuário pode configurar outro destino ou uma integração própria sem depender da CLI do agente.
- Ao abrir a notificação, a Web mostra a pergunta, o contexto relevante e um campo para o usuário responder com uma decisão, uma explicação ou uma orientação. O EvoHarness grava a resposta vinculada à dúvida e inclui seu texto no prompt novo da próxima chamada da tarefa.
- A dúvida e a resposta persistem entre reinícios. A espera pela resposta fica fora do tempo do agente e da contagem de retentativas. O aceite da implementação continua sendo verificado pelo EvoHarness.

**Critérios de conclusão**

- Uma dúvida declarada pelo agente gera uma pendência e uma notificação que abre a tela da tarefa. A resposta enviada por essa tela aparece no primeiro prompt após a retomada.
- Se o usuário fechar a aba ou o hook falhar, a dúvida continua disponível para consulta e resposta. Reentregar o mesmo evento mantém uma única pendência.
- Um teste usa um hook personalizado para receber o evento. Outro confirma que a orientação persiste após reinício e permanece vinculada à tarefa e à etapa que a solicitaram.

<a id="mel-08"></a>

## MEL-08 · Mostrar o plano de tarefas ao montar o comando de execução

**Implementada em 31/12/2026.** A prévia distingue tarefas concluídas, ausência de itens reconhecidos, dependências inválidas ou circulares, IDs repetidos, campos sem tarefa e marcações inválidas. O teste em tela estreita verificou linha e ID, ausência da descrição privada e impossibilidade de iniciar. Passaram 78 testes direcionados da CLI e 8 da Web.

**Dependências e referências.** MEL-03.3 para a prévia na Web e `run --speckit --plan-only` para a seleção.

**Objetivo.** Mostrar, na tela de preparação da execução, quais tarefas do Spec Kit o EvoHarness pretende executar e em que ordem.

- Ao montar um comando com `--speckit`, a Web consulta o planejador do EvoHarness com os parâmetros da execução que está sendo preparada. A prévia usa a mesma fonte, o mesmo tamanho de lote e a mesma resolução de dependências da execução real.
- Mostrar o ID e o título de cada tarefa na ordem planejada, com as dependências que determinam a sequência. Exibir a política do lote, explicando se ele para na primeira falha ou se segue com tarefas independentes.
- Atualizar a prévia quando a fonte, o tamanho do lote ou a política mudar. Se a seleção estiver vazia ou o planejamento falhar, mostrar o motivo na tela.

**Critérios de conclusão**

- Com os mesmos parâmetros e o mesmo estado do checklist, a prévia e a execução selecionam as mesmas tarefas na mesma ordem.
- A prévia funciona sem chamar o agente nem alterar o checklist. O usuário inicia a execução por uma ação própria na tela.
- Um teste cobre uma dependência que muda a ordem do arquivo e outro confirma que alterar o tamanho do lote atualiza a seleção exibida.

<a id="mel-09"></a>

## MEL-09 · Guiar a implementação por critério no Spec Kit isolado

**Dependências e referências.** Usa os aceites e o fluxo de publicação existentes. MEL-14 propõe contratos adicionais com exemplos independentes.

Com TDD e sem um aceite explícito da tarefa, o EvoHarness percorre os critérios na ordem do checklist. Para tarefas agrupadas, transforma os itens pendentes em critérios quando o arquivo ainda não os declara. O agente cria o teste, corrige erros reportados na execução e implementa o critério depois de o EvoHarness confirmar a falha funcional. A aprovação da tarefa depende da verificação final de todos os critérios.

**Evidência de validação.** Um teste de regressão exercita dois critérios com um agente simulado. O primeiro teste quebra com erro de sintaxe ou de execução. A chamada seguinte recebe o diagnóstico, corrige o teste preservado e a implementação do primeiro critério passa antes de começar o segundo. O checklist é atualizado após a validação conjunta. [Teste de execução isolada](../tests/test_isolated.py)

A MEL-11 estende esse fluxo para tarefas cujos critérios ainda exigem mais de uma etapa verificável.

<a id="mel-10"></a>

## MEL-10 · Verificar segurança durante implementação e aceite

**Dependências e referências.** Usa os critérios independentes e as verificações de publicação existentes. Integração posterior com a orientação por critério da MEL-09.

**Objetivo.** Incorporar requisitos e verificações de segurança no próprio ciclo de implementação, teste e aprovação da tarefa.

- Antes de implementar, identificar quais superfícies a alteração toca, como permissões, entradas externas, arquivos, dados sensíveis, dependências ou comunicação de rede. Registrar apenas os requisitos de segurança aplicáveis ao comportamento alterado.
- Incluir o requisito pertinente no prompt da etapa e validá-lo com um teste independente. Por exemplo, uma mudança de permissões deve comprovar que uma operação permitida funciona e que uma operação sem autorização é recusada.
- Reusar os testes e verificadores nativos que o projeto configurar. Registrar a origem, o comando, o resultado e a evidência por critério. Se uma verificação obrigatória falhar ou ficar inconclusiva, impedir a aprovação e levar a causa à próxima tentativa.

**Critérios de conclusão**

- Uma tarefa com requisito de segurança recebe instruções específicas na implementação e uma verificação própria antes da publicação.
- Um teste de regressão comprova que a falha de um critério obrigatório bloqueia a aprovação mesmo quando a suíte funcional geral passa.
- Uma tarefa sem requisito de segurança aplicável segue o ciclo normal, sem exigir ferramentas adicionais.

<a id="mel-11"></a>

## MEL-11 · Decompor tarefas e avaliar um protocolo compacto para modelos pequenos

**31/12/2026 · Implementada.** Use `evoharness run --prompt-format compact` com a fonte escolhida para reduzir o texto fixo das etapas de execução. O padrão `standard` preserva o formato anterior. Templates personalizados permanecem intactos. `test_compact_preserves_contract_and_custom_template` conferiu os critérios e uma medição local da mesma tarefa passou de 2.004 para 1.662 caracteres.

**Dependências e referências.** Planejamento no TDD isolado e retomada cobertos por `tests/test_decomposition.py` e `test_planned_units_preserve_source_and_require_all_acceptances`. A [comparação local](plano-de-validacao-modelos-locais.md#mel-11--formatos-de-prompt) mediu tokens, tempo, erros e aprovação. O ganho depende da integração. MEL-01 e MEL-02 apoiam a medição e a comparação; MEL-04.1 complementa a seleção de contexto.

**Objetivo.** Ajudar modelos pequenos a executar uma etapa simples por chamada, com contexto suficiente para implementar e verificar o comportamento pedido. A proposta investiga um protocolo próprio com semântica independente do modelo e estratégias de serialização intercambiáveis.

### Decomposição

**Implementado em 0.18.0.** O [planejamento por tarefa](fluxo-de-execucao.md#planejamento-de-cada-tarefa) usa referências numéricas ao texto, mantém o contrato de origem e revalida o conjunto. A comparação entre `standard` e `compact` foi concluída. Outras serializações são propostas. A análise de dependências semânticas permanece na MEL-17.

- Partir da tarefa, dos critérios, das restrições e dos aceites já disponíveis. Quando um critério exigir várias ações, dividi-lo em etapas pequenas com objetivo observável, escopo de alteração, dependências e verificação própria.
- Reaproveitar critérios e testes existentes e manter o vínculo entre cada etapa e seu requisito de origem. Antes de avançar, o EvoHarness valida a resposta e executa a verificação da etapa. A aprovação da tarefa original exige que todos os critérios obrigatórios continuem satisfeitos na validação final.
- Dar ao modelo apenas a etapa atual, os trechos pertinentes e a evidência necessária para corrigir uma falha. Se uma ambiguidade mudar o resultado esperado, registrar a decisão pendente.

### Formatos a comparar

| Mecanismo | Uso proposto |
| --- | --- |
| Inglês conciso | Instruções semânticas sobre o que fazer, o que preservar e quando encerrar. |
| Linguagem estruturada ou DSL própria | Objetivo, escopo, restrições e critérios de aceite. Usar uma gramática pequena e nomes legíveis. |
| Pseudolinguagem compacta | Alternativa de texto estruturado para comparar custo e interpretação com uma DSL ou YAML. |
| TOON — Token-Oriented Object Notation | Serializar listas homogêneas, como resultados de testes e inventários. O formato tabular declara os campos uma vez e permite comparar a contagem com JSON usando o tokenizer do modelo. [Repositório do TOON](https://github.com/toon-format/toon) |
| JSON Schema | Validar a estrutura das respostas. O EvoHarness também verifica escopo, critérios e resultados com as verificações do projeto. |
| Adaptadores por modelo | Selecionar o formato e a estratégia de serialização com evidência de comparação para o modelo configurado. |
| Tokenizer do modelo | Medir os tokens do prompt antes da chamada, quando disponível. Registrar separadamente o consumo observado na execução, quando o provedor o expuser. |

Ilustração da mesma etapa em duas notações candidatas.

```yaml
task: Implement JWT authentication
validate:
  - signature
  - expiration
invalid_token: HTTP 401
scope: authentication module only
```

```text
TASK: JWT auth
CHECK: signature, expiration
INVALID => HTTP 401
SCOPE: auth module only
```

Exemplo de lista tabular em TOON.

```text
[3]{id,status,priority}:
  T01,pending,high
  T02,done,low
  T03,pending,high
```

Evitar abreviações complexas, símbolos arbitrários e Base64 como forma de compactar prompts. Preservar informações essenciais para os aceites e testar a compreensão de cada formato no modelo que vai usá-lo.

### Como medir

**Métrica principal.** Tokens de entrada e saída gastos por tarefa original implementada e validada pelo EvoHarness, incluindo planejamento, testes, correções e retentativas. Em lotes, incluir no custo as chamadas de tarefas que não chegaram à aprovação e publicar também a taxa de aprovação. Se o provedor não expuser o consumo de uma chamada, registrar a medição indisponível e identificar estimativas do tokenizer como tais.

**Critérios de conclusão**

- Demonstrar a decomposição de uma tarefa com vários critérios, com verificação por etapa e validação final da tarefa inteira.
- Comparar o fluxo atual com pelo menos uma representação candidata, usando os mesmos requisitos, commit base, testes, modelo e ambiente. Registrar tokens por tarefa aprovada, taxa de aprovação, chamadas, tempo e falhas de interpretação do formato.
- Já implementado como apoio à comparação: [benchmark reproduzível de prompts](benchmark-de-prompts.md), com aceites independentes e histórico JSONL. A [evidência de 31/12](evidencias/mel-11-2026-12-31.json) registra os tokens retornados pelo Qwen para os dois formatos.
- Demonstrar que os campos necessários aos aceites permanecem disponíveis em cada formato candidato. Usar os resultados para decidir quais formatos oferecer por modelo.

[Diagrama do fluxo proposto](fluxo-de-execucao.md#proposta-de-decomposição-e-protocolo-compacto)

<a id="mel-12"></a>

## MEL-12 · Exibir as alterações feitas na migração da configuração

**Implementada em `1.64.0`**. A CLI compara o YAML antes e depois da gravação para conferir os padrões efetivos. Os 29 testes do instalador incluem repetição, falha de gravação e proteção de valores personalizados.

**Dependências e referências.** Usa o migrador de YAML existente. Pode alimentar o diagnóstico de atualização da MEL-03.8.

A migração poderá reutilizar a prévia por arquivo da MEL-20.05. A configuração guiada funciona independentemente da migração.

**Objetivo.** Ao migrar o YAML de um projeto após atualizar a CLI, mostrar ao usuário exatamente o que mudou na configuração.

- Em `evoharness init --migrate-config`, comparar as configurações anterior e efetivamente gravada. Exibir o caminho do YAML e listar as chaves adicionadas, alteradas e removidas. Quando for seguro mostrar os valores, apresentar o valor adicionado ou o par anterior e atual.
- A migração atual acrescenta chaves ausentes e preserva configurações existentes. Nesse caso, informar as chaves adicionadas e deixar explícito que nenhuma foi alterada ou removida. Se nada mudar, informar que a configuração já está atualizada.
- Preservar valores personalizados e comentários conforme o contrato da migração. Omitir valores sensíveis do resumo.

**Critérios de conclusão**

- Uma migração que acrescente `locale` e `max_envelope_text_chars` mostra as duas chaves e os padrões aplicados. O resumo confirma a ausência de alterações e remoções.
- Rodar novamente sobre o mesmo YAML informa que não houve mudanças. Se a gravação falhar, a saída relata a falha, sem apresentar mudanças como concluídas.
- Um teste compara o resumo com o YAML salvo e confirma que valores sensíveis ficam ocultos.

<a id="mel-13"></a>

## MEL-13 · Atingir 100% de cobertura de código e dos fluxos da CLI Python

**Dependências e referências.** CLI Python validada em 28/12/2026. [Resultado da cobertura](cobertura-cli.md#resultado-da-mel-13-em-28122026).

**Implementada em 28/12/2026, versão `0.42.4`.** A etapa EST-03 confirmou 978 casos aprovados, 6.596 linhas e 2.846 decisões cobertas, sem lacunas nos 53 arquivos de produção. A [medição e o inventário](cobertura-cli.md#resultado-da-mel-13-em-28122026) vinculam 15 grupos de fluxos aos testes e às verificações observáveis. A matriz fixa passou nos nove casos. A rodada ocorreu no Windows e simulou dependências externas e caminhos específicos de outras plataformas.

Em 27/12/2026, a etapa EST-03 ampliou a cobertura de retomada, interrupção, seleção de candidatas e publicação. A [medição da versão `0.42.1`](cobertura-cli.md#medição-da-versão-0421) mantém a MEL-13 em andamento. A prioridade definida naquela rodada foi cobrir as decisões restantes de `_attempt_round` em `core/loop.py`, que controlam o aceite de cada tentativa.

**Objetivo.** Atingir 100% de cobertura de linhas, decisões e casos especificados para a CLI Python, incluindo `harness.py`, `core/` e `adapters/`.

**Medição inicial no Windows em 8 de dezembro de 2026**

| Componente | Linhas | Decisões | Suíte medida |
| --- | ---: | ---: | --- |
| CLI e núcleo Python | 87,20% (2.978/3.415) | 75,32% (1.062/1.410) | 168 testes pytest, sem os wrappers de aceite Desktop nem instrumentação dos subprocessos. |
| CLI e núcleo Python, com subprocessos | 88,23% (3.013/3.415) | 76,24% (1.075/1.410) | 177 testes aprovados em duas coletas combinadas. |

- Medir o código de produção Python, incluindo subprocessos Python iniciados durante os testes, e registrar resultados por plataforma. O alvo considera os caminhos alcançáveis nas plataformas aplicáveis.
- Mapear requisitos e comportamentos documentados a testes com asserções observáveis. Incluir casos simples, entradas inválidas, falhas do ambiente, retentativas, rollback, interrupção, recuperação e publicação, quando aplicáveis.
- Conferir que cada teste valida o comportamento que justifica sua inclusão. Registrar lacunas de código e de casos para orientar a próxima etapa.
- Para cada defeito novo da CLI ou do núcleo Python observado numa execução, adicionar à suíte Python do EvoHarness pelo menos um novo caso de regressão com evidência antes e depois da correção, conforme o guia de cobertura.

[Comandos e evidência por fluxo da CLI](cobertura-cli.md)

<a id="mel-14"></a>

## MEL-14 · Avaliar e adaptar mecanismos portáveis do ECC

**Dependências e referências.** MEL-01, MEL-02, MEL-04, MEL-09, MEL-10 e MEL-11.

O EvoHarness mantém a decisão de aprovação no orquestrador e reutiliza os runners nativos dos projetos. A tabela indica o que aproveitar do ECC e o que precisa de validação no Evo. [Repositório ECC](https://github.com/affaan-m/ECC)

| Mecanismo do ECC | Adaptação para o EvoHarness | Evidência esperada |
| --- | --- | --- |
| TDD e verificação por fases | O Evo limita o diagnóstico isolado a `tests/`, protege aceites de outros critérios e verifica asserções em scripts Python gerados. O modelo escreve os testes no runner nativo, usando os testes existentes como referência de convenção. O experimento com contratos JSON foi retirado. | Regressões cobriram violação de escopo e falso vermelho. A conclusão dos dois critérios pelo Qwen local usando testes nativos ainda precisa de validação. [Resultados do benchmark](benchmark-de-prompts.md#evidência-com-o-qwen-local) |
| Planos curtos e retomada de etapas | O Evo envia o critério e referências à especificação. Com `--investigate-acceptance`, registra a investigação em uma chamada separada e entrega as referências conferidas à criação do teste. O fluxo padrão envia trechos numerados de arquivos rastreados diretamente à criação do aceite. A investigação separada continua disponível para comparação. Respostas inválidas recebem uma nova tentativa com a referência rejeitada e reaproveitam o mesmo recorte. Usar MEL-04, MEL-09 e MEL-11 para a retomada. | Regressões cobrem o ciclo de falha e aprovação com o checklist original e o registro de uma dúvida real. Ainda falta validar o ciclo completo com o Qwen local no Bomber. |
| Hooks e perfis de qualidade | Expor eventos normalizados para início, validação, bloqueio e encerramento, com extensões opcionais nos adaptadores. Integrar dúvidas e segurança com MEL-07 e MEL-10. | Hooks com erro ou timeout deixam evidência e não conseguem aprovar a própria alteração. |
| Verificação externa, recibos e replay | Vincular contrato, revisão, árvore, comando e resultado ao diário. Reproduzir a decisão a partir do registro sem repetir ações com efeitos externos. Usar MEL-01 e MEL-02. | O replay rejeita evidência incompatível ou alterada e conserva a decisão em uma amostra válida. |
| Memória de sessões e aprendizado | Registrar o diagnóstico por etapa, destacar padrões recorrentes e propor regras a partir de evidências. Reusar apenas orientações revisadas, com origem e recorte de aplicação. Ver MEL-02 e MEL-04. | Uma orientação ajuda em rodada compatível e não vaza para outro projeto ou critério. |
| Controle de contexto e custo | Medir tokens quando disponíveis, preservar restrições durante recortes e comparar formatos ou modelos em cenários idênticos. O benchmark já mede tempo e chamadas. Ver MEL-01, MEL-04.1 e MEL-11. | A comparação mostra custo por tarefa aprovada, incluindo as falhas, com as mesmas entradas e aceites. |
| Seleção de modelo | Comparar modelos por etapa e testar escalonamento após bloqueio recorrente, mantendo o contrato e o aceite. | O escalonamento melhora aprovações ou custo no mesmo conjunto de cenários, com registro do modelo efetivo. |
| Adaptadores e diagnóstico da instalação | Reutilizar contratos comuns e testar capacidades dos adaptadores para CLI, configuração, cancelamento, escopo e telemetria. | Uma verificação local identifica o que o adaptador suporta e qual comportamento alternativo será usado. |
| Operação autônoma e qualidade por etapas | Reaproveitar a ideia de supervisão por estado, com limite de tentativas, parada, continuidade e gatilho de revisão. Introduzir execução concorrente apenas quando dependências e isolamento forem verificáveis. | Casos de interrupção, falha repetida, reinício e dependências produzem estados e ações reproduzíveis. |
| Segurança e proteção do ambiente | Usar evidência de escopo, filtragem de segredos e testes do executor para sustentar MEL-10. | O verificador distingue erro de ambiente, violação de escopo e reprovação funcional e preserva evidências redigidas. |

[TDD](https://github.com/affaan-m/ECC/blob/main/skills/tdd-workflow/SKILL.md) · [Verificação](https://github.com/affaan-m/ECC/blob/main/skills/verification-loop/SKILL.md) · [Contratos de avaliação](https://github.com/affaan-m/ECC/blob/main/docs/architecture/eval-harness-frameworks.md) · [Adaptadores](https://github.com/affaan-m/ECC/blob/main/docs/architecture/cross-harness.md) · [Operação, hooks e seleção de modelo](https://github.com/affaan-m/ECC/blob/main/CHANGELOG.md)

**Aplicado ao fluxo de aceite.** O Evo informa o comando do runner, pode interromper o agente durante uma alteração fora do escopo e confere o teste descoberto mesmo quando a resposta termina sem envelope legível. Regressões cobrem saída sem asserção, bloqueio explícito, escrita fora do escopo, cancelamento da sessão OpenCode e preservação da implementação parcial entre tentativas e reparo de testes que passavam ao simular a implementação ou gravar o resultado esperado de testes que chamavam uma operação ausente e de cenários com falha incondicional no final. [Fluxo e diagramas](fluxo-de-execucao.md#criação-e-diagnóstico-do-aceite)

**Critérios de conclusão**

- A medição reproduzível comprova 100% de cobertura de código de produção no escopo documentado, com os resultados de linhas e decisões identificados separadamente.
- Cada caso especificado tem pelo menos um teste rastreável e uma evidência de execução no ambiente aplicável.
- Os relatórios de código e de casos permitem identificar qual evidência falta quando algum dos critérios deixa de ser atendido.

<a id="mel-15"></a>

## MEL-15 · Orientar a recuperação de execuções na Web sem LLM

**Revisada em 30/12/2026.** A Web verifica a árvore do Git ao confirmar uma execução nova. O caso `test_dirty_checkout_blocks_start_before_spawn` comprova que uma alteração após a prévia bloqueia o início e preserva o arquivo. Sem etapa registrada, o histórico orienta conferir o projeto. Veja o [registro da ocorrência](historico-de-problemas.md#execução-web-no-projeto-incorreto).

**Implementada em 29/12/2026.** O painel consulta o último diário isolado do projeto e usa Git em modo de leitura. A simulação em `tests_web/test_recovery.py` confirmou os commits das tarefas T-001, T-002 e T-010, alterações locais no checklist, o critério aprovado e a cópia de T-011. Na fase `test_first` interrompida, a prévia de retomada foi recusada. Para uma execução parcial, o painel indicou que a CLI precisa confirmar a retomada e deixou de sugerir o registro do checklist. Depois de um commit manual, identificou a mudança de base. O diagnóstico não faz commits nem descarta arquivos.

**Dependências e referências.** MEL-03.4 para acompanhamento. Usar estados e capacidades da CLI instalada, além da evidência local do Git e do diário.

Ao reabrir uma execução interrompida ou parcial, a Web deve explicar o que já entrou no Git, o que segue na worktree da tarefa e o que impede a próxima ação. O backend deve produzir o diagnóstico local sem uma LLM, com regras determinísticas sobre o diário local, a versão da CLI e o estado do Git.

- Mostrar a fase interrompida, o último critério aprovado, a causa registrada e os commits integrados. Exibir separadamente os checkboxes atualizados no checkout principal e os arquivos preservados na worktree da tarefa.
- Indicar se a CLI instalada permite retomar a execução atual. Se a retomada estiver indisponível, explicar por quê, oferecer acesso à worktree preservada e orientar o início de uma nova rodada limitada à tarefa pendente.
- Se somente o checklist das tarefas aprovadas estiver sem commit, mostrar o diff e orientar o registro dessas marcações antes de iniciar um novo lote. Conferir a base e o checklist antes de sugerir um commit, pois a mudança de `HEAD` pode impedir uma retomada válida.
- Preservar alterações locais. Qualquer commit ou descarte exige uma ação explícita do usuário.

**Critério de conclusão.** Um teste da Web reproduz o caso observado na 0.17.1. T-001, T-002 e T-010 têm commits integrados e checkboxes locais. T-011 está em `interrupted` durante `test_first`, com alterações preservadas. Sem acesso a um LLM, a Web explica por que `--resume` está indisponível, mostra a evidência e orienta uma nova execução sem perder trabalho. Outro caso cobre uma retomada válida antes de qualquer commit manual no checklist.


<a id="mel-16"></a>

## MEL-16 · Revalidar candidatas entre execuções isoladas

**Dependências e referências.** Evidência local da tarefa e do Git.

Uma execução nova podia repetir o planejamento e perder o benefício do trabalho já produzido. A versão `0.20.0` [revalida a candidata](fluxo-de-execucao.md#reaproveitamento-entre-execuções) antes de chamar o agente. A suíte `tests/test_candidate_reuse.py` cobre conclusão sem chamadas, correção parcial, avanço de critério e rejeição de candidatas incompatíveis. A MEL-19 poderá usar essa origem para comparar estratégias de recuperação.

<a id="mel-17"></a>

## MEL-17 · Avaliar decomposição semântica pelo agente

**Dependências e referências.** Comparar com a divisão atual por trechos.

Experimentar permitir que o agente formule unidades menores com objetivos observáveis e dependências, além de agrupar trechos numerados. Exigir vínculo com os critérios originais e rejeitar omissões ou requisitos inventados. Comparar chamadas, tokens e tarefas aprovadas na mesma base antes de decidir. A [MEL-22](#mel-22) trata a validade do formato antes de avaliar a qualidade da divisão.

<a id="mel-18"></a>

## MEL-18 · Avaliar validação por tipo de tarefa

**Parcial em `1.73.0`**. O adaptador valida presença de chaves de primeiro nível com um controle positivo e remoções individuais. Em três cenários de integração simulada, aprovou o consumidor correto e rejeitou a verificação parcial e a resposta constante. Nenhuma decisão incorreta nesses três casos. Passaram 194 testes selecionados da CLI. Avaliar outros formatos e integrações e medir decisões incorretas com o modelo local.

**Dependências e referências.** Preservar aceites obrigatórios.

A integração futura com a [MEL-21](#mel-21) usará as capacidades declaradas pelo adaptador para selecionar evidências. Os controles atuais continuam independentes dessa entrega.

A versão `0.21.0` acrescenta [controles para entradas textuais](fluxo-de-execucao.md#aceite-de-entradas-textuais-existentes) de configuração e documentação. A T004 mostrou que pedir para ignorar configurações estáticas podia excluir o próprio objeto da tarefa. O prompt agora distingue o artefato solicitado e a interface de integração. Os casos de `tests/test_declarative_acceptance.py` verificam a decisão por meio da CLI e do Git. Ainda faltam controles específicos para integrações, formatos estruturados e medição de falsos resultados com modelos locais.

Avaliar como selecionar evidências adequadas para configuração, documentação, integração e comportamento executável. Preservar os critérios explícitos, usar os adaptadores e bloquear quando a evidência for insuficiente. Medir aprovações indevidas e bloqueios incorretos com casos conhecidos de cada tipo.

<a id="mel-19"></a>

## MEL-19 · Avaliar recuperação progressiva de falhas repetidas

**31/12/2026 · Implementada.** Acrescente `--progressive-recovery` a `evoharness run` para orientar o agente em falhas recorrentes da implementação. O padrão mantém as retentativas atuais. A opção destaca a falha, restringe o foco e pede outro plano dentro do orçamento existente. `test_progressive_recovery_uses_only_matching_failures` verificou a sequência e a troca de falha.

**Decisão.** Mantenha a opção desativada por padrão. Na [comparação com Qwen](plano-de-validacao-modelos-locais.md#mel-19--recuperação-progressiva), os dois modos recuperaram todas as tarefas após falhas controladas. A orientação progressiva aumentou o consumo por recuperação nas duas integrações. Os testes de `tests/test_progress_recovery.py` verificaram a preservação do progresso aprovado da [MEL-16](#mel-16). A [MEL-22](#mel-22) interrompe ciclos confirmados apenas no planejamento.

<a id="mel-22"></a>

## MEL-22 · Recuperar planos inválidos e interromper ciclos sem progresso

A [MEL-28](#mel-28) trata a repetição de erros do runner na etapa de criação do teste.

**Dependências e referências.** Evidência da T009. Integrações posteriores com MEL-17 e MEL-19.

**Prioridade P1.** Evitar que uma tarefa consuma o orçamento inteiro sem sair de `planning`. Na [T009 do Bomber](historico-de-problemas.md#t009-no-bomber-em-24122026), 150 chamadas alternaram entre dois diagnósticos por cerca de 4 horas e 8 minutos. A causa exata da execução original permanece em aberto. A versão `0.37.0` registra a estrutura rejeitada, reúne erros recentes no pedido de reparo e detecta ciclos por conteúdo. Consulte o [guia de recuperação](fluxo-de-execucao.md#recuperação-de-planos-inválidos).

O escopo é a rejeição de formato do plano, registrada como `planning_format`. Preservar a validação dos critérios, o modo somente leitura e os limites de `max_retries`. Uma falha de ambiente, uma violação de escopo e uma resposta inválida exigem diagnósticos distintos. A regra não altera as retentativas de escrita de testes ou implementação. A MEL-17 e a MEL-19 são integrações posteriores, sem dependência para iniciar.

| Ordem | Depende de | Resultado observável e critério de aceite | Decisão e evidência |
| --- | --- | --- | --- |
| MEL-22.1 | Nenhuma | Reproduzir a sequência em uma tarefa mínima com agente simulado. Alternar um `kind` inválido e um plano com estrutura inválida. Conferir a ordem das chamadas, o estado final, a árvore Git e o checkbox pendente. | Concluída em 24/12/2026. Na versão `0.36.0`, a simulação reproduziu 75 pares de erros. A CLI confirmou quatro rejeições, árvore intacta e tarefa pendente em `tests/test_planning_recovery.py`. |
| MEL-22.2 | MEL-22.1 | Registrar por tentativa o motivo, o campo rejeitado e uma amostra limitada da resposta após remover segredos. Conferir diário e relatório com JSON inválido, respostas longas e credenciais fictícias. Verificar que nenhum segredo aparece e que registros antigos continuam legíveis. | Concluída em 24/12/2026. Três casos falharam antes da mudança. Depois passaram 46 testes de planejamento, decomposição e telemetria. A amostra estrutural tem até 384 caracteres. |
| MEL-22.3 | MEL-22.2 | Mostrar exemplos completos de plano indivisível e dividido, incluindo `deliveries` e os valores válidos de `kind`. No reparo, indicar os erros recentes sem perder as restrições originais. Verificar que os exemplos passam pelo validador e que omissões, campos indevidos e referências inventadas continuam rejeitados. | Concluída em 24/12/2026. Três testes reproduziram lacunas no prompt e na leitura do plano externo. Passaram 47 casos, incluindo planos anteriores e o reparo com dois erros distintos. |
| MEL-22.4 | MEL-22.2 e MEL-22.3 | Detectar repetição sem progresso na mesma tarefa e fase. Testar repetição simples, alternância, recuperação com plano válido e mudança real de evidência. Respeitar orçamentos menores e demonstrar que duas falhas seguidas de sucesso não causam bloqueio prematuro. | Concluída em 24/12/2026. Comparamos dois, três e quatro ciclos. Três preservam a recuperação após duas rejeições e bloqueiam a alternância idêntica na sexta chamada. Seis regressões falharam antes da correção e passaram depois. |
| MEL-22.5 | MEL-22.4 | Executar a regressão da CLI e comparar com a T009 em cópia isolada da mesma base. Registrar modelo, chamadas, duração, motivo de parada e fases. Verificar que uma saída inválida nunca libera a implementação e que o projeto original permanece intacto. | Concluída em 24/12/2026. Passaram 578 testes da CLI. Os dois [ensaios reais](plano-de-validacao-modelos-locais.md#mel-22-no-bomber) obtiveram o mesmo plano válido em duas chamadas cada. O Bomber original permaneceu intacto. |
| MEL-22.6 | MEL-22.5 | Destacar pares de trecho e nome após erro em `deliveries[i].name`. Preservar a validação, os diagnósticos e o orçamento de contexto. | Implementada em 24/12/2026 na versão `0.37.1`. Com os 21 trechos do [diário da T009](historico-de-problemas.md#t009-no-bomber-em-24122026), o reparo indicou os quatro símbolos e o plano passou na segunda chamada simulada. Passaram os 580 testes da CLI em cinco grupos. O ensaio simulado também passou com a instalação local `0.37.1`. A recuperação com o modelo real permanece por verificar. |

**Conclusão em 24/12/2026.** Com orçamento de 150 chamadas, a CLI instalada bloqueou o ciclo simulado na sexta chamada com `PLANNING_CYCLE`. No cenário recuperável, duas rejeições e um plano válido levaram à criação do teste e depois à implementação. Os dois ensaios reais recuperaram o planejamento da T009. A aprovação do produto permanece condicionada aos testes de aceite e à regressão. Consulte a [evidência de validação](cobertura-cli.md#mel-22).

<a id="mel-23"></a>

## MEL-23 · Investigar falhas repetidas no teste de aceite

**Correção na CLI `1.1.0`.** Na [T014](historico-de-problemas.md#t014-tap), o corte de linhas impediu a contagem da recorrência. O EvoHarness passou a guardar os nomes dos cenários antes do corte. O teste `test_long_report_keeps_failure_identity_before_truncation` falhou antes da mudança e passou depois. Variações na duração preservam o nome e uma falha diferente produz outro nome.

A [MEL-28](#mel-28) trata a repetição de erros do runner na etapa de criação do teste.

A [MEL-27](#mel-27) reutiliza a revisão do teste quando o resultado depende dos finais de linha.

**Dependências e referências.** T009 e auditoria da interrupção.

**MEL-23 · P1 implementada em `0.42.2`.** Após a revalidação do teste reutilizado, a terceira falha dos mesmos casos pode acionar a investigação existente. Os dois casos de `test_reused_acceptance_investigates_third_failure` cobrem tarefa simples e critério explícito. O [histórico da T011](historico-de-problemas.md#recorrência-da-mel-23-na-t011-em-27122026) registra a reprodução. A política de progresso e os limites de tentativas permanecem iguais.

A correção de retomada da versão `0.42.1` preserva os títulos e repete a revisão sobre o teste original. A [regressão da T011](historico-de-problemas.md#recorrência-da-mel-23-na-t011-em-27122026) confirmou a recuperação e a recusa de uma segunda renomeação.

A versão `0.38.0` limita o retrabalho após a terceira falha igual em um teste novo elegível. A [T009](historico-de-problemas.md#25122026--teste-da-t009-ignora-identificador-com-acento) acumulou 15 falhas de aceite. Consulte o [fluxo e suas condições](fluxo-de-execucao.md#revisão-do-teste-de-aceite).

| Ordem | Dependência | Decisão e evidência de aceite |
|---|---|---|
| MEL-23.1 | Nenhuma | Corrigir a auditoria. `test_interrupted_audit_never_reports_clean` reproduziu a recomendação incorreta e confirmou a contagem de interrupções. |
| MEL-23.2 | Contador de ocorrências existente | Investigar com o planejador configurado. Em `tests/test_acceptance_recovery.py`, os casos `reader`, `uncertain`, `scope` e `product` cobrem revisão, rejeição de citações, restauração e encerramento do ciclo. |
| MEL-23.3 | MEL-23.2 | Preservar os cenários TAP e revalidar. O caso `removed` reproduziu a aprovação indevida ao excluir um cenário e confirmou o bloqueio após a correção. A T009 passou pelos 30 testes de aceite e pelos 123 testes da suíte com os arquivos corrigidos reaplicados em etapas separadas. |

Em 25/12/2026, passaram os 584 testes coletados no início da regressão da CLI. A execução final de `tests/test_acceptance_recovery.py` e `tests/test_tap_acceptance.py` aprovou 40 casos, incluindo os dez adicionados durante a regressão. Os totais têm casos em comum. Fora do repositório, `evoharness --version` confirmou `0.38.0` e `evoharness audit` confirmou a aprovação da T009. A chamada direta ao Qwen local identificou o erro de leitura e forneceu citações verificadas pelo núcleo. Consulte os [ensaios da T009](historico-de-problemas.md#25122026--teste-da-t009-ignora-identificador-com-acento).

<a id="mel-24"></a>

## MEL-24 · Verificar a eficácia do aceite e barrar temporários

**Dependências e referências.** Revisão da MEL-23 e validação isolada no Bomber.

**MEL-24.4 · P0 implementada em `0.42.3` após a MEL-24.2.** A [T011](historico-de-problemas.md#recorrência-da-mel-23-na-t011-em-27122026) demonstrou que um campo obrigatório sem mutação podia desaparecer da verificação. O adaptador agora informa essa lacuna e o núcleo impede a aprovação. Em `tests/test_mutation_controls.py`, o caso `wrong_key` reproduziu a publicação indevida e confirmou o bloqueio. Em cópia do commit `ea46581`, a grafia divergente bloqueou o aceite e a grafia corrigida permitiu verificar os 11 campos.

O EvoHarness `0.39.0` bloqueia a publicação quando um teste passa mesmo sem um campo exigido que o adaptador consegue remover. A prioridade é P0 porque o [aceite da T009](historico-de-problemas.md#25122026--teste-da-t009-ignora-identificador-com-acento) deixou passar 10 das 18 remoções e a entrega incluiu três arquivos extras. Os [controles da candidata isolada](fluxo-de-execucao.md#controles-da-candidata-isolada) descrevem os limites da detecção.

| Ordem | Dependência | Resultado e validação |
|---|---|---|
| MEL-24.1 | Nenhuma | O diff rejeita temporários novos não solicitados antes do aceite e da publicação. Os cenários `sidecars` e `product_tmp` impedem o commit, e o teste de caminhos preserva arquivos existentes e pedidos explícitos. |
| MEL-24.2 | Cópias Git de validação | O adaptador TypeScript fornece remoções individuais. O núcleo distingue falha funcional, erro de execução e aceite fraco. Os testes incluem acento, comentários, estrutura aninhada e preservação da codificação. |
| MEL-24.3 | MEL-24.2 e MEL-23 | O QA revisa apenas o teste elegível. O cenário `weak` impede publicação quando a revisão continua fraca. O cenário `repair` e a cópia isolada da T009 confirmaram a revalidação sem outra implementação. O teste revisado da T009 detectou 18 de 18 remoções. |

Em 26/12/2026, os quatro grupos da regressão da CLI aprovaram os 602 casos coletados. A rodada final de `tests/test_mutation_controls.py` e `tests/test_telemetry.py` aprovou 14 casos, incluindo dois novos, totalizando 604 casos distintos. O adaptador de exemplo preservou a aprovação do primeiro critério ao detectar uma falha de sensibilidade no segundo. Após reinstalar o pacote, confirmei `evoharness 0.39.0`, comparei seis módulos instalados com os arquivos do repositório e executei `evoharness audit` na cópia da T009.

<a id="mel-25"></a>
## MEL-25 · Preservar o progresso entre tentativas

A [MEL-31](#mel-31) recupera arquivos preservados que o agente omitiu da lista acumulada.

**Dependências e referências.** MEL-04.3, MEL-09 e MEL-23

### Revisão anterior à mudança de 26/12/2026

O objetivo é entregar a tarefa com evidência de todos os critérios, preservar avanços verificáveis e reduzir repetição. A revisão considera a CLI em `0.40.0`, os testes relacionados e a execução `20261226T123905643238Z-ed5f400f42674e0784c41404f93c850d`. Os itens propostos continuam pendentes. A revisão não mede a cobertura da MEL-13 nem o Desktop.

| Itens | Conferência e limite observado |
| --- | --- |
| MEL-04 e MEL-04.3 | `core/retry_memory.py` limita a memória à etapa e ao contexto válido. A tentativa 36 recebeu 35 e 34, mas a observação da 35 perdeu o erro da suíte. |
| MEL-06, MEL-09 e MEL-11 | `tests/test_source.py`, `test_isolated.py` e `test_decomposition.py` verificam fonte, etapas e critérios. O reparo podia substituir uma implementação com aceite aprovado por outra reprovada. |
| MEL-14, MEL-18 e MEL-21 | Os contratos, leitores e adaptadores têm verificações em `test_contract_validation.py` e `test_mel21_*.py`. A identificação de falhas de aceite não resolvia a repetição de erros de compilação na suíte. |
| MEL-16 | `core/candidates.py` e `test_candidate_reuse.py` tratam de execuções anteriores. A T010 desativou esse recurso. O retrocesso ocorreu na mesma execução. |
| MEL-20 e MEL-22 | `test_profiles.py` e `test_planning_recovery.py` cobrem papéis e planos inválidos. O plano da T010 passou na terceira tentativa. |
| MEL-23 e MEL-24 | A investigação ocorreu na 20ª tentativa. A repetição na 36ª encerrou a etapa com a versão pior. Na cópia corrigida, 9 de 12 mutações sobreviveram. Bloquear o aceite fraco continua necessário. |

A evidência demonstra regressão entre candidatas. Sem uma comparação controlada entre versões com o mesmo modelo, não é possível atribuir ao uso de memória uma piora no tempo ou na taxa de sucesso.

### Ordem de entrega

| Tarefa | Prioridade e dependência | Resultado exigido e teste |
| --- | --- | --- |
| MEL-25.1 | P0 · nenhuma | Registrar o diagnóstico específico e mascarado em `test_suite_memory`. Passou na versão `0.41.0`. |
| MEL-25.2 | P0 · nenhuma | Detectar a perda de aceite e preservar a árvore anterior em `test_restore_verified_progress`. Passou na versão `0.41.0`. |
| MEL-25.3 | P0 · 25.2 | Retomar a correção sobre a árvore recuperada e exigir nova validação em `test_retry_after_regression`. Passou na versão `0.41.0`. |
| MEL-25.4 | P1 · 25.1 | Agrupar o mesmo erro em árvores distintas e separar causas diferentes em `test_suite_cycle_across_trees`. Passou na versão `0.41.0`. |
| MEL-25.5 | P1 · 25.3 | Informar diferenças de declaração sem liberar alterações indevidas em `test_scope_feedback_after_rollback`. Passou na versão `0.41.0`. |

### Evidência da MEL-25

Os seis casos iniciais de `tests/test_progress_recovery.py` falharam antes da mudança. Depois passaram também as verificações de critérios independentes, `fast_check` e retomada pelo diário. O teste guiado verificou o checkpoint e a publicação somente após a correção. A variante `reviewed` simula a origem da evidência no diário e o cenário `reader` confere a marca gerada pelo fluxo de revisão do QA.

Ao comparar as evidências gravadas da T010 em ordem, o EvoHarness detectou perda de aceite nas tentativas 7, 12, 19 e 36. Para a 36ª selecionou a 35ª. As nove falhas de suíte formaram grupos de uma, três e cinco ocorrências. Com os dados das tentativas 35 e 34 e espaço disponível, a reconstrução do bloco de memória passou de 617 para 805 caracteres e incluiu `TS2308` com o símbolo `ChargeVariant`. O custo adicional pode deixar menos espaço para registros anteriores. O limite da memória continua em 2.400 caracteres e o contexto obrigatório tem prioridade.

A simulação utiliza as decisões históricas do agente. A redução de tentativas, tempo e divergências depende de uma nova comparação controlada. Veja o [registro da ocorrência](historico-de-problemas.md#recorrência-na-t010-em-26122026) e o [fluxo de recuperação](fluxo-de-execucao.md#recuperação-de-progresso).

A suíte de referência passou em 615 casos antes da implementação. A regressão seguinte passou em 624 casos. O novo cenário de revisão pelo QA elevou a coleta a 625 casos distintos. Na conferência final, passaram os 26 casos focados em recuperação, retomada e memória e os 21 de referências da documentação. As contagens dos recortes se sobrepõem à suíte.

<a id="mel-26"></a>
## MEL-26 · Validar o checkout e explicar o tempo do aceite

A [MEL-27](#mel-27) orienta a escrita de testes portáteis e permite revisar divergências reproduzíveis antes da integração.

**Dependências e referências.** MEL-25

A T010 de 27/12/2026 passou no isolamento e falhou após a integração. O Git converteu as quebras de linha. A memória descartou o diagnóstico de uma edição própria. O relatório não separava a espera pelo agente do tempo de validação.

| Ordem | Prioridade e dependência | Resultado verificável |
| --- | --- | --- |
| MEL-26.1 | P0 · nenhuma | Testar a representação do Git antes de integrar. Bloquear o aceite sensível a CRLF e aceitar o portátil. Validação aprovada em `test_checkout_validation[fragile]` e `test_checkout_validation[portable]`. |
| MEL-26.2 | P0 · 26.1 | Comparar os arquivos integrados com os validados e impedir a conclusão e a retomada indevida se divergirem. Validação aprovada em `test_checkout_validation[diverged]`. |
| MEL-26.3 | P1 · nenhuma | Manter a observação da própria edição validada e descartá-la após mudança externa. Validação aprovada em `test_memory_after_own_edit`. |
| MEL-26.4 | P1 · nenhuma | Separar tempo total, agente e validação de `test_first` na auditoria local. Validação aprovada em `test_authoring_time`. |

Os cinco casos de `tests/test_checkout_validation.py` falharam na versão anterior. A regressão da CLI passou em 630 casos. A conferência final de recuperação, integração, memória, auditoria e referências passou em 48 casos. O teste de retomada também comprovou que o diário só recupera o resultado aprovado após a conferência dos bytes. No Bomber, a correção do teste em `daf4437` passou com LF e CRLF e detectou a retirada de um membro da união. O relatório da execução real atribui 1.260,339 dos 1.262,647 segundos da escrita do teste à chamada do agente. A causa interna dessa espera permanece desconhecida. Veja a [ocorrência da T010](historico-de-problemas.md#27122026--t010-aprovada-na-execução-isolada-falha-no-checkout-com-crlf).


<a id="mel-27"></a>

## MEL-27 · Prevenir testes sensíveis aos finais de linha

**P1 · Implementada na CLI `1.1.0`.** Nas [tarefas T010 e T012](historico-de-problemas.md#27122026--t010-aprovada-na-execução-isolada-falha-no-checkout-com-crlf), os testes gerados dependeram de quebras de linha LF. A [MEL-26](#mel-26) protege o checkout. A [recuperação por finais de linha](fluxo-de-execucao.md#finais-de-linha-no-teste-de-aceite) permite corrigir um teste elegível sem repetir a implementação.

1. `MEL-27.1` depende da `MEL-26`. O agente recebe orientação sobre LF e CRLF na escrita e na revisão de testes. O caso `test_portability_guidance_only_for_tests` falhou antes da mudança e passou depois.
2. `MEL-27.2` depende da `MEL-27.1`. O EvoHarness compara o mesmo comando em cópias independentes. Em 29/12/2026, cópias dos arquivos da T012 reproduziram `LF=0` e `CRLF=1`. Os casos `test_ambiguous_checkout_is_not_reviewed` e `test_unconfirmed_conversion` verificam que diferenças ambíguas e resultados instáveis não autorizam a revisão.
3. `MEL-27.3` depende da `MEL-27.2` e da [MEL-23](#mel-23). O caso `test_checkout_review[repair]` bloqueava no checkout antes da mudança. Agora passa com uma chamada de implementação e revisão na base original. Os casos `explicit`, `budget` e `weaken` impedem a integração quando o contrato exige LF, falta saldo ou o teste perde a falha funcional.

Os casos estão em [tests/test_line_endings.py](../tests/test_line_endings.py). A reprodução da T012 validou o diagnóstico em cópias. A tarefa foi posteriormente [recuperada na execução de 29/12](historico-de-problemas.md#29122026--agente-de-testes-tenta-remover-a-worktree-na-t012).

**Validação da CLI em 29/12/2026.** Passaram 989 casos em seis grupos e dois casos complementares de checkout incompleto e perda de cenário por formato. A medição combinada cobriu 6.668 de 6.668 linhas e 2.876 de 2.876 decisões em `harness.py`, `core/` e `adapters/`. Os 19 testes de referências passaram após a atualização do guia e do diagrama.

<a id="mel-28"></a>

## MEL-28 · Recuperar erros repetidos na criação do teste

A [MEL-33](#mel-33) propõe observar o progresso durante uma chamada.

**P1 · Implementada na CLI `1.1.0`.** A [T012](historico-de-problemas.md#29122026--agente-de-testes-tenta-remover-a-worktree-na-t012) repetiu o mesmo erro de carregamento. O contador ficou em um porque os caminhos temporários e as durações mudaram. O EvoHarness agora usa a repetição para [orientar a próxima tentativa](fluxo-de-execucao.md#recuperação-de-erros-na-criação-do-teste). A [MEL-22](#mel-22) continua responsável pelo planejamento e a [MEL-23](#mel-23) pela investigação durante a implementação.

1. `MEL-28.1` não tem pré-requisito externo. A comparação ignora o identificador da cópia temporária, o horário no início da linha e a duração TAP. A evidência original permanece no diário. As saídas reais das chamadas 4 e 5 da T012 produziram a mesma chave, inclusive nos caminhos do Windows com barras duplicadas.
2. `MEL-28.2` depende da `MEL-28.1`. O agente recebe as linhas apontadas pelo runner e instruções para corrigir a preparação do teste. O caso `test_repair_context_reads_only_reported_test_lines` restringe os trechos aos testes envolvidos.
3. `MEL-28.3` depende da `MEL-28.2`. A terceira ocorrência inicia outra estratégia com o saldo existente. A quarta acrescenta a busca de referências. A contagem recomeça quando o erro muda. Em [tests/test_test_first_recovery.py](../tests/test_test_first_recovery.py), a contagem inicial era `1, 1, 1, 1`. A regressão exige `1, 1, 2, 3`, falha funcional comprovada antes da implementação e publicação da tarefa aprovada.

**Validação em 29/12/2026.** Os dois cenários de recuperação concluíram a tarefa com um agente simulado, inclusive após a quarta ocorrência com um trecho de referência. Os 995 testes da CLI passaram. A medição cobriu 6.704 linhas e 2.892 decisões, sem lacunas. Os 19 testes de referências passaram após a atualização do diagrama. A T012 real foi usada para conferir o diagnóstico, sem executar o agente.

**Correção de 29/12/2026.** A normalização também reconhece caminhos temporários que apontam diretamente para `src`. O teste `test_execution_error_outside_checkout` falhou antes da correção e passou depois. A comparação preserva os nomes de arquivos diferentes. O horário agora aparece nas [mensagens de execução](fluxo-de-execucao.md#horário-no-terminal) para correlacionar as fases demoradas com os registros do agente. Os testes `test_terminal_run_time` e `test_terminal_multiline_and_heartbeat` verificam o formato, a continuidade e a ausência de duplicação.

**Validação final em 29/12/2026.** A CLI passou nos 998 casos da suíte Python com cobertura de 6.717 de 6.717 linhas e 2.894 de 2.894 decisões. As quatro saídas das tentativas 7 a 10 da T012 passaram a produzir uma única chave de comparação. A [recuperação da T012](historico-de-problemas.md#29122026--agente-de-testes-tenta-remover-a-worktree-na-t012) confirmou a impressão dos horários na execução completa.

<a id="mel-31"></a>

## MEL-31 · Recuperar omissões na declaração de arquivos

**P0 · Implementada na CLI `1.1.0`, primeira entrega após a MEL-28.** Na [T013](historico-de-problemas.md#29122026--t013-aprovada-após-repetição-de-erros-de-escopo-e-teste-restritivo), três respostas omitiram `index.ts` apesar de o arquivo permanecer idêntico à candidata anterior.

1. `MEL-31.1` usa a candidata preservada da [MEL-25](#mel-25) ou o escopo explícito. O caso `test_isolated_implementation_retries_from_valid_partial_diff[omitted]` falhou antes da mudança e passou depois. A tarefa simulada foi integrada na segunda tentativa.
2. `MEL-31.2` depende da etapa anterior. O diário guarda `reconciled_paths` e o runner ainda decide o aceite. Os seis casos de recuperação passaram, inclusive com arquivo excedente e violação de escopo. [Limites](fluxo-de-execucao.md#arquivos-omitidos-na-implementação).

<a id="mel-30"></a>

## MEL-30 · Filtrar as ferramentas disponíveis ao agente

**P1 · Implementada na CLI `1.1.0`, segunda entrega.** As seis recusas de remoção de worktree na T013 mostraram que uma ferramenta proibida ainda estava visível.

1. `MEL-30.1` depende dos perfis da [MEL-20](#mel-20). O adaptador aplica uma lista de ferramentas por papel somente no servidor privado compatível. O teste com Node verificou a remoção de ferramentas desconhecidas, a preservação de configurações externas e a limpeza.
2. `MEL-30.2` depende do filtro. O ensaio local com `opencode debug agents --standalone` no OpenCode `2.5.1` confirmou três ferramentas de leitura no planejador e seis nos perfis de escrita. Nenhum catálogo continha `opencode_worktree_remove`. [Condições de uso](fluxo-de-execucao.md#ferramentas-do-opencode).

<a id="mel-29"></a>

## MEL-29 · Separar idiomas por finalidade

**P1 · Implementada na CLI `1.1.0`, terceira entrega.** A primeira resposta da T013 usou uma descrição como nome de símbolo. A relação causal com o idioma permanece incerta.

1. `MEL-29.1` reutiliza o assistente da [MEL-20](#mel-20). O contrato de [configuração de idiomas](fluxo-de-execucao.md#idiomas-do-projeto) usa perguntas, prévia e revisão antes da gravação. O teste `test_language_wizard_round_trip` preservou o comando personalizado e o comentário sem exibir o segredo.
2. `MEL-29.2` depende das respostas validadas. O teste `test_language_policy_preserves_symbols` conferiu os prompts de planejamento, escrita de testes e implementação e a recusa de valores inválidos. A orientação não garante o idioma do raciocínio interno do modelo.

**Validação conjunta de 29/12/2026.** As melhorias `MEL-31`, `MEL-30` e `MEL-29` passaram nos 1.010 casos da CLI. A cobertura alcançou 6.819 de 6.819 linhas e 2.932 de 2.932 decisões. A prévia no Bomber mostrou `pt-BR`, `en`, `pt-BR` e `project`, sem gravar o YAML. A T014 já estava em execução com a versão anterior.

<a id="mel-32"></a>

## MEL-32 · Verificar a estrutura exigida pelo contrato

Na T014 o teste 10 rejeitou `ItemNoChao[]` pelo nome. A revisão recuperou um dos quatro testes. Na árvore `688694c`, renomear apenas o tipo auxiliar `MorteSubitaEspiral` para `MorteSubita` em uma cópia elevou o resultado de 33 para 34 aprovações. O teste 14 impôs um nome ausente do contrato. A T015 continua pendente.

**P1 · Implementada na CLI `1.1.0` após a MEL-31.** A [ocorrência da T014](historico-de-problemas.md#t014-tap) e uma tarefa isolada permitiram validar a mudança sem antecipar a T015.

1. `MEL-32.1` orienta o QA e a investigação a separar nomes obrigatórios de nomes livres. O adaptador pode fornecer uma cópia equivalente. O teste de aceite gerado deve continuar passando nessa cópia.
2. `MEL-32.2` usa a mesma infraestrutura para retirar um campo interno de forma independente. A ausência deve reprovar o teste. Em `tests/test_mutation_controls.py`, os controles falharam antes da implementação e passaram depois. O caso `alias` percorreu criação do teste, implementação, revisão do teste e revalidação com o produto preservado.

Consulte o [escopo dos controles](fluxo-de-execucao.md#sensibilidade-do-teste-de-aceite). Nomes exportados podem ter consumidores externos. O adaptador preserva esses nomes e a investigação usa a evidência do contrato.

<a id="mel-33"></a>

## MEL-33 · Observar progresso durante uma chamada

**P1 · Implementada na CLI `1.1.0` após a MEL-32.** As tentativas 20 a 25 da T014 mantiveram a mesma árvore. Alterações no código e avanço nos testes continuam sendo evidências independentes.

1. `MEL-33.1` compara eventos concluídos de uma chamada. A leitura local de 30 sessões da T014 encontrou 195 consultas e 18 edições. Nenhuma sessão atingiu o limiar de repetição idêntica. A T015 permanece pendente. O histórico da T012 mostrou 47 consultas em três chamadas sem edição.
2. `MEL-33.2` usa essas observações para orientar somente a tentativa seguinte da mesma tarefa e fase. O aviso não cancela o processo. Em `tests/test_tool_activity.py`, as simulações distinguiram consultas diferentes, pedidos repetidos, edição posterior e fonte indisponível. Em `tests/test_progress_recovery.py`, a orientação apareceu apenas na segunda das três chamadas e a tarefa passou.

Consulte os [limiares e a telemetria](fluxo-de-execucao.md#atividade-durante-a-chamada).

**Validação conjunta de 29/12/2026.** A suíte passou nos 1.027 casos da rodada completa. O caso adicional sobre a prioridade do observador personalizado passou junto com os outros nove testes de atividade. A cobertura combinada atingiu 6.925 de 6.925 linhas e 2.980 de 2.980 decisões. Os 55 arquivos Python instalados coincidiram com o repositório. O comando `evoharness --version` confirmou `1.1.0`.

<a id="mel-34"></a>

## MEL-34 · Entender comandos, logs e recuperação na Web

A [MEL-45](#mel-45) vincula cada comando registrado ao resultado e permite comparação entre tentativas.

A [MEL-39](#mel-39) prevê melhorar a apresentação desses recursos no celular.

**P1 · Implementada em 30/12/2026.** O usuário relatou dificuldade para entender o comando montado pela Web, o andamento e a correção esperada. A entrega depende da prévia da MEL-08, dos registros da CLI e do diagnóstico da MEL-15.

| Ordem | Dependência | Resultado e aceite |
|---|---|---|
| MEL-34.1 | MEL-08 | Mostrar o projeto, fonte, lote e opções na ordem do comando real. Explicar a origem, o efeito, o padrão e os conflitos de cada opção. Alterar somente opções autorizadas, revisar e cancelar sem executar. Conferir a prévia contra os argumentos enviados. **Implementada.** A prévia aceita `options` com `batch` de 1 a 20 para Spec Kit e valores booleanos para `progressive`, `related` e `compact` em novas execuções compatíveis. `test_preview_flags_match_process` confere a ordem contra o processo. |
| MEL-34.2 | MEL-34.1 | Exibir tarefa, etapa, tentativa e limite, duração, horários e eventos filtráveis. Ao reconectar, recuperar os eventos sem duplicação. Proteger segredos e validar acesso por conta. **Implementada.** O estado inclui `runs[].events` com até 100 tentativas por execução, sem saída bruta. O teste `test_journal_events` verificou reconexão, limite, sigilo e acesso por conta. |
| MEL-34.3 | MEL-34.2 | Distinguir espera, bloqueio, falha e interrupção. Mostrar causa confirmada, evidência, trabalho preservado e próxima ação. Testar Git com alterações, falha de aceite, tempo limite e ausência de diário. Oferecer retomada somente quando autorizada pela CLI. **Implementada.** O campo `guidance` distingue espera, interrupção, falta de registro e falhas da última tentativa. Nove testes passaram, incluindo Git alterado, aceite, limites de tempo e retomada recusada. |
| MEL-34.4 | MEL-34.3 | Validar no navegador com duas contas, tela estreita e reconexão. Garantir que comandos arbitrários e dados de outros projetos sejam recusados. **Implementada.** O aceite em 390 pixels verificou revisão, cancelamento, reconexão, filtro e duas contas. A API recusou comando arbitrário com HTTP 400 e projeto de outra conta com HTTP 404. |

<a id="mel-35"></a>

## MEL-35 · Distribuir e iniciar a Web pela CLI

**Implementada em 30/12/2026 · P1, antes da MEL-34.** A instalação da versão `1.9.0` distribui a Web junto da CLI. O operador pode iniciar o backend e administrar o banco de qualquer diretório. Consulte o [guia da Web](../specs/004-evoharness-web/quickstart.md).

| Etapa | Dependência | Resultado verificado |
|---|---|---|
| MEL-35.1 | MEL-03 | A instalação inclui a interface e suas dependências. O HTML, o CSS e o JavaScript retornaram HTTP 200 fora do repositório. |
| MEL-35.2 | MEL-35.1 | `evoharness serve` aceita as opções de rede, armazenamento e notificação. A inicialização anterior segue disponível. |
| MEL-35.3 | MEL-35.2 | `evoharness web` compartilha o backend e o banco. Testes cobrem os seis subcomandos, criação de conta, redefinição e backup. |

<a id="mel-36"></a>

## MEL-36 · Evitar edições inúteis após aceite aprovado

P1 após a MEL-34. A T015 repetiu 22 vezes uma falha da suíte independente da alteração. Consulte o [histórico](historico-de-problemas.md).

| Ordem | Depende de | Resultado e aceite |
|---|---|---|
| MEL-36.1 | MEL-34 | Reconhecer o mesmo teste com durações diferentes. **Implementada.** O teste de identidade reproduziu o retorno vazio e passou com a leitura do resumo do Node.js. |
| MEL-36.2 | MEL-36.1 | Separar ambiente, falha preexistente, regressão e evidência insuficiente. **Implementada.** O teste de controle cobriu falhas declaradas pelo runner, base verde, mesmo erro, saídas diferentes, ausência de evidência e tempo limite. |
| MEL-36.3 | MEL-36.2 | Reter a árvore com aceite aprovado quando a base reproduzir a falha. **Implementada.** O projeto temporário passou de quatro chamadas para uma. O diário reteve a árvore aprovada no aceite e a branch de origem ficou intacta. |
| MEL-36.4 | MEL-36.3 | Revalidar sem chamar o agente e exigir todos os critérios. **Implementada.** Duas retomadas no repositório temporário mantiveram uma única chamada ao agente e o mesmo checkpoint. A integração ocorreu após a recuperação do serviço simulado. |
| MEL-36.5 | MEL-36.4 | Limitar tentativas sem progresso e verificar nova execução isolada. **Implementada.** Os testes confirmaram recuperação automática sem segunda chamada, bloqueio antes da edição quando a base já falha e limite de três repetições idênticas. Passaram 162 casos direcionados da CLI. |

<a id="mel-37"></a>

## MEL-37 · Acompanhar a execução na Web

A [MEL-45](#mel-45) vincula cada comando registrado ao resultado e permite comparação entre tentativas.

A [MEL-39](#mel-39) prevê melhorar a apresentação desses recursos no celular.

**P1 · Implementada após a MEL-36 em 31/12/2026.** A instalação anterior mostrava pouca informação durante a execução. O painel mostra a atividade atual, a última tentativa concluída e o resultado dos aceites separado da regressão. O histórico antigo exige um único diário compatível. A consulta de leitura recuperou as 28 tentativas da T015. A suíte Web passou em 39 testes, incluindo resumo em tela estreita, isolamento de contas e recusa de diários ambíguos. Consulte o [guia do painel](../specs/004-evoharness-web/quickstart.md#acompanhar-a-execução).

<a id="mel-38"></a>

## MEL-38 · Recuperar testes de aceite insuficientes

A [MEL-41](#mel-41) verifica a origem de uma falha que persiste depois da revisão.

Na execução `6d9f233b`, a primeira revisão não detectou a ausência de dois campos. O EvoHarness encerrou a tarefa com saldo para revisar o teste.

| Ordem | Dependência | Resultado e aceite |
|---|---|---|
| MEL-38.1 | MEL-36 | P0 · **Implementada.** O caso `second_review` falhou antes da correção e passou ao revisar o teste pela segunda vez sem nova implementação. Três testes passaram incluindo o limite de tentativas. |
| MEL-38.2 | MEL-38.1 | P0 · **Implementada.** Os controles indicam critério, alvo e defeito. O segundo pedido mudou a estratégia. Com saldo de 20 tentativas e o mesmo defeito, o teste confirmou três chamadas de revisão e uma única implementação. |
| MEL-38.3 | MEL-38.2 | P1 · **Implementada.** O painel diferencia resultado parcial, suíte aprovada e teste insuficiente. A leitura do diário `d7b194fc` recuperou os dois alvos sem exibir caminhos nem saída bruta. |
| MEL-38.4 | MEL-38.3 | P1 · **Implementada.** Na versão `1.21.1`, a cópia da T015 passou de dois controles insuficientes a um e depois a zero. Um agente determinístico simulou as revisões. A suíte e os quatro controles passaram. Nenhum arquivo do Bomber original mudou. |

<a id="mel-39"></a>

## MEL-39 · Tornar a Web clara e fácil de usar no celular

**31/12/2026 · Parcial · P1.** Ao abrir uma execução, o usuário deve identificar o que o EvoHarness está fazendo, se precisa intervir e qual ação pode tomar. O [relato de uso no celular](historico-de-problemas.md#web-celular) motivou a revisão. Reutilizar o painel da [MEL-03](#mel-03), os eventos da [MEL-34](#mel-34) e o resumo da [MEL-37](#mel-37). A revisão pode começar antes do aceite remoto da T017.

| Ordem | Depende de | Resultado esperado | Critério de aceite |
| --- | --- | --- | --- |
| MEL-39.1 | Painel atual | Registrar as dificuldades de navegação e leitura. | Percorrer login, seleção de projeto, revisão do comando, acompanhamento e histórico em celular real. Registrar largura, navegador, passos e capturas sem dados sensíveis. |
| MEL-39.2 | MEL-39.1 | Destacar projeto, tarefa, estado e próxima ação antes dos detalhes técnicos. | Em 360 × 800, identificar estado e necessidade de intervenção sem rolar. Exibir etapa, tentativa e horário do último evento quando disponíveis. Distinguir execução ativa, espera por resposta, desconexão, falha e conclusão com texto além da cor. |
| MEL-39.3 | MEL-39.2 | Explicar falhas e organizar os detalhes por tentativa. | Em uma falha conhecida, mostrar causa, evidência e ação possível. Quando a causa for desconhecida, indicar a informação ausente. Abrir o evento relacionado e voltar sem perder a seleção. |
| MEL-39.4 | MEL-39.3 | Adaptar navegação, formulários e ações ao toque. | A 320, 360 e 390 pixels de largura, concluir os fluxos da MEL-39.1 sem rolagem horizontal da página. Manter botões com área de toque mínima de 44 × 44 pixels, rótulos legíveis e ações acessíveis com o teclado virtual aberto. Conter linhas longas de logs no próprio painel. |
| MEL-39.5 | MEL-39.4 | Validar a experiência no celular e no computador. | Executar a regressão da CLI e depois os aceites em `tests_web/`. Repetir o roteiro em celular real e no computador com teclado. Comparar capturas, verificar reconexão, confirmação de parada e isolamento entre contas. Registrar resultados por cenário. |

Manter a autorização de cada operação no backend. Registrar a decisão e a evidência de cada tarefa antes de avançar. A validação visual só conta para a T017 nos critérios remotos efetivamente exercitados.

**MEL-39.1 · Diagnóstico parcial em 31/12/2026.** No Chrome emulado com um projeto e uma execução encerrada, a [primeira tela de 360 × 800](evidencias/mel-39-antes.png) exibia o formulário e sete ações de projeto antes do resultado. O estado começava a 934 pixels do topo em 320 e 360 pixels de largura e a 823 em 390. Priorizar a execução mais recente e separar as ações do histórico. Falta repetir o roteiro em aparelho físico.

**MEL-39.2 · Implementada.** A Web prioriza a execução atual ou mais recente e mostra a próxima ação antes das configurações. Em 360 × 800, o estado da falha passou de 934 para 400 pixels do topo. No Chrome, `test_status_before_controls` verificou nove cenários e a perda de conexão com dados sintéticos. A instalação em uso foi preservada.

**MEL-39.3 · Implementada.** A orientação usa a origem registrada da falha. O botão **Ver evento da tentativa** abre os dados do evento em uma janela, sem alterar o filtro. O teste `test_event_diagnosis` falhou pela ausência do botão e passou no Chrome com falha de ambiente, atualização automática, retorno por teclado, filtro preservado e ausência de eventos.

**MEL-39.4 · Implementada com validação emulada.** A [nova primeira tela](evidencias/mel-39-depois.png) mostra o estado a 300 pixels do topo. O teste `test_mobile_layout` reproduziu controles abaixo de 44 pixels e passou após a revisão. O Chrome verificou as três larguras, um nome longo, a confirmação de parada, o seletor de projetos, o foco na atualização e a prévia com altura reduzida a 360 pixels. A redução de altura simula o espaço do teclado. A confirmação física integra a MEL-39.5.

**MEL-39.5 · Validação local concluída em 31/12/2026.** A regressão da CLI passou com 1.072 testes. A suíte da Web passou com 45 testes. A revisão corrigiu a altura da janela durante a abertura do teclado e a perda de foco após duas janelas consecutivas. Consulte o [histórico da reprodução](historico-de-problemas.md#web-celular).

| Cenário | Evidência | Resultado |
| --- | --- | --- |
| Login, seleção e histórico | Chrome emulado em 320, 360 e 390 pixels com respostas sintéticas | Formulário sem rolagem horizontal e filtro preservado após atualização. |
| Execução, parada e diagnóstico | `tests_web/test_mobile.py` | Estado e orientação visíveis, confirmação antes de parar e retorno ao evento por teclado. |
| Decisão em tela reduzida | Chrome em 320 × 360 | Resposta preservada durante a atualização e confirmação acessível. |
| Autorização, reconexão e execução real em projetos descartáveis | `tests_web/test_browser.py` em Windows com Chrome e Brave | Duas contas separadas, reconexão e execução acompanhada pela Web. |
| Aparelho físico | Pendente | Repetir o roteiro após atualização autorizada, registrar modelo, navegador, largura e capturas sem dados pessoais. Verificar o teclado virtual e comparar com as capturas de referência. |

O aceite remoto da T017 permanece separado. A instalação local continua na versão `1.21.1` por solicitação do usuário.

<a id="mel-40"></a>

## MEL-40 · Explicar dúvidas e apoiar a decisão do usuário

A [MEL-44](#mel-44) propõe a próxima etapa a partir dessa entrega.

A [MEL-41](#mel-41) verifica a origem de uma falha que persiste depois da revisão.

**31/12/2026 · P1.** A [ocorrência da T016](historico-de-problemas.md#pergunta-aceite) mostrou que a lista de testes sozinha dificulta decidir. O canal da [MEL-07](#mel-07) mantém a autorização e a resposta única.

1. **MEL-40.1 · CLI.** Depende da MEL-07. A pergunta após revisão deve separar objetivo, critérios, casos que falharam, hipótese anterior e alternativas. O agente deve receber instruções para contextualizar dúvidas próprias. A decisão permanece pendente até o usuário responder. A reprodução com um total numérico confirmou o objetivo, a hipótese do agente e os casos registrados após a revisão. A comparação usa o identificador do critério e o nome exato do caso.
2. **MEL-40.2 · Web.** Depende da MEL-40.1. Permitir usar uma sugestão como rascunho ou escrever livremente. Validar envio explícito, edição, retorno e perguntas antigas.

**MEL-40.1 · Implementada.** A seleção de 45 testes da CLI passou com o caso de decisão da revisão, o canal de dúvidas, os comandos da Web e as referências. Os testes verificaram a comparação por nome, a ocultação de dados sensíveis, a ausência de resposta automática e a validação após a orientação. Consulte o [contrato do evento](fluxo-de-execucao.md#dúvidas-de-implementação).

**MEL-40.2 · Evidência visual.** O exemplo sintético em 360 × 800 mostra a [pergunta com evidências](evidencias/mel-40-question.png) e os [rascunhos editáveis](evidencias/mel-40-options.png). A Web abre no topo para permitir a leitura antes de digitar. As sugestões após revisão são orientações gerais. O usuário decide se alguma delas faz sentido para o contrato da tarefa. A resposta segue para o agente de implementação e não concede permissão para alterar testes protegidos.

**MEL-40.2 · Implementada.** Os 46 testes da Web passaram, inclusive o cenário de edição, atualização e envio único de `test_review_drafts_require_explicit_send`. O teste falhava no painel anterior pela ausência das evidências. O cenário de pergunta sem `decision` continuou funcionando. A seleção ampliada da CLI passou em 77 casos e a seleção de 45 confirmou a comparação final por nome. A instalação em uso permaneceu na versão `1.21.1`.

<a id="mel-41"></a>

## MEL-41 · Reavaliar a origem da falha após revisar o teste

A [MEL-42](#mel-42) distingue asserções diferentes no mesmo caso após a investigação.

**P1 · 31/12/2026.** A [T016 do Bomber](historico-de-problemas.md#pergunta-aceite) repetiu quatro falhas em 12 tentativas de implementação após a revisão. A correção mantém a base do teste gerado e a candidata separadas. Integra a revisão da [MEL-38](#mel-38) com a decisão da [MEL-40](#mel-40).

**MEL-41.1 · Recuperação no núcleo.** O EvoHarness deve distinguir defeito no teste, defeito na implementação e resultado inconclusivo por meio das evidências da investigação. O aceite exige corrigir um segundo teste defeituoso sem editar a candidata, limitar as revisões e preservar as verificações da base e dos casos anteriores. Consulte o [fluxo e os limites](fluxo-de-execucao.md#quando-o-teste-revisado-continua-falhando).

**MEL-41.1 · Implementada na versão `1.26.1`.** Quatro cenários de regressão falharam antes do ajuste e passaram depois. A seleção final de 201 testes da CLI passou. O teste `test_recurring_failure_protects_product_and_requires_evidence` executou os seguintes cenários em repositórios descartáveis.

| Caso | Evidência observada |
| --- | --- |
| `second_review` | A segunda revisão corrigiu o teste. A revalidação aprovou a candidata sem uma quarta implementação. |
| `still_broken` | Três revisões revalidadas esgotaram o limite. A tarefa ficou parcial. |
| `undecided` | A investigação inconclusiva preservou a candidata e o resultado do critério. |
| `decision` | A investigação apontou o produto. A única resposta orientou a próxima implementação e o teste de aceite passou. |
| `no_investigator` | Sem investigador e sem canal de dúvidas, a falha persistente ficou pendente. |

A validação não executou a T016 no Bomber nem atualizou a instalação local.

<a id="mel-42"></a>

## MEL-42 · Distinguir mudança de asserção de repetição real

**Implementada · P1 · Ordem 1.** A [reprodução na versão 1.26.1](historico-de-problemas.md#mel-42-assert) mostrou que o nome do caso pode esconder progresso. O [comparativo de 40 projetos](comparativo-de-orquestradores.md) orienta as três propostas seguintes.

| Tarefa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-42.1 | MEL-41 | O adaptador fornece um identificador estável da asserção quando possível. Ordem, horários, valores voláteis e duração não devem criar uma falha nova. Preservar multiplicidade e ausência de evidência. |
| MEL-42.2 | MEL-42.1 | O núcleo distingue um novo impedimento do mesmo caso. O teste `test_new_assertion_in_same_case_after_product_diagnosis` deve passar com a quinta tentativa, sem marcador de falha esperada. Manter o limite para a mesma asserção e impedir que alternâncias reiniciem o orçamento. |
| MEL-42.3 | MEL-42.2 | Comparar resultados com a matriz do estudo. Manter o bloqueio quando um cenário desaparece, sem conceder aprovação a um critério inconclusivo. |

**MEL-42.1 · Implementada.** O leitor TAP usa o nome do caso e o primeiro quadro da pilha no arquivo do teste com linha e coluna. O leitor Python aceita uma expressão de asserção isolada ou destacada pelo pytest. O executor extrai os identificadores antes de abreviar o relatório. Sem localização ou expressão confiável, devolve uma coleção vazia. Passaram 27 testes selecionados, incluindo Node com CommonJS e módulos ES, variação de ordem, multiplicidade, valores, durações e truncamento.

**MEL-42.2 · Implementada.** A reprodução da versão `1.26.1` passou sem marca de falha esperada. O contador da implementação registrou 1, 2, 3, 1 e 0. Os sete testes selecionados confirmaram a mudança de asserção, o limite na repetição real, a alternância e a perda de evidência sem inferir avanço. O diário mantém os nomes dos casos para a Web e registra os identificadores separadamente.

**MEL-42.3 · Validada em 31/12/2026.** A seleção de 24 casos passou. Em `test_real_tap_progress_after_diagnosis`, o agente determinístico e o diagnóstico simulado exercitaram o núcleo com Git e Node reais. A quarta tentativa revelou outra asserção. A quinta passou pelo executor sem ampliar o orçamento. A seleção também verificou alternância, perda de cenários, recuperação após revisão, falha ambiental e obrigações independentes. Na leitura dos relatórios arquivados da T016 de `1.21.1`, as tentativas 13 a 24 mantiveram o mesmo conjunto de quatro identificadores. A leitura não reexecutou o projeto. A rodada ampliada não produziu resultado recuperável e não integra a contagem.

<a id="mel-43"></a>

## MEL-43 · Controlar tempo ativo por tarefa

**Implementada em `1.68.1`**. A retomada após o limite de tempo redescobre os comandos e comprova a falha original antes de reutilizar o teste. Três cenários de pausa chegaram à publicação com cinco chamadas cada e retomada idempotente. Outros 44 testes passaram.

**Parcial em `1.63.2`**. A retomada conserva a árvore limpa e reaproveita o plano validado. Dez casos passaram, incluindo plano rejeitado, aprovado e retomada repetida. Validar pausas durante a criação de testes e entre critérios.

**Histórico P0 · Após CT01.** A T016 acumulou quase duas horas em 12 chamadas após a revisão. O objetivo é oferecer ao operador um limite previsível sem confundir a espera pela decisão com trabalho do agente.

| Tarefa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-43.1 | Diários da MEL-41 | Simular limites por tarefa sem chamar o agente. Reproduzir o total do estudo e excluir espera por resposta. Comparar com tarefas bem-sucedidas antes de propor padrões. |
| MEL-43.2 | MEL-43.1 e MEL-42 | Oferecer limite opcional na CLI com contrato versionado, revisão e cancelamento. Sem opção, preservar o comportamento anterior. Ao atingir o limite, impedir a próxima chamada e preservar a candidata. |
| MEL-43.3 | MEL-43.2 | Exibir o saldo e o motivo da pausa na Web. Validar retomada sem repetir etapas aprovadas nem duplicar publicação. |

<a id="mel-44"></a>

## MEL-44 · Justificar cada recomendação de recuperação

**Implementada P1 · Após MEL-50.** A decisão compara os critérios atuais e anteriores, indica as consequências de cada rascunho e mantém a origem da falha como não confirmada.

| Tarefa | Depende de | Resultado e aceite |
| --- | --- | --- |
| MEL-44.1 | MEL-40 e MEL-42 | A CLI identifica o critério, a tentativa, o que mudou e a evidência que favorece cada ação. Se a origem for incerta, declarar a incerteza e não recomendar uma causa. |
| MEL-44.2 | MEL-44.1 e MEL-43.3 | A Web mostra consequência, saldo e alternativas com referências autorizadas. Confirmar edição livre, resposta única e ausência de envio automático. |

<a id="mel-45"></a>

## MEL-45 · Comparar cada comando enviado pelo EvoHarness com o resultado

**P0 · Implementada em 31/12/2026.** O operador precisa responder o que o EvoHarness executou, qual instrução enviou, o que recebeu e por que continuou ou parou. A [MEL-34](#mel-34) mostra a prévia e a [MEL-37](#mel-37) resume as tentativas. O [diário de comandos](diario-de-comandos.md) reúne as chamadas e as decisões.

| Ordem | Depende de | Entrega e critério de aceite |
| --- | --- | --- |
| MEL-45.1 | Diário de execução | Criar fluxo local versionado, separado dos logs de atividade. Associar início e fim pelo mesmo identificador com execução, projeto, tarefa, etapa, tentativa, horário com fuso e duração. Após uma interrupção, mostrar início sem resultado como incompleto. |
| MEL-45.2 | MEL-45.1 | Registrar no ponto de execução o programa, argumentos efetivos, diretório relativo e papel do agente. Separar a chamada da CLI, a invocação do agente, o prompt enviado e os comandos de validação e Git. Exibir versão sanitizada e identificador de conteúdo do prompt mesmo com `{prompt_file}`. Distinguir prévia, comando bloqueado e comando iniciado. Ações internas do agente só aparecem quando o adaptador as informa. |
| MEL-45.3 | MEL-45.2 | Associar resposta do agente, saídas padrão e de erro, código de saída, limite de tempo, cancelamento, critérios, arquivos afetados e decisão do EvoHarness. Distinguir processo bem-sucedido de aceite reprovado. Sinalizar dados indisponíveis ou truncados. Testar sucesso, falha, código 124, recusa e resultado ausente. |
| MEL-45.4 | MEL-45.3 | Permitir filtrar e comparar duas tentativas na CLI. Mostrar lado a lado ou em sequência apenas o que mudou em argumentos, instruções, resultado e próxima ação. Verificar que a troca do nome de arquivo temporário não simula alteração do prompt. |
| MEL-45.5 | MEL-45.4, MEL-34 e MEL-37 | Disponibilizar a visão **Comandos e resultados** na Web com resumo por etapa, detalhes sob demanda, copiar conteúdo sanitizado e comparar com a tentativa anterior. Em celular, empilhar as diferenças sem rolagem horizontal da página. Validar reconexão, conta sem acesso e revogação durante leitura. |

Aplique proteção de dados desde a coleta. Oculte credenciais, tokens, caminhos privados e dados sensíveis antes de gravar ou transmitir. Limite volume e retenção. Não registre o ambiente inteiro nem raciocínio privado. A Web deve autorizar cada consulta e atualização, tratar a saída como texto e impedir execução arbitrária. Se houver configuração, oferecer primeiro a orientação da CLI e o contrato versionado. Validar com dois agentes e dois executores de tecnologias diferentes. O aceite exige que segredos sintéticos não apareçam no diário, na CLI, na API, na Web ou no conteúdo copiado.

**MEL-45.1 · Implementada.** O [diário de comandos](diario-de-comandos.md) guarda pares de eventos com horário UTC e retenção limitada. Dois testes verificaram isolamento por projeto, interrupção, mascaramento e truncamento.

**MEL-45.2 · Implementada.** A coleta ocorre no envio ao processo. Testes cobrem Git, instrução em arquivo e em argumento, identificação estável e recusa anterior ao processo. A prévia não chama o executor.

**MEL-45.3 · Implementada.** A coleta associa os dois canais de saída, tempos e decisões. O teste de regressão confirmou código zero seguido de recusa do aceite, tempo excedido, cancelamento, critérios e arquivos.

**MEL-45.4 · Implementada.** Seis testes do diário passaram, incluindo filtros, comparação de instruções e estabilidade do identificador com arquivo temporário.

**MEL-45.5 · Implementada.** O backend vincula o diário à execução da Web. Os testes verificaram execução real interrompida, reconexão, isolamento entre contas, revogação durante a leitura e comparação com cópia em navegador de 360 pixels. Dois agentes de teste e duas validações em Python e Node confirmaram a coleta independente da tecnologia.

Validação da entrega em 31/12/2026 com 188 testes selecionados da CLI e 48 da Web aprovados. A verificação adicional cobriu a filtragem de saída estruturada e repetiu os testes de revogação, interrupção e celular. A instalação temporária respondeu a `evoharness commands --help` na versão `1.32.0`.

<a id="mel-46"></a>

## MEL-46 · Compor o comando e concluir a migração funcional para a Web

**Parcial em `1.72.0`**. A MEL-46.9 mostra a espera total do lote e a suspensão por tempo explícito. A Web exige que a CLI ofereça ambas as opções de calibração. Passaram 25 testes da CLI e 20 da Web. Concluir o aceite remoto T017 com dois navegadores, contas, projetos e agentes.

**P0 · Entrega parcial em 31/12/2026.** A primeira etapa permite que o operador entenda e decida o que executar. A [auditoria dos 38 requisitos](auditoria-desktop-web.md) identifica as obrigações de cada tarefa. A [MEL-34](#mel-34) cobre a prévia e a [MEL-45](#mel-45) registra resultados. A recomendação deve aparecer antes da confirmação e funcionar sem consultar um modelo.

| Ordem proposta | Dependências | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-46.1 · P0 | Contrato da CLI | Publicar catálogo versionado por fonte e modo com tipo, domínio, padrão, origem, efeito, incompatibilidades e política de envio. Conferir contra o parser instalado e distinguir opções locais, fixas, editáveis e indisponíveis. |
| MEL-46.2 · P0 | 46.1 | Resolver e validar na CLI e reutilizar no backend. Testar opção explícita, perfil, projeto, padrão, zero e ausência. Recusar combinações inválidas antes do processo. Preservar valores incompatíveis inativos e exigir reativação explícita. |
| MEL-46.3 · P0 | 46.2 | Exibir o compositor antes de iniciar. Explicar cada opção, valor atual, origem, efeito e envio. Incluir `--timeout`, `--extend-timeout` e `--validation-timeout`. Testar em celular e computador, com três fontes e retomada, revisão, cancelamento, sigilo e igualdade entre prévia e processo. |
| MEL-46.4 · P0 | 46.3 e MEL-02 | Sugerir comando e explicar cada mudança com evidência comparável, consequência e alternativa. Sem histórico suficiente, identificar o padrão e a limitação. Permitir aceitar por opção, editar ou recusar sem gravar. Exigir confirmação da prévia atualizada. Testar histórico ausente, contraditório e favorável, sem execução automática. |
| MEL-46.5 · P0 | MEL-37 e MEL-45 | Verificar concorrência entre bases e CLI, parada em lote, reinício e retomada autorizada. Simular código 130 sem diário, preservar aprovações e manter resultado inconclusivo até haver evidência. Demonstrar retomada real sem duplicação. |
| MEL-46.6 · P1 | 46.2 | Separar modo do projeto e escopo do perfil. Alternar perfil sem alterar o modo. Em Skill, exigir evidência atual vinculada ao projeto ou indicar indisponibilidade. |
| MEL-46.7 · P1 | 46.6 | Validar identidade ao mover cadastro, listar categorias na remoção e explicar sigilo e retenção. Testar troca indevida de projeto, falha transacional, migração, restauração, versão futura e retenção configurável. |
| MEL-46.8 · P1 | 46.5 a 46.7 | Completar diagnóstico local e matriz Windows e Linux em português e inglês. Verificar CLI ausente, incompatível e operacional. Registrar separadamente o aceite remoto da T017. |
| MEL-46.9 · Condicional | 46.3 e suporte individual de MEL-02.1 ou MEL-05 | Expor cada recurso só quando anunciado. Testar conflito da calibração com tempo explícito e pausa com valor negativo, zero, tarefa única, fim de lote, planejamento e interrupção durante a espera. |

A auditoria foi concluída em 31/12/2026. As tarefas sem registro de implementação abaixo continuam propostas. A Web deve manter os limites de autorização da entrega 004, inclusive a proibição de comando livre e a concessão local de diretórios.

**MEL-46.1 · Implementada.** Dois testes confirmaram correspondência com o parser e preservação da consulta original.

**MEL-46.2 · Implementada.** 11 testes da CLI e 21 da Web passaram. O teste adicional de perfil verificou reativação do lote apenas na confirmação. Lote é a única opção de execução persistida pelo perfil atual.

**MEL-46.3 · Implementada.** A prévia oferece as sete opções permitidas conforme a fonte. Passaram 11 testes da CLI e 16 da Web. O navegador em 390 pixels verificou limite, lote, atualização e cancelamento. O teste de retomada cobre a recusa. A prova positiva segue na MEL-46.5.

**MEL-46.4 · Implementada.** A sugestão inicial cobre tempo excedido em duas execuções comparáveis. Passaram 31 testes de CLI e documentação e 51 da Web. Quatro verificações específicas incluíram o teste adicional de aceitar, recusar e editar em tela móvel.

**MEL-46.5a.** Implementada após MEL-45. 17 testes da CLI e 13 da Web passaram. Houve parada real, simulação de lote, reinício com e sem resultado e retomada real de limpeza autorizada. A exclusão entre bases segue na 5b.

**MEL-46.5b.** Implementada após 5a. Passaram 95 testes da CLI e sete da Web no Windows. Um segundo processo foi recusado e houve liberação ao sair. Uma reserva externa bloqueou o início antes de criar o worker, sem depender da base. Validação nativa em Linux continua na 8.

**MEL-46.6.** Implementada após 46.2. Passaram 13 testes da CLI e 15 da Web. O cenário com dois projetos reproduziu a propagação incorreta de Skill e confirmou a correção ao mudar o perfil e voltar. O estado da Skill permanece indisponível sem fonte verificável.

**MEL-46.7a.** Implementada após 46.6. Oito testes da CLI e 22 Web passaram. Os dois testes novos passaram novamente após validar integridade e restringir a criação da cópia. A confirmação enumera categorias e o perfil avisa sobre arquivos sensíveis. Políticas de retenção seguem na 7b.

**MEL-46.7b.** Implementada após 7a. A CLI v1 de retenção cobre revisão, aplicação e recusa de revisão antiga. A suíte de 24 verificações Web teve 23 aprovações imediatas e uma simulação corrigida e revalidada. O histórico preserva execuções ativas e desativa exclusão por padrão para proteger bases prévias.

**MEL-46.8 · Validação local implementada.** A identificação da CLI verifica produto, versão, contrato e suporte a inicialização antes de abrir a base. Os testes distinguiram ausência, falha de execução e resposta incompatível. No Windows passaram 24 testes de CLI, 60 da Web e o teste adicional de idioma. No Ubuntu via WSL passaram 24 testes de CLI e 40 da Web, incluindo navegador em dois idiomas, parada e retomada. O [aceite remoto T017](../specs/004-evoharness-web/tasks.md) permanece pendente, conforme a escolha do operador de validar localmente.

**Histórico anterior à MEL-46.9.** Nenhuma opção de pausa ou calibração aparece no parser de `run` em `1.42.0`. A sugestão editável de extensão não altera o tempo automaticamente. Retomar cada parte quando a CLI anunciar o recurso correspondente.

**MEL-43.1 · Simulação disponível.** O [simulador](diario-de-comandos.md) compara limite ativo com históricos de sucesso e interrupção. A medição usa tempo registrado do agente e das validações. Não definir limite padrão antes da calibração.

**MEL-43.2 · Implementada. MEL-43.3 · Parcial.** A CLI impede outra chamada após consumir o orçamento. A Web permite revisar a opção e acompanha o saldo estimado. Ainda falta demonstrar retomada de todas as fases após uma pausa por orçamento.

**MEL-43.3 · Parcial.** O caso de implementação isolada por critério com falha de aceite agora cobre retomada com nova janela, preservação dos testes e repetição de `--resume` após conclusão. Em 02/01/2027, os testes da retomada após a criação dos dois testes e entre critérios completaram a validação.

<a id="mel-63"></a>

## MEL-63 · Skills por etapa e orçamento de contexto (P1)

**Implementada em `1.62.0`.** Seleciona skills por fase na CLI e na Web. A política usa aprovação por versão, orçamento estimado e separação entre seleção e carregamento nativo. Passaram 217 testes selecionados da CLI e os 72 testes Web, incluindo revisão no celular, autorização e alteração de arquivo após a prévia. Consulte o [guia](fluxo-de-execucao.md#skills-por-etapa).

O usuário pode escolher quais instruções reutilizáveis (skills) oferecer ao agente durante planejamento, criação de testes, implementação e diagnóstico. A seleção por etapa busca reduzir o consumo de contexto e evitar instruções conflitantes. Uma skill instalada pode estar indisponível para o perfil. A presença no catálogo ou no prompt não comprova que o agente a carregou.

A seleção complementa os perfis da [MEL-20](#mel-20) e as restrições da [MEL-30](#mel-30). O EvoHarness preserva os comandos e o comportamento de projetos sem configuração explícita. O núcleo descreve a política. Cada adaptador informa suas capacidades e limitações, sem ampliar permissões após uma recusa.

| Modo | Efeito solicitado |
| --- | --- |
| `disabled` | Solicitar a desativação de skills e informar se o adaptador consegue garanti-la. |
| `inherit` | Usar a configuração do agente e indicar o que ele permite observar. |
| `explicit` | Restringir a seleção à lista aprovada para a etapa. Avisar se o agente puder incluir outras skills. |
| `automatic` | Selecionar entre skills previamente autorizadas por regras de tarefa e etapa, explicar a escolha e respeitar o orçamento. |

| Etapa | Depende de | Resultado esperado e critério de aceite |
| --- | --- | --- |
| MEL-63.1 | MEL-20 e MEL-30 | Definir contrato versionado de descoberta e controle por adaptador. Testar um agente com suporte e outro sem suporte. Distinguir recurso indisponível, bloqueado e desconhecido. |
| MEL-63.2 | MEL-63.1 | Orientar a configuração na CLI sem LLM. Mostrar origem, versão disponível, valor atual, recomendação e consequências. Validar revisão, retorno, cancelamento, diferenças sem segredos e aplicação não interativa sem perder personalizações. |
| MEL-63.3 | MEL-63.2 | Montar um prompt novo por fase. Testar os quatro modos, ausência de skill, recusa e limite de tokens. Explicar exclusões e sinalizar estimativas ou consumo desconhecido. Verificar que instruções de implementação não passam para a criação de testes. |
| MEL-63.4 | MEL-63.3 | Registrar por chamada as skills disponíveis, selecionadas e confirmadas pelo adaptador, com motivo e consumo quando observável. Sem confirmação, mostrar carregamento desconhecido. Testar a omissão de segredos e do conteúdo integral das skills. |
| MEL-63.5 | MEL-63.4 | Reutilizar o contrato na Web para habilitar ou desabilitar skills por etapa e consultar o histórico autorizado. Validar paridade com a CLI, acesso revogado e uso no celular. |

Ao avaliar os projetos listados em `docs/projeto-para-avaliar.md`, identificar quais instruções podem ser reutilizadas como skills e quais recursos exigem ferramentas externas. A inclusão na lista não autoriza instalação nem carregamento.

## Validação integrada de 01/01/2027 · 1.68.0

A última seleção da CLI passou em 137 testes. A suíte completa da Web passou em 75 testes. A instalação local substituiu a versão `1.62.0`. Fora do repositório, `evoharness --version` confirmou `1.68.0`, a ajuda anunciou as novas opções e 16 arquivos instalados coincidiram com os do repositório. Os testes usaram projetos temporários. A comparação com o modelo real do usuário continua pendente.

## Validação integrada de 02/01/2027 · 1.73.0

Passaram 194 casos selecionados da CLI e 76 da suíte completa da Web. Fora do repositório, `evoharness --version` confirmou a versão instalada e a comparação de 16 arquivos com o repositório confirmou a integridade do pacote e da instalação. A prévia estrita com `--plan-only` em projeto temporário ignorou o checklist auxiliar e selecionou apenas `T-032`. A validação não incluiu o Bomber, o modelo local, um celular físico nem o aceite remoto T017.
