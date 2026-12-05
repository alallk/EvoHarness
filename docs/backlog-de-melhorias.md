# Backlog de melhorias do EvoHarness

Melhorias propostas para entender como as tarefas são executadas, usar essa evidência para melhorar as próximas rodadas e facilitar o desenvolvimento com a CLI. As três propostas se aplicam a projetos de qualquer tecnologia e a qualquer fonte de tarefas.

| ID | Proposta | Estado | Dependência |
| --- | --- | --- | --- |
| MEL-01 | Estruturar as métricas de execução | Proposta | — |
| MEL-02 | Transformar o histórico em sugestões verificáveis | Proposta | MEL-01 para as novas análises |
| MEL-03 | Criar o aplicativo de apoio do EvoHarness | Requisitos definidos | Validar os contratos disponíveis na CLI e na Skill. MEL-01 e MEL-02 ampliam as métricas e análises disponíveis. |

## MEL-01 · Estruturar as métricas de execução

**Objetivo.** Conseguir reconstruir o que aconteceu numa rodada e comparar execuções futuras, mesmo quando a tarefa tiver retentativas, reinícios ou atividades internas.

O EvoHarness já grava o último resultado em `.harness/run_log.json` e arquiva rodadas em `.harness/runs/`. A proposta é definir um esquema versionado para esse histórico, com unidades, identificadores e uma ordem que permita reconstituir a execução. [Telemetria atual](../core/telemetry.py)

**Escopo inicial**

- Identificar projeto, rodada, tarefa original, atividade interna e tentativa. Relacionar pais e filhos pelo ID e ordenar os registros dentro da rodada.
- Registrar início, fim, duração, limite configurado e resultado por fase. Incluir código de saída, timeout, interrupção, recomeço e causa observada do bloqueio, quando disponíveis.
- Registrar a identidade disponível do EvoHarness, do agente e do modelo, além dos limites e da política de execução efetivamente usados. Representar valores indisponíveis de forma explícita.
- Manter o histórico legível por ferramentas, com retenção configurável e tratamento de informação sensível. Documentar campos, unidades e leitura de arquivos antigos.

**Critérios de conclusão**

- Uma rodada com uma atividade interna e um reinício pode ser reconstituída em ordem a partir dos registros.
- Uma tarefa aprovada, uma bloqueada por timeout e uma interrompida pelo usuário preservam estados e durações distinguíveis.
- O leitor trata registros legados com campos ausentes e mantém as métricas disponíveis.

## MEL-02 · Transformar o histórico em sugestões verificáveis

**Objetivo.** Identificar por que as execuções demoram ou falham e sugerir mudanças que possam ser avaliadas nas próximas rodadas.

`audit`, `audit --history` e `learn` já fornecem caminhos para examinar execuções e revisar orientações. A proposta é evoluir esses mecanismos para quantificar padrões, identificar a evidência de cada sugestão e comparar o resultado antes e depois de uma mudança. [Auditoria e aprendizado atuais](../README.md#ver-logs-e-melhorar-as-pr%C3%B3ximas-rodadas)

**Escopo inicial**

- Comparar rodadas equivalentes por projeto, tipo de tarefa, fase e perfil do agente. Mostrar os filtros e o tamanho da amostra ao lado do resultado.
- Medir aprovação na primeira tentativa, chamadas por tarefa aprovada, duração das fases e frequência de bloqueios e timeouts. Mostrar separadamente execuções que bateram no limite, pois sua duração real até a conclusão ficou desconhecida.
- Sugerir ações ligadas aos dados, como ajustar o limite de uma fase, investigar falhas de ambiente ou revisar a granularidade de tarefas com retentativas recorrentes.
- Registrar decisão, hipótese e métrica de comparação. Aplicar orientações aprendidas após aprovação explícita e apenas à etapa pertinente.

**Critérios de conclusão**

- Um relatório identifica onde o tempo se concentrou e referencia as rodadas que sustentam cada sugestão.
- O relatório indica quando há poucos dados ou quando duas amostras têm condições diferentes.
- Uma mudança aprovada pode ser avaliada em rodadas equivalentes, com comparação de tempo, chamadas ao agente e resultado dos aceites.

## MEL-03 · Criar o aplicativo de apoio do EvoHarness

**Objetivo.** Oferecer um aplicativo independente para configurar projetos, preparar e acompanhar execuções e investigar resultados do EvoHarness. A CLI e a Skill continuam utilizáveis por conta própria. A primeira versão atende Windows, Linux e macOS, em português do Brasil por padrão e com opção de inglês.

**Referência.** `EvoHarness-App-Requisitos-Detalhados.md`, versão 1.0 de 5 de dezembro de 2026. A arquitetura, a tecnologia, a distribuição e a integração com a CLI e a Skill estão em aberto.

### Entregas da primeira versão

| ID | Entrega | Critérios de conclusão |
| --- | --- | --- |
| MEL-03.1 | Assistente e modos por projeto | Com zero projetos, o assistente orienta o cadastro, valida o caminho e configura o primeiro projeto. A inicialização dos arquivos do EvoHarness e da regra do Git é delegada à CLI. No modo CLI, uma instalação ausente abre a escolha de instalação automática, se suportada, ou manual. No modo Skill, o app oferece configuração, mantém um aviso persistente, impede a execução de atividades pela CLI e mostra estados da Skill somente quando verificáveis. |
| MEL-03.2 | Cadastro e recuperação de projetos | Com um projeto cadastrado, o app o abre automaticamente. Com vários, lista os projetos e indica a execução ativa. Verifica a acessibilidade dos caminhos sempre que mostra a lista. Um projeto movido pode ter o caminho substituído após validação, preservando perfil e histórico. A remoção exige confirmação e elimina apenas os dados do app associados ao projeto, incluindo backups. |
| MEL-03.3 | Configuração e prévia da execução | Projetos novos começam com perfil global. Ao ativar o perfil local pela primeira vez, o app copia os valores globais vigentes. O perfil local permanece independente e reaparece se for reativado. Na preparação de uma execução, o app explica flags compatíveis, valida parâmetros e dependências e mostra um resumo e a prévia do comando com segredos ocultos. Opções incompatíveis ficam preservadas e inativas. A configuração usa os controles da interface. |
| MEL-03.4 | Execução, parada e bandeja | O app aceita uma execução ativa por vez entre os projetos e oferece acesso ao acompanhamento quando outra for solicitada. A parada e a retomada são delegadas ao EvoHarness. Fechar a janela mantém o acompanhamento na bandeja. Ao sair com execução ativa, o usuário pode deixá-la rodando, solicitar parada segura e aguardar, ou cancelar. Ao reabrir, o app recupera o estado disponível e retoma o acompanhamento verificável. |
| MEL-03.5 | Dashboard e histórico | Exibe estado do projeto, modo, tarefas e etapas, validações, erros, bloqueios, tentativas, arquivos alterados, linha do tempo e histórico. Modelo, provedor, duração e tokens aparecem quando a origem os disponibiliza. Dados sem evidência são apresentados como indisponíveis. O dashboard inicial usa as informações já expostas pelo EvoHarness e incorpora métricas adicionais à medida que MEL-01 e MEL-02 avançarem. |
| MEL-03.6 | Notificações | O perfil ativo escolhe um canal, dentro do app ou no sistema operacional. Cada tipo de evento pode ser ligado ou desligado. Por padrão, início, conclusão, falha, bloqueio e decisão necessária ficam ativos, e avisos de conclusão por tarefa ficam desativados. A lista interna ordena dos mais recentes aos mais antigos. No canal interno, permite marcar itens como lidos individualmente ou em lote. No canal do sistema, os itens aparecem como lidos. Ao reabrir, eventos verificáveis entram na lista, sem disparos retroativos no desktop. |
| MEL-03.7 | Dados, migrações e perfis portáveis | Os dados próprios do app ficam em YAML versionado fora dos repositórios, sem sincronização automática. Migrações criam backup, validam o resultado e preservam valores existentes. Novas opções entram com seus padrões. YAML inválido é preservado e pode ser recuperado a partir de uma cópia válida. Os padrões são 10 backups e 90 dias de histórico, com retenção configurável. A importação valida e mostra diferenças antes de substituir o perfil. A exportação omite segredos por padrão e exige confirmação para incluí-los. |
| MEL-03.8 | Diagnóstico, ajuda e atualização do app | O diagnóstico apresenta a evidência, o impacto provável e os campos da correção proposta. A aplicação exige aprovação explícita e é seguida de validação. O app oferece documentação e ajuda contextual para CLI e Skill. Também verifica atualizações do próprio app e oferece a instalação, com decisão do usuário. |

Os segredos ficam em texto plano no YAML local, conforme a especificação. A interface informa que os arquivos e backups podem conter valores legíveis e oculta esses valores nas prévias, telas comuns, registros, notificações e diagnósticos.

### Decisões técnicas e validação

- Inventariar quais versões, flags, eventos, validações e estados de processos a CLI expõe e quais dados da Skill são verificáveis.
- Definir como reencontrar uma execução ativa ao reabrir o app e como validar instalação, bandeja, notificações e distribuição nos três sistemas.
- Definir contratos de armazenamento e migração para os YAMLs do app e testes dos fluxos de sucesso, erro, recuperação e compatibilidade. Verificar em repositórios de tecnologias diferentes e confirmar que a CLI funciona de forma independente.

### Evolução futura

- Android e iOS.
- Execuções simultâneas em projetos diferentes.
- Verificação de novas versões da CLI, quando houver uma fonte confiável de releases.
