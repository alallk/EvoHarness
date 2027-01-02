# Diário de comandos

O EvoHarness associa início e resultado por identificador na versão 1 do diário. Uma operação sem fim registrado aparece como `incomplete`. Os horários usam UTC e a duração usa relógio monotônico.

Cada projeto tem uma pasta identificada pelo resumo do caminho em `~/.evoharness/commands/`. A cada início o EvoHarness mantém as 20 execuções mais recentes do projeto. Ao atingir 8 MiB, registra o limite e interrompe a coleta. A última entrada pode exceder o limite. A indisponibilidade do diário não impede a execução.

O EvoHarness mascara padrões conhecidos de segredo e caminhos absolutos, limita o texto e não copia o ambiente. Evite incluir dados sensíveis em tarefas, comandos ou mensagens livres. A filtragem não reconhece todo conteúdo confidencial. Proteja a pasta como os arquivos do projeto.

## O que entra no diário

A execução de `evoharness run` registra a entrada da CLI, as chamadas do agente, as validações e as operações Git do verificador e do isolamento. A prévia da Web continua separada e não inicializa uma execução. A lista de comandos autorizados continua valendo. A recusa aparece como `blocked`, sem código de saída.

A chamada registra o comando após a montagem, com caminhos mascarados e marcadores `{prompt}` ou `{prompt_file}`. O texto sanitizado da instrução aparece separadamente. O identificador compara o conteúdo sanitizado sem depender do caminho do arquivo temporário. A etapa distingue planejamento, escrita de testes, investigação e implementação. Comandos internos de ferramentas do agente não são inferidos. Saídas Git extensas como conteúdo de arquivos e diferenças são omitidas.

## Interpretar o resultado

O código de saída pertence ao processo. O evento `decision` informa se a etapa passou ou foi recusada, os critérios, a origem da falha da suíte quando conhecida e os arquivos da candidata quando disponíveis. Um processo com código zero pode produzir uma alteração que falha no teste de aceite. Compare a etapa e a tentativa. Um registro `passed` de planejamento não aprova a tarefa.

A saída padrão e a saída de erro são coletadas separadamente. A resposta do agente aparece na saída padrão. O texto é limitado a 6.000 caracteres por campo e as listas a 100 itens. Um valor nulo indica dado indisponível. O código 124 identifica limite de tempo. `cancelled` indica cancelamento observado. Um encerramento abrupto pode deixar o registro incompleto.

## Consultar pela CLI

Na raiz do projeto, execute `evoharness commands` para listar identificadores do mais recente ao mais antigo. Substitua `ID` por um deles e use a fase e a tarefa registradas.

```sh
evoharness commands --run ID
evoharness commands --run ID --task T001 --phase implementation --attempt 2
evoharness commands --run ID --task T001 --compare 1 2
```

Use `--repo` para indicar outra raiz. A comparação alinha as chamadas por tarefa, etapa, tipo e ordem dentro do tipo. Cada campo alterado mostra o valor anterior e o posterior. Uma chamada inserida pode deslocar as seguintes do mesmo tipo. A decisão indica em `next` a próxima operação observada na tarefa, quando há registro.

## Consultar na Web

Abra **Comandos e resultados** na execução. Escolha a tarefa, a etapa e a tentativa. O seletor de registros mostra a sequência, o resultado e a duração. Abra um registro para ler a instrução e os canais de saída. Use **Atualizar** para consultar uma execução em andamento. Após reconectar, reabra a mesma execução.

**Comparar com a tentativa** usa a tentativa anterior disponível da mesma tarefa e etapa. As colunas ficam empilhadas no celular. **Copiar dados filtrados** consulta novamente o servidor. Se o navegador restringir a área de transferência, copie a seleção manualmente.

A Web associa o diário ao identificador de cada nova execução iniciada pelo backend. A rota `POST /v1/commands` recebe `project` e `run`. Para ler um registro ou comparar sua etapa, envie o identificador do registro em `detail` ou `compare`. A consulta exige sessão válida e autorização para o projeto e a execução. A Web não importa execuções antigas nem permite executar novamente o texto exibido.

```mermaid
flowchart TD
  A[Selecionar execução] --> B{Sessão, projeto e execução autorizados?}
  B -->|Não| C[Recusar consulta]
  B -->|Sim| D[Ler diário local]
  D --> E{Sessão e projeto continuam autorizados?}
  E -->|Não| C
  E -->|Sim| F[Responder com resumo, detalhe ou diferenças]
  F --> G[Exibir texto filtrado]
  G -->|Atualizar, abrir, comparar ou copiar| B
```

O evento `batch` registra até 100 pares de tarefa e resultado final da CLI. A indicação de interrupção considera o lote inteiro.

## Simular uma decisão

Na raiz do projeto, use `evoharness commands --simulate ID`. Use o nome do arquivo de `.harness/runs` sem a extensão `.json`. Para selecionar uma tarefa e simular uma pausa depois de 30 minutos ativos, acrescente `--task T017 --active-limit 1800`. A simulação usa somente os registros já gravados. Não chama agentes nem aplica alterações.

`after_attempt` identifica a primeira intervenção antes de outra tentativa. `observed_active_seconds` soma o tempo registrado de agente e validações, sem espera do operador. Durações ausentes não entram na soma. `observed_later_seconds` é o tempo registrado após essa decisão hipotética. Uma nova estratégia também custa tempo. O resultado não prevê a aprovação nem mede economia real.

Em cada decisão nova, `rule` registra o motivo conhecido e `evidence` inclui até 20 critérios com três nomes de casos por critério. Consulte `next` para distinguir a próxima ação observada de uma orientação. Se não há evento posterior, a próxima ação permanece indisponível.

Quando o EvoHarness solicita restauração e há registro da árvore anterior na mesma tarefa, a decisão mostra a tentativa preservada, etapa, arquivos registrados e transições dos critérios. O diário registra a intenção antes da restauração. Confira o estado efetivo no projeto. A consulta não troca arquivos nem oferece recuperação arbitrária de árvores.

<a id="mel-54"></a>

## MEL-54 · Linha do tempo de comandos na Web

**Implementada em `1.54.0`.** Exibe a linha do tempo de comandos na Web. Em **Comandos e resultados**, abra **Linha do tempo**, filtre tarefas ou falhas e expanda as saídas. A Web lê páginas de 100 eventos e consulta execuções abertas a cada 2,5 segundos. O diário transmite linhas completas filtradas até o limite de captura e associa a saída final ao comando. Passaram 32 verificações da CLI e três da Web, incluindo tela de 360 px e autorização.

A proposta permite reconstruir uma execução do primeiro ao último comando e descobrir qual saída antecedeu uma falha, sem abrir cada registro separadamente. Prioridade P0, após o [contrato de eventos da MEL-55](eventos-de-execucao.md#mel-55). A [MEL-56](eventos-de-execucao.md#mel-56) automatiza a recuperação após queda de conexão. As etapas seguem a ordem abaixo.

| Etapa | Depende de | Resultado esperado e critério de aceite |
| --- | --- | --- |
| MEL-54.1 | MEL-55 | Registrar em sequência o início, os trechos de saída e o fim de cada comando observado pelo EvoHarness. Associar cada evento ao comando por identificador. Testar comandos simultâneos com horários iguais e término em ordem inversa. |
| MEL-54.2 | MEL-54.1 | Permitir ao usuário autorizado percorrer todo o histórico disponível por execução e acompanhar eventos novos. Paginar e atualizar manualmente sem lacunas nem duplicação. Interromper o acesso após revogação. Preservar a ocultação de segredos e indicar dados truncados, omitidos ou expirados. |
| MEL-54.3 | MEL-54.2 | Exibir na Web, do mais antigo ao mais recente, horário, tarefa, etapa, tentativa, comando, saída padrão (`stdout`), erros (`stderr`), duração, código de saída e decisão. Permitir expandir todas as saídas, filtrar por tarefa e falha e voltar ao fim sem perder a posição de leitura. Validar no celular e no computador, ao vivo e após a conclusão. |

Distinguir comando em andamento, comando sem saída e registro sem resultado. Exibir a ordem de captura quando os fluxos se intercalarem. Nos diários antigos, mostrar apenas a sequência e as saídas disponíveis. Sinalizar os limites de coleta sem inventar comandos internos do agente ou recuperar conteúdo descartado.

## Consultar a sequência capturada

Na raiz do projeto, execute `evoharness commands` e use um dos identificadores em `evoharness commands --run ID --events`. O JSON de versão 1 informa a ordem em `sequence`, o identificador em `event_id` e a origem em `parent`. Para diários antigos, `legacy` indica sequência reconstruída pela posição. O campo `gap` informa indisponibilidade, limite ou inconsistência.

A linha do tempo tenta se reconectar a cada 2,5 segundos quando a rede falha. A consulta usa a última sequência recebida e não inicia nem retoma a tarefa. Se o histórico desaparecer, a Web limpa os dados e sinaliza a lacuna.

## Entender o próximo passo

A CLI e a Web consultam o mesmo evento `state` nas execuções isoladas. O campo `action` vale `wait` durante o processamento, `answer` para uma pergunta, `inspect` para revisar uma interrupção ou bloqueio, `review_resume` para conferir uma retomada e `none` após concluir. Consulte as decisões da mesma tarefa e tentativa para ver critérios e evidências. Somente a CLI local permite informar comandos livres ou inspecionar arquivos fora do projeto. O backend exige autorização e operações predefinidas.

Na linha do tempo, consulte **Consumo por etapa**. O total é o intervalo entre os registros extremos, incluindo lacunas entre chamadas. Os tempos de agente e validação podem se sobrepor. O saldo considera a janela atual da tarefa indicada. Os totais de tokens e custo incluem apenas as decisões com dados informados. O tamanho do prompt em caracteres não mede a ocupação interna do modelo.

Para investigar um resultado na Web, abra **Linha do tempo** e use **Evento anterior**, **Reproduzir** ou **Próxima falha**. O navegador usa apenas o histórico recebido. **Voltar ao presente** restaura a visão atual.

Quando houver outra execução do projeto, selecione **Outra execução** na linha do tempo e escolha **Comparar execuções**. Expanda uma decisão e use **Ver evento** para abrir o histórico no ponto correspondente. Registros antigos podem não conter a base ou o modelo.

## Métricas da rodada

No arquivo `.harness/run_log.json`, use `metrics.command_run` para consultar os horários dos comandos. A versão 1 de `metrics.phases` ordena as tentativas por `sequence`. O campo `parent` identifica a tarefa original e `task` inclui atividades internas. O campo `status` resume a tarefa e `passed` indica o resultado da tentativa. A duração usa segundos. Ausência de evidência aparece como `null`. O leitor `core.telemetry.phase_metrics` também aceita arquivos antigos.

## Comparar o contexto

No projeto, execute `evoharness audit --history` e abra `.harness/history-audit.md`. Cada par mostra os IDs, os resultados e a diferença de caracteres do primeiro cartão por atividade e fase. O EvoHarness separa modelos, contratos e limites efetivos diferentes. O pareamento segue a ordem das rodadas em cada modo e não comprova ganho de qualidade. As fases instrumentadas gravam `started_utc`, `ended_utc` e `elapsed_sec` mesmo sem diário de comandos. Fases sem medição permanecem com valores nulos.

Em `metrics.statistics_sec`, consulte por fase o número de amostras, a mediana, o percentil 90 e os timeouts do agente e das verificações. Quando há várias verificações e o tempo esgotado não pode ser atribuído a uma delas, o evento fica em `validation:unknown` e o conjunto ambíguo fica fora dos percentis.
