# Especificação funcional da segunda entrega do EvoHarness Desktop

**Branch** `002-execucao-segura-bandeja`  
**Criada em** 2026-12-06  
**Status** Rascunho  
**Escopo** Configuração e prévia da execução (MEL-03.3) e execução, parada segura, bandeja e continuidade com recuperação (MEL-03.4), incluindo a exposição das opções de calibração automática (MEL-02.1) e de pausa entre tarefas (MEL-05) quando disponíveis na CLI instalada.

## Esclarecimentos

### Sessão 2026-12-06

- **Catálogo de opções** — O app constrói o catálogo de opções a partir das flags que a CLI instalada
  expõe, verificando identidade e versão e consultando as capacidades quando o contrato
  disponível as expuser. Somente opções verificadas entram na invocação. A exposição de uma
  opção futura (MEL-02.1 ou MEL-05) é confirmada pela presença do identificador da capacidade
  correspondente na resposta de `capabilities --json` (por exemplo, `auto-calibration:1` ou
  `task-delay:1`). Sem o identificador, a opção não é considerada exposta.
- **Opções condicionais** — A calibração automática (MEL-02.1) e a pausa entre tarefas (MEL-05)
  só aparecem na configuração quando a CLI instalada as expuser. Enquanto indisponíveis, o app
  não oferece os controles e eventuais valores armazenados no perfil permanecem inativos. O
  valor no YAML permanece inalterado (preservação por princípio IV). O **resumo** (B03) lista
  todas as opções armazenadas, incluindo as inativas, com a marcação de não encaminhamento. O
  **resumo encaminhado** é o subconjunto do resumo que compõe os parâmetros efetivamente
  enviados à invocação; opções inativas estão fora dele. A **prévia da invocação** (B08) é a
  representação do comando a ser executado, derivada do resumo encaminhado; opções inativas não
  aparecem na prévia.
- **Tempo explícito e calibração** — Quando o usuário informa um tempo explícito
  (`--timeout` ou `--extend-timeout`, inclusive `0`), a prévia indica explicitamente que a
  calibração automática fica suspensa naquela rodada, se a opção estiver disponível.
- **Uma execução ativa por vez** — O limite vale para todos os projetos cadastrados, inclusive
  para execuções ativas verificáveis em modo Skill. O app bloqueia novas execuções e oferece
  acesso ao acompanhamento da execução ativa.
- **Parada e retomada delegadas** — A parada segura e a retomada são delegadas ao EvoHarness. O
  app aguarda o resultado verificável antes de marcar a ação como concluída. O resultado
  verificável difere conforme o ponto da execução:
  - **Durante chamada ativa** (agente ou teste): tarefa ativa com estado `INTERRUPTED`, lote
    interrompido, aprovações anteriores preservadas e tarefa interrompida pendente (B14).
  - **Durante pausa entre tarefas** (MEL-05): lote interrompido, nenhuma nova tarefa iniciada
    e tarefas concluídas preservadas. Não há tarefa para marcar `INTERRUPTED`, pois nenhuma
    estava ativa no momento da parada (B16).
- **Cancelar a saída** — Na escolha de saída com execução ativa, "cancelar" desiste da saída: o
  app permanece aberto e a execução continua. Cancelar não é uma operação sobre a execução.
- **Janela e bandeja** — O botão de fechar fecha apenas a janela. O app e o acompanhamento
  permanecem na bandeja do sistema. Encerrar o app é uma ação explícita.
- **Estado ao reabrir** — Ao reabrir, o app verifica o estado real disponível da execução
  conhecida antes de retomar o acompanhamento e exibe indisponibilidade quando a verificação
  for inconclusiva. As evidências mínimas para cada classificação (conforme 001 RF-05 e
  princípio II):
  - **Ativa verificável (B22):** origem, vínculo com o projeto, identidade da execução, estado
    explícito de atividade e vigência confirmada na consulta.
  - **Terminal verificável (B23):** registro terminal (aprovada, reprovada ou `INTERRUPTED`)
    que pertence à execução correspondente e é legível na consulta.
  - **Inconclusiva (B24):** ausência de qualquer uma das condições acima. O app exibe
    indisponibilidade e só retoma quando houver evidência verificável.

## Cenários de uso e testes

### História 1 · Preparar e revisar a execução antes de iniciar (P1)

Como usuário com um projeto cadastrado em modo CLI, quero configurar a execução e revisar um
resumo e a prévia do comando antes de iniciar, para saber exatamente o que será invocado, com
quais valores e quais opções ficam inativas.

**Prioridade** A preparação protegida evita invocações erradas ou com valores incompatíveis e é
a porta de entrada para a execução.

**Teste independente** Usar um projeto de teste em modo CLI com a CLI instalada (e uma variante
sem as opções de calibração e de pausa), variando perfil ativo, parâmetros inválidos, opções
incompatíveis e segredos, sempre sem concluir o início da execução.

**Cenários de aceite**

1. **B01** Um projeto novo usa o perfil global como fonte da configuração de execução, e a
   interface identifica o escopo em uso. Ao ativar o perfil local pela primeira vez, o app
   copia os valores globais vigentes.
2. **B02** Após ajustar opções no perfil local, alternar para o global, reabrir o app e voltar
   ao local faz os valores locais reaparecerem na configuração e na prévia, independentes dos
   valores globais.
3. **B03** Antes de iniciar, o resumo mostra, para cada opção, o valor efetivo, a origem do
   valor e se ele será encaminhado à invocação, respeitando a precedência das opções
   explícitas sobre a configuração do projeto e os padrões.
4. **B04** O app explica as flags compatíveis detectadas na CLI instalada — incluindo timeout e
   estendimento de timeout e, quando a CLI as expuser, calibração automática e pausa entre
   tarefas — com o significado e o efeito de cada uma na rodada.
5. **B05** Se um parâmetro for inválido, uma dependência faltar ou a combinação for
   incompatível, o app bloqueia o início explicando o problema e não invoca a CLI.
6. **B06** Uma opção armazenada no perfil e incompatível com a CLI instalada aparece
   preservada e sinalizada como inativa, fora do resumo encaminhado e fora da prévia da
   invocação.
7. **B07** Se a CLI não for utilizável ou a compatibilidade não puder ser verificada, nenhuma
   opção sem verificação é encaminhada e o início fica bloqueado com explicação.
8. **B08** A prévia exibe o comando completo com segredos ocultos, pode ser gerada sem iniciar
   a execução, e o início só ocorre após confirmação explícita do usuário sobre a prévia. O
   segredo permanece oculto no resumo, no acompanhamento e nos diagnósticos desta entrega.
9. **B09** Se a CLI expuser a calibração automática, a configuração oferece a opção e a prévia
   indica explicitamente que um tempo explícito (`--timeout` ou `--extend-timeout`, inclusive
   `0`) suspende a calibração naquela rodada. Se a CLI não expuser a opção, o app não oferece
   o controle e eventuais valores armazenados permanecem inativos.
10. **B10** Se a CLI expuser a pausa entre tarefas, a configuração oferece a opção com as
    validações do contrato (segundos inteiros, `0` desativa, negativos rejeitados) e a prévia
    indica o efeito no lote: pausa após cada tarefa concluída e antes da próxima, sem pausa em
    tarefa única, no fim do lote ou com `--plan-only`.
11. **B11** Se a compatibilidade mudar (por exemplo, a CLI mudar de versão), o app re-verifica
    as opções: as que se tornarem incompatíveis ficam inativas com os valores preservados, e
    as que se tornarem compatíveis continuam inativas até o usuário confirmar explicitamente
    o envio.

### História 2 · Executar, acompanhar e parar com segurança (P1)

Como usuário que inicia execuções, quero que o app garanta uma única execução ativa entre todos
os projetos, me deixe acompanhá-la com base em evidência e me permita pará-la ou retomá-la com
segurança, sem perder progresso verificado.

**Prioridade** A execução com controle único e parada segura é o coração da entrega e sustenta
a continuidade da História 3 e da História 4.

**Teste independente** Usar dois projetos de teste e um lote com duas tarefas, iniciar uma
execução, tentar iniciar outra, parar em pontos diferentes (durante chamada ao agente e
durante a pausa entre tarefas) e retomar, conferindo os estados registrados.

**Cenários de aceite**

1. **B12** Com uma execução ativa em um projeto, tentar iniciar outra em qualquer projeto
   cadastrado fica bloqueado com explicação, e o app oferece acesso direto ao acompanhamento
   da execução ativa.
2. **B13** O acompanhamento mostra apenas estados sustentados por evidência verificável —
   tarefa atual, etapa, tentativas e resultados observados — e apresenta como indisponível
   qualquer dado sem evidência.
3. **B14** Uma parada segura solicitada durante a execução aguarda o resultado verificável do
   EvoHarness — tarefa ativa com estado `INTERRUPTED`, lote interrompido, aprovações
   anteriores preservadas e tarefa interrompida pendente — e só então o app marca a parada
   como concluída.
4. **B15** Se o resultado da parada não puder ser verificado, o app não marca a parada como
   concluída e mostra o estado não verificado com as informações disponíveis.
5. **B16** Se a parada for solicitada durante a pausa entre tarefas de um lote, a espera é
   interrompida sem iniciar a próxima tarefa. O resultado verificável confirma o lote
   interrompido, a ausência de nova tarefa iniciada e a preservação das tarefas concluídas
   antes da parada. Não há tarefa em estado `INTERRUPTED`, pois nenhuma estava ativa.
6. **B17** Após uma parada que deixou tarefas pendentes, a retomada solicitada pelo app é
   delegada ao EvoHarness, que retoma do ponto de trabalho, e o app confirma pelo resultado
   verificável antes de relatar a retomada.

### História 3 · Fechar a janela e sair mantendo continuidade (P1)

Como usuário que precisa sair da máquina com uma execução em andamento, quero fechar a janela
ou sair do app sabendo o que acontece com a execução, escolhendo explicitamente como agir
quando houver uma execução ativa.

**Prioridade** A continuidade protege a execução e o usuário de perder o acompanhamento ou de
encerrar o app sem decidir o destino da execução ativa.

**Teste independente** Com uma execução ativa de teste, fechar a janela e reabri-la, e sair do
app exercitando as três escolhas, observando a continuidade do processo e a evidência
disponível.

**Cenários de aceite**

1. **B18** Fechar a janela com execução ativa mantém o app e o acompanhamento na bandeja do
   sistema, sem afetar a execução. Reabrir a janela retoma o acompanhamento no estado atual.
2. **B19** Sair do app com execução ativa apresenta a escolha entre deixar rodando, solicitar
   parada segura e aguardar, ou cancelar. Cancelar mantém o app aberto e a execução continua.
3. **B20** Escolher deixar rodando encerra o app e a execução continua sob gestão do
   EvoHarness. O app preserva a identidade da rodada para impedir outro início enquanto
   a atividade for verificável e recuperar o acompanhamento na próxima abertura.
4. **B21** Escolher solicitar parada segura e aguardar, sem o resultado se confirmar como
   verificável, faz o app não afirmar sucesso, mostrar o estado não verificado e voltar à
   escolha — o usuário pode então deixar rodando e encerrar ou cancelar a saída.

### História 4 · Reabrir o app e recuperar o estado real (P2)

Como usuário que retornou à máquina, quero reabrir o app e obter o estado real da execução que
deixei rodando, para retomar o acompanhamento ou conferir o resultado, sem que o app afirme o
que não pode verificar.

**Prioridade** A recuperação do estado real completa o ciclo de continuidade. Dependendo da
saída da História 3, é validada em seguida, mas é obrigatória para o aceite.

**Teste independente** Deixar uma execução de teste rodando ao sair do app (ou iniciar uma
execução fora do app) e reabri-lo nos três estados possíveis: ainda ativa e verificável,
resultado terminal verificável e verificação inconclusiva.

**Cenários de aceite**

1. **B22** Ao reabrir, se a execução conhecida ainda for ativa e verificável, o app retoma o
   acompanhamento normalmente.
2. **B23** Ao reabrir, se houver um resultado terminal verificável (concluída, falha ou
   interrompida), o app mostra o resultado no histórico da execução correspondente, sem
   afirmar atividade.
3. **B24** Ao reabrir, se a verificação for inconclusiva, o app exibe o estado como
   indisponível e só retoma o acompanhamento quando houver evidência verificável.

### Casos-limite

- Uma parada solicitada em uma fronteira de tarefas se aplica no próximo ponto seguro do
  EvoHarness, e o resultado indica quais tarefas concluíram antes da parada.
- Se o caminho de um projeto ficar inacessível durante a execução ativa, o acompanhamento
  segue com a evidência disponível e mostra estado indisponível quando a evidência deixar de
  ser verificável. A execução permanece sob gestão do EvoHarness.
- Evidências conflitantes de execução ativa que o contrato não conseguir resolver resultam em
  estado indisponível para as execuções afetadas, sem bloqueio indevido de outros projetos.
- Se a execução terminar com resultado verificável enquanto o diálogo de saída estiver
  aberto, o app atualiza a escolha e não oferece mais ações sobre a execução encerrada.
- Em projeto no modo Skill, a execução de tarefas pela CLI permanece indisponível com
  indicação explícita (entrega 001). Uma execução ativa verificável em modo Skill conta para o
  limite de uma execução ativa. Parada e retomada pelo app exigem contrato verificável com o
  EvoHarness e, sem ele, o app oferece apenas o acompanhamento verificado.

## Requisitos

### Requisitos funcionais

| ID | Obrigação | Origem | Aceite |
| --- | --- | --- | --- |
| RF-01 | Usar o perfil global por padrão em projetos novos, copiar os valores globais vigentes na primeira ativação do perfil local e manter os valores locais independentes ao alternar o escopo ativo e ao reabrir o app, identificando o escopo em uso na interface. | MEL-03.3, princípio IV, 001 RF-10 | B01, B02 |
| RF-02 | Apresentar antes do início um resumo da configuração com o valor efetivo, a origem e o encaminhamento de cada opção, respeitando a precedência das opções explícitas sobre a configuração do projeto e os padrões. | MEL-03.3, fluxo de execução | B03 |
| RF-03 | Detectar as flags compatíveis da CLI instalada e explicá-las com significado e efeito na rodada, incluindo timeout e estendimento de timeout e, quando a CLI os expuser, calibração automática e pausa entre tarefas. | MEL-03.3, princípio II, MEL-02.1, MEL-05 | B04, B09, B10 |
| RF-04 | Validar parâmetros e dependências antes do início, bloqueando com explicação e sem invocar a CLI em valores inválidos, dependências ausentes ou combinações incompatíveis. | MEL-03.3, princípio II | B05 |
| RF-05 | Manter preservadas e sinalizadas como inativas as opções incompatíveis com a CLI instalada, excluídas do resumo encaminhado e da invocação, e re-verificá-las quando a compatibilidade mudar, com reativação somente por ação explícita do usuário. | MEL-03.3, princípios II e IV, 001 RF-16 | B06, B11 |
| RF-06 | Não encaminhar opções sem verificação quando a compatibilidade não puder ser verificada e só iniciar execução com a CLI utilizável, explicando o bloqueio caso contrário. | Princípio II, 001 RF-03 | B07 |
| RF-07 | Exibir a prévia do comando com segredos ocultos, permitir gerá-la sem iniciar a execução e só iniciar após confirmação explícita do usuário sobre a prévia. | MEL-03.3, princípio IV | B08 |
| RF-08 | Quando a CLI expuser a calibração automática, oferecer a opção na configuração e indicar explicitamente na prévia que um tempo explícito (`--timeout` ou `--extend-timeout`, inclusive `0`) suspende a calibração naquela rodada. | MEL-03.3, MEL-02.1, princípio II | B09 |
| RF-09 | Quando a CLI expuser a pausa entre tarefas, oferecer a opção com as validações do contrato (segundos inteiros, `0` desativa, negativos rejeitados) e indicar na prévia o efeito no lote, sem pausa em tarefa única, no fim do lote ou com `--plan-only`. | MEL-03.3, MEL-05, princípio II | B10 |
| RF-10 | Admitir no máximo uma execução ativa por vez entre todos os projetos cadastrados, bloquear novas execuções enquanto houver uma ativa e oferecer acesso ao acompanhamento da execução ativa. | MEL-03.4, princípio III | B12 |
| RF-11 | Acompanhar a execução apenas com evidência verificável, mostrando tarefa atual, etapa, tentativas e resultados observados, e apresentando como indisponível o dado sem evidência. | MEL-03.4, princípio II, 001 RF-05 | B13 |
| RF-12 | Delegar a parada segura ao EvoHarness e aguardar o resultado verificável — tarefa ativa com estado `INTERRUPTED`, lote interrompido, aprovações anteriores preservadas e tarefa interrompida pendente — antes de marcar a parada como concluída. | MEL-03.4, princípio III, fluxo de execução | B14, B16 |
| RF-13 | Não marcar como concluída uma parada sem resultado verificável, exibindo o estado não verificado com as informações disponíveis. | Princípios II e III | B15, B21 |
| RF-14 | Permitir que a parada segura interrompa a pausa entre tarefas de um lote sem iniciar a próxima tarefa, quando a CLI instalada aplicar a pausa. | MEL-03.4, MEL-05, princípio III | B16 |
| RF-15 | Delegar a retomada ao EvoHarness a partir do ponto de trabalho e confirmar pelo resultado verificável antes de relatar a retomada. | MEL-03.4, princípio III | B17 |
| RF-16 | Fechar a janela mantendo o app e o acompanhamento na bandeja do sistema sem afetar a execução, e retomar o acompanhamento ao reabrir a janela. O fechamento da janela não encerra o app nem a execução. | MEL-03.4, princípio III | B18 |
| RF-17 | Ao sair do app com execução ativa, oferecer a escolha entre deixar rodando, solicitar parada segura e aguardar, ou cancelar, com os desfechos: encerrar com a execução continuando, encerrar somente após o resultado verificável da parada, ou manter o app aberto. | MEL-03.4, princípio III | B19, B20, B21 |
| RF-18 | Ao reabrir o app, verificar o estado real disponível antes de retomar o acompanhamento: retomar quando a execução for verificavelmente ativa, mostrar o resultado terminal verificável e exibir indisponibilidade quando a verificação for inconclusiva. | MEL-03.4, princípio III, 001 RF-05 | B22, B23, B24 |
| RF-19 | Ocultar segredos no resumo, na prévia, no acompanhamento e nos diagnósticos desta entrega, mantendo o aviso de que os arquivos locais podem conter valores em texto plano. | MEL-03.3, princípio IV, 001 RF-15 | B08 |
| RF-20 | Disponibilizar a entrega em Windows e Linux, com português do Brasil por padrão e opção de inglês. | Princípio VI | CS-07 (B25) |

### Entidades principais

- **Execução** · Rodada de tarefas de um projeto com estado, resultado e histórico, ativa ou
  terminada, sustentada por evidência.
- **Configuração de execução** · Conjunto de opções que compõem a invocação, com valor
  efetivo, origem e estado ativo ou inativo.
- **Prévia de comando** · Representação da invocação a ser feita, com segredos ocultos e
  sujeita a confirmação explícita.
- **Evidência de execução** · Informação verificável que sustenta estado, resultado ou parada
  de uma execução (estende a entidade da entrega 001).
- **Parada segura** · Solicitação de parada delegada ao EvoHarness, com resultado verificável
  que preserva o progresso.
- **Bandeja do sistema** · Canal que mantém o app e o acompanhamento com a janela fechada.

## Critérios de sucesso

- **CS-01 (B01–B04)** A preparação passa nos quatro cenários de perfil, resumo e explicação
  de flags, com os valores, as origens e os encaminhamentos corretos.
- **CS-02 (B05–B07)** Os três cenários de falha de preparação passam: parâmetro inválido,
  dependência ausente, combinação incompatível ou CLI não verificável bloqueiam o início
  com explicação. Opções armazenadas incompatíveis ficam inativas, fora da invocação, com
  valores preservados.
- **CS-03 (B08–B11)** Os cenários de prévia e opções condicionais passam: segredos ocultos na
  prévia, calibração e pausa conforme o contrato quando disponíveis, tempo explícito
  suspendendo a calibração e mudança de compatibilidade preservando valores.
- **CS-04 (B12–B14, B16, B17)** Os cenários de execução passam: no máximo uma execução ativa,
  acompanhamento com evidência, parada segura verificável (inclusive durante a pausa) e
  retomada delegada com confirmação.
- **CS-05 (B15, B21)** Os cenários de resultado não verificado passam: a parada não é marcada
  como concluída e a saída inconclusiva volta à escolha.
- **CS-06 (B18–B20, B22–B24)** Os cenários de continuidade passam: bandeja com a janela
  fechada, as três escolhas de saída e a recuperação do estado real ao reabrir, incluindo a
  indisponibilidade quando inconclusivo.
- **CS-07 (B25)** Em Windows e Linux, os fluxos críticos desta entrega — parada segura,
  recuperação após reabertura, proteção de segredos e confirmação de alterações — passam com
  testes dos contratos da CLI e evidência por cenário. A primeira abertura usa português do
  Brasil e permite selecionar inglês.

## Premissas e limites

- A entrega depende da primeira entrega (001): projetos cadastrados, modos CLI e Skill,
  perfis global e local e persistência local em YAML com versão de esquema.
- Em projeto no modo Skill, a execução de tarefas pela CLI permanece indisponível com
  indicação explícita. Esta entrega não adiciona capacidade de execução no modo Skill além do
  acompanhamento verificável já previsto na entrega 001.
- A calibração automática (MEL-02.1) e a pausa entre tarefas (MEL-05) são apresentadas
  somente quando a CLI instalada as expuser. Os valores e comportamentos dessas opções
  seguem o contrato da CLI.
- O painel completo de acompanhamento — dashboard, linha do tempo, histórico e métricas —
  pertence a MEL-03.5. Esta entrega garante o acompanhamento do estado da execução ativa, a
  indicação de indisponibilidade e as ações de controle (parada e retomada).
- O protocolo interno de IPC, a biblioteca de interface, os mecanismos nativos de bandeja e o
  empacotamento serão definidos no plano.
- O documento `EvoHarness-App-Requisitos-Detalhados.md` é a referência do backlog, mas sua
  cópia não está disponível no workspace. Esta especificação se baseia no backlog (MEL-03.3,
  MEL-03.4, MEL-02.1 e MEL-05), no fluxo de execução, no AGENTS.md, na constituição e na
  entrega 001.

## Fontes

- [Backlog do EvoHarness](../../docs/backlog-de-melhorias.md) — MEL-03.3, MEL-03.4, MEL-02.1 e MEL-05.
- [Fluxo de execução](../../docs/fluxo-de-execucao.md) — precedência de opções, interrupção com estado `INTERRUPTED` e consulta de capacidades.
- [AGENTS.md](../../AGENTS.md).
- [Constituição do EvoHarness Desktop](../../.specify/memory/constitution.md) — princípios I, II, III, IV e VI.
- [Especificação da primeira entrega](../001-cadastro-perfis-locais/spec.md) — perfis, modos, persistência e evidência de execução.
- `EvoHarness-App-Requisitos-Detalhados.md` — referenciado pelo backlog (versão 1.0 de 2026-12-05); cópia não disponível no workspace.
