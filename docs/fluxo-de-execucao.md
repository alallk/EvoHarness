# Fluxo de execução de tarefas com modelos pequenos

O EvoHarness divide o trabalho em etapas, chama o agente e verifica o resultado de cada etapa. Este guia descreve o que a CLI faz hoje e apresenta, ao final, as propostas para sessões curtas e decomposição de tarefas.

## Escopo

O fluxo serve para tarefas avulsas, listas de tarefas e Spec Kit. O agente e o modelo são escolhidos pela configuração da execução. As verificações usam os comandos e as ferramentas nativas do projeto.

Com `--speckit`, o Evo assume a implementação e a validação. O agente padrão do usuário continua responsável pelas demais etapas do Spec Kit. Depois da aprovação, o Evo marca os checkboxes da tarefa no `tasks.md` da feature e preserva o restante do documento.

Para manter verificações auxiliares no mesmo documento, use um título como `## Checklist de conformidade constitucional`, `## Checklist auxiliar` ou `## Compliance Checklist`. O EvoHarness ignora os checkboxes sem ID dessa seção até o próximo título ou tarefa com ID. Use um novo título para iniciar a lista de tarefas. Na estrutura agrupada, um checkbox fora de uma tarefa ou seção auxiliar continua inválido no modo estrito.

Durante a leitura do checklist, itens de legenda como `- [P]`, `- [Story]` e `- [US1]` ficam fora da seleção. O modo não interativo continua rejeitando checkboxes malformados com o número da linha.

## Consulta de capacidades da CLI

Use `evoharness --version` para ver a versão da CLI que você está executando. O Desktop e outras integrações usam `evoharness capabilities --json` para saber quais operações essa CLI aceita.

No JSON, `product` identifica o aplicativo e `contract_version` indica a versão do formato da resposta. A lista `capabilities` inclui `reset-repo:1` para a reinicialização local e `init-repo:1`. Este último identificador informa que a CLI aceita `evoharness init --repo <caminho>`, o comando que inicializa o EvoHarness no projeto indicado. O sufixo `:1` identifica a versão dessa capacidade.

As duas consultas podem ser executadas em qualquer diretório. A inicialização do projeto acontece quando alguém executa `init`.

```mermaid
flowchart LR
    A["capabilities --json"] --> B["Ler a versão do checkout ou pacote instalado"]
    B -->|"Consulta de capacidades"| C["Emitir identidade e capacidades em JSON"]
    D["--version"] --> B
    B -->|"Consulta de versão"| E["Emitir nome e versão em texto"]
```

## Perfis por etapa

Na raiz de um projeto inicializado, execute `evoharness configure`. A CLI identifica a raiz Git, mostra o YAML e pergunta qual ferramenta usar. Use `--locale en` para a entrevista em inglês. Pressione Enter para aceitar o padrão, digite `/back` para voltar ou `/cancel` para sair. Na prévia, somente `yes` confirma a escrita. O assistente não inicia tarefas.

```mermaid
flowchart TD
    A[Selecionar projeto] --> B[CLI lê configuração e consulta versão do OpenCode]
    B --> P[Contar perfis por etapa e identificar pastas]
    P -->|--languages| LANG[Escolher idiomas por finalidade]
    LANG --> D
    P --> C[Escolher ferramenta, perfis, modelos e regressão]
    C --> D[CLI valida respostas e apresenta prévia]
    D -->|Voltar| P
    D -->|Cancelar| E[Encerrar sem gravar]
    D -->|Aplicar| F{Revisão ainda válida?}
    F -->|Não| B
    F -->|Sim| G[Salvar cópias e gravar mudanças]
    G -->|Erro| H[Restaurar arquivos escritos que continuam intactos]
    G -->|Sucesso| I[Revisar perfis e executar diagnóstico]
```

Com OpenCode v2, escolha `opencode` e ative cada etapa desejada com `enable`. A primeira pergunta mostra quantas etapas têm perfil próprio. Por exemplo, `1/3` com apenas `evo-qa` indica que faltam dois papéis. Se o comando atual usa OpenCode e faltam perfis, o assistente sugere `opencode` e oferece ativar os ausentes. Escolha `keep` para manter os comandos atuais. O contador reflete os comandos configurados. Confira os arquivos disponíveis com `--check`.

O assistente procura pastas de produto como `src`, `app`, `lib`, `server`, `public` e `packages`. Para testes, procura `tests` e subpastas convencionais. A primeira candidata vira a sugestão. Se nenhuma existir, os padrões são `src` e `tests`. Confira se o destino do critério cabe na pasta selecionada. Cada comando gerado usa `--standalone`. Para um modelo específico, informe `provedor/modelo`. Deixe vazio para usar o padrão do OpenCode. A consulta de versão não confirma disponibilidade, localização ou preço do modelo. Confira o provedor antes de enviar código.

| Campo no YAML | Perfil local | Edição permitida por padrão |
| --- | --- | --- |
| `planning_agent_cmd` | `evo-planner` | Nenhuma durante planejamento e investigação |
| `test_agent_cmd` | `evo-qa` | `tests/` |
| `agent_cmd` | `evo-developer` | `src/`, com regras de proteção de testes e especificações |

O assistente grava as opções em `.harness/config.yaml` e os perfis em `.opencode/agents/`. Escolha a pasta de produto que atende à tarefa. Uma pasta como `public/` fica fora do padrão `src/`. O adaptador restringe ferramentas, incluindo o shell. As regras locais dependem do OpenCode e não garantem isolamento do sistema de arquivos. Comandos personalizados têm suas próprias políticas.

Se já existir um perfil diferente, mantenha o atual, use o sufixo `-local` ou autorize a substituição. Para desfazer uma substituição, copie o arquivo da pasta de backup informada para o mesmo caminho relativo na raiz, depois de revisar edições posteriores. Proteja os backups, que podem conter credenciais do YAML. Revise e faça commit dos perfis para disponibilizá-los em novas worktrees. Confira `git status --short` antes de executar `evoharness run --speckit --isolated` em projetos Spec Kit.

### Ferramentas do OpenCode

O EvoHarness limita o catálogo de ferramentas nas chamadas gerenciadas de `opencode run --standalone` com os perfis abaixo, inclusive variantes `-local`. Na CLI `1.1.0`, o adaptador fornece ao servidor privado um plugin temporário pela variável `OPENCODE_CONFIG_CONTENT`. O plugin usa a [transformação de ferramentas do OpenCode](https://opencode.ai/docs/build/plugins/server#tools). A CLI conserva os comandos e remove os arquivos temporários ao terminar a chamada.

| Perfil | Ferramentas mantidas quando disponíveis |
| --- | --- |
| `evo-planner` | `read`, `glob`, `grep` |
| `evo-qa` e `evo-developer` | As três de leitura e `edit`, `write`, `patch` |

A filtragem reduz o que o modelo vê. As permissões do perfil continuam valendo para cada caminho. O filtro não concede permissões. O servidor precisa aceitar a transformação, verificada no OpenCode `2.5.1`. O adaptador preserva uma variável `OPENCODE_CONFIG_CONTENT` já definida. Nesse caso, em comandos externos, sessões retomadas, sandbox ou falha do servidor privado, o EvoHarness não garante a ocultação. Confira as permissões com `evoharness configure --check`.

### Idiomas do projeto

Na raiz de um projeto inicializado, execute `evoharness configure --languages` para revisar os idiomas da CLI e do agente. Enter mantém a escolha exibida. Use `/back` ou `/cancel` antes de gravar. Revise as diferenças e confirme com `yes`. O assistente preserva os comandos do projeto e cria uma cópia antes de alterar a configuração.

```yaml
locale: pt-BR
agent_language:
  working: en
  documentation: pt-BR
  code: project
```

| Campo | Efeito | Valores |
| --- | --- | --- |
| `locale` | Mensagens da CLI e explicações do agente ao usuário | `pt-BR`, `en` |
| `working` | Idioma solicitado para o trabalho técnico, inclusive planejamento e investigação | `en`, `pt-BR` |
| `documentation` | Novos comentários e documentação | `pt-BR`, `en`, `project` |
| `code` | Novos identificadores sem grafia especificada | `project`, `en`, `pt-BR` |

O exemplo mostra os valores padrão. `project` segue as convenções existentes. O EvoHarness orienta o agente a preservar os símbolos, literais, nomes de testes, arquivos e chaves de contratos, inclusive acentos e maiúsculas. Por exemplo, `Sector.tematica` mantém as duas grafias. A instrução não controla o raciocínio privado do modelo e não traduz as mensagens emitidas por programas externos.

Para usar o contrato JSON versão `1`, consulte `evoharness configure --languages --json`. Salve as respostas em `idiomas.json` com as chaves planas `locale`, `working`, `documentation` e `code`. Execute `evoharness configure --languages --json --answers idiomas.json` para ver a prévia. Repita o comando com `--apply --revision REVISAO` usando o valor de `revision` da prévia. A CLI valida as respostas e recusa uma revisão desatualizada. O procedimento dispensa o Desktop e chamadas ao modelo.

### Configuração sem diálogo

Salve as respostas abaixo em um arquivo JSON fora do projeto. No terminal do projeto, execute `evoharness configure --answers ../respostas.json` para revisar. Acrescente `--apply` para gravar. O exemplo requer OpenCode v2.

```json
{"tool":"opencode","planning":"enable","test":"enable","implementation":"enable","test_dir":"tests","product_dir":"src"}
```

A capacidade `configure-profiles:1` anuncia o contrato do assistente. O Desktop consulta `configure --json` e envia as respostas pela entrada padrão com `--answers -`. Para gravar, repete as respostas com `--apply --revision <revisão>`. Se algum arquivo monitorado mudou, reabra o assistente e revise novamente.

Use `evoharness configure --check` para consultar regras locais, arquivos ausentes e restrições sem chamar um modelo. A seção `last_refusals` exibe evidências de `.harness/run_log.json`. Cada tentativa pode registrar `permission_events` com tarefa associada pelo relatório, fase, perfil, operação, caminho e orientação. O campo `rule` indica a última regra local compatível no perfil lido durante a tentativa. Políticas externas e regras globais podem produzir outra decisão.

Para sessões que o EvoHarness gerencia, o adaptador consulta em modo somente leitura os eventos de recusa da mesma sessão em `session_part`, no banco local do OpenCode em `$XDG_DATA_HOME/opencode/opencode.db` ou `~/.local/share/opencode/opencode.db`. A consulta seleciona ferramenta e caminho. Se o banco ou o formato estiver indisponível, o adaptador procura esses dados na saída do agente. Sem evidência, o relatório deixa o caminho ou a regra como `null`. Registros antigos só permitem recuperar a contagem. Verifique o destino e a fase antes de mudar permissões. Use `evoharness configure --metrics` para agrupar as chamadas registradas em `.harness/runs/` por etapa, perfil e modelo. Cada grupo divide as tentativas e a duração acumulada pelas aprovações. O modelo reportado tem preferência sobre o configurado. Tokens e custo requerem uma linha JSON com `usage.tokens` e `usage.cost` na saída do agente. Valores ausentes ou divisão sem aprovações aparecem como `null`. Compare custos na mesma unidade.

## Fluxo implementado na CLI

A CLI usa `Atividade [ID]` para identificar a tarefa ou o critério durante a preparação do contexto, a chamada do agente e a validação. Nas tarefas isoladas, também indica a criação da worktree, o commit, a integração de mudanças e a atualização da fonte de tarefas. As mensagens de espera mostram a data e a hora locais no formato `DD/MM/AAAA HH:MM:SS`, antes da ação em andamento, e o tempo decorrido em segundos.

Antes de criar a worktree isolada, a CLI verifica se a árvore de trabalho do Git está limpa. Se houver alterações locais, a saída de bloqueio identifica a branch e o repositório, lista até 20 registros do Git e orienta o usuário a revisar o status e guardar as mudanças.

### Proteção do checkout principal

Na versão `0.42.0`, o EvoHarness valida a representação que o Git produz na worktree isolada. Antes da validação final, ele recria os arquivos regulares alterados a partir da árvore candidata usando um índice temporário. Isso aplica as regras locais do Git, inclusive a conversão entre LF e CRLF. O diário em `.harness/state/` lista em `checkout_changed` os caminhos cujos bytes mudaram. Se o aceite passar apenas antes da conversão, o EvoHarness bloqueia a integração. Verifique a saída do runner e a formatação dos caminhos indicados. A conversão por si só não prova a causa da falha.

### Horário no terminal

Durante `evoharness run`, cada linha de atividade recebe a data e a hora local no formato `[DD/MM/AAAA HH:MM:SS]`. Por exemplo, `[29/12/2026 07:58:24] [EvoHarness] [objetivo] Verificando se o aceite detecta a ausência de PlayerInputFrame.bitmask em src/shared/tipos/salao.ts.` O horário indica quando a CLI imprimiu a mensagem. Os avisos periódicos usam o horário já registrado pelo núcleo e continuam mostrando o tempo decorrido.

A CLI também identifica os horários em mensagens do agente e da retomada. A prévia `--plan-only`, o contrato JSON e os registros UTC do diário mantêm o formato anterior. Nenhuma chave de configuração é necessária.

### Arquivos omitidos na implementação

Quando o agente declara somente parte do diff acumulado numa implementação isolada, o EvoHarness usa o Git para conferir a omissão. A resposta precisa indicar `alteracao_aplicada`, declarar pelo menos um arquivo e não conter caminhos extras nem duplicados. Cada arquivo omitido precisa estar no escopo explícito de `allowed_paths` ou permanecer idêntico à candidata preservada da etapa. Arquivos removidos, links, testes e caminhos protegidos não são recuperados por essa regra.

A CLI registra os caminhos recuperados em `attempts[].reconciled_paths` e executa os testes de aceite e os demais controles. Em caso de divergência sem evidência suficiente, o agente recebe os caminhos do diff para corrigir a declaração.

### Recuperação de erros na criação do teste

Na execução isolada, se o teste não conseguir executar, o EvoHarness preserva o arquivo e usa as tentativas restantes de `test_first` para corrigir o problema. Consulte `failure_occurrence` em `results[].attempts[]` no arquivo `.harness/run_log.json`. O contador considera erros de execução consecutivos na mesma rodada e desconsidera variações do diretório temporário, horários no início das linhas e duração TAP. A mudança do diagnóstico reinicia a contagem. Alterar apenas um comentário sem mudar o erro não comprova progresso.

| Ocorrência | Orientação para a próxima chamada, se houver saldo |
| --- | --- |
| Primeira | Corrigir o erro indicado pelo runner no teste preservado. |
| Segunda | Conferir as chamadas e os argumentos nas linhas citadas pelo runner. |
| Terceira | Refazer a preparação com um caso mínimo do projeto, mantendo cenários, nomes e asserções. |
| Quarta em diante | Buscar exemplos nos outros testes disponíveis e comparar como registram cenários e carregam dados. |

O EvoHarness continua automaticamente dentro de `--max-retries`. Nenhuma repetição autoriza editar o produto antes da validação do teste. Se o novo teste falhar pelo comportamento ausente, a implementação pode começar. Se o saldo acabar sem essa evidência, a tarefa fica pendente. Confira a saída original em `error_output`.

### Finais de linha no teste de aceite

A partir da versão `1.1.0`, o EvoHarness orienta o agente de testes a aceitar LF (quebra de linha simples) e CRLF (retorno de carro seguido de quebra de linha) ao ler texto, exceto quando o contrato exigir uma representação específica.

Na implementação isolada com teste gerado, o EvoHarness compara os arquivos alterados com a representação do Git após o aceite e a regressão passarem. A recuperação automática exige uma única diferença de finais de linha entre arquivos regulares de até 1 MiB cada. Se houver outra diferença, continuam valendo os controles normais de eficácia e checkout.

Quando o comando falha na cópia do Git, o EvoHarness repete a comparação em cópias temporárias. Consulte `stage_failed` e `validation_durations_sec` no diário. O estado `line_endings` indica duas falhas funcionais no formato do checkout e dois sucessos no formato original. Uma comparação inconclusiva gera `control_error`. Confira o comando e os arquivos antes de retomar.

Se o critério exigir bytes ou finais de linha específicos, preserve o teste e corrija o produto ou a configuração do Git conforme o contrato. Nos demais casos elegíveis, com um único teste novo e saldo em `test_first`, o agente revisa apenas o teste na base original. O EvoHarness exige falha funcional na base, preservação dos cenários, aprovação nos dois formatos, regressão, controles de eficácia aplicáveis e validação final do checkout. Sem evidência suficiente, mantém a tarefa pendente.

O campo `checkout_hashes` registra os arquivos da entrega antes da marcação do checklist. O EvoHarness compara esses dados com a worktree validada e com o checkout principal após o avanço da branch. Essa comparação também protege a retomada de uma integração com o registro disponível. Os comandos continuam isolados. A verificação cobre os caminhos alterados e a configuração local do Git. Ela não reproduz todas as plataformas nem detecta por si só diferenças de dependências entre ambientes.

Se os bytes divergirem depois da integração, o commit e a marcação que ele contém podem já estar na branch. O EvoHarness bloqueia a conclusão, mantém a worktree e preserva o checkout principal. Confira o diário e `git status`. Revise alterações locais e filtros do Git antes de usar `evoharness run --resume ID` na raiz do projeto. A retomada só conclui quando a conferência passa.

Ao montar o prompt da execução isolada, o EvoHarness usa a cópia da worktree para arquivos de regras que pertencem ao repositório, inclusive quando `rules_files` contém caminhos absolutos.

Antes e depois de cada comando do agente ou de validação, o EvoHarness confere a branch, o commit e as alterações que o Git reporta no checkout principal. Durante uma tarefa Spec Kit, também confere o conteúdo do checklist original, inclusive quando uma tarefa anterior do mesmo lote já marcou um item. Há uma nova conferência antes da integração.

Com `--isolated --speckit`, o EvoHarness confere o checklist rastreado na worktree depois de validar a entrega. Só então marca os checkboxes da tarefa aprovada no arquivo selecionado. Confere que o único caminho acrescentado à árvore validada é o checklist e cria um commit com a entrega e a marcação, mesmo quando só a marcação mudou. A integração traz os dois para a branch principal. Se o registro de progresso falhar após a integração, `--resume` pode concluí-lo sem criar outro commit.

```mermaid
flowchart TD
    A["Conferir o checkout principal"] --> B{"Checkout esperado?"}
    B -->|"Sim"| C["Executar agente ou validação na worktree"]
    C -->|"Saída normal, erro, timeout ou interrupção"| D{"Checkout principal continua como esperado?"}
    D -->|"Sim"| E["Processar o resultado do comando"]
    D -->|"Não"| F["Bloquear o lote e preservar as duas árvores"]
    B -->|"Não"| F
    F --> G["Registrar ORIGINAL_CHECKOUT_CHANGED e os caminhos no diário"]
```

No Spec Kit isolado com TDD, o Evo recorta as referências da especificação para o critério e orienta o agente a localizar o ponto de entrada e o resultado observável. O teste é executado pelo Evo com o runner nativo. Se o agente identificar uma decisão de produto ausente, a dúvida fica no resultado do critério.

O diário registra os caminhos em `original_checkout_changes`. Quando o agente encerra com código conhecido, a tentativa também conserva esse código, inclusive `124` em timeout. A checagem detecta divergências nas fronteiras dos comandos. Para impedir escritas fora dos diretórios permitidos desde o início, use um ambiente com isolamento de permissões.

```mermaid
flowchart TD
    A["Selecionar tarefa"] -->|"Execução isolada"| Q{"Árvore de trabalho do Git limpa?"}
    Q -->|"Sim"| REUSE{"Reuso ativo e candidata compatível?"}
    REUSE -->|"Sim"| COPY["Restaurar em nova worktree e conferir os testes preservados"]
    COPY -->|"Confirmados ou aceite configurado"| MODE
    COPY -->|"Teste incompatível"| PLAN
    REUSE -->|"Não"| PLAN{"TDD isolado com decomposição?"}
    PLAN -->|"Sim"| PROPOSE["Pedir plano e classificação dos símbolos públicos"]
    PROPOSE --> VERIFY{"Plano e campos informados válidos?"}
    VERIFY -->|"Formato inválido"| CYCLE{"Mesmo padrão de 1 a 4 rejeições repetido três vezes?"}
    CYCLE -->|"Sim"| PCSTOP["Registrar PLANNING_CYCLE e orientar a revisão"] --> J
    CYCLE -->|"Não"| PBUDGET{"Restam tentativas de planejamento?"}
    PBUDGET -->|"Sim"| REPAIRPLAN["Reenviar tarefa e erros recentes com sugestões de símbolos quando aplicável"] --> PROPOSE
    PBUDGET -->|"Não"| J
    VERIFY -->|"Erro do agente, reiniciar contagem do ciclo"| PBUDGET
    VERIFY -->|"Editou arquivos, restaurar árvore"| J
    VERIFY -->|"Sim"| MODE{"Há unidades com aceite a criar no fluxo guiado?"}
    PLAN -->|"Não"| MODE
    Q -->|"Não"| Z["Bloquear e listar as alterações locais"]
    MODE -->|"Não"| B{"Há aceite obrigatório configurado?"}
    A -->|"Execução não isolada"| B
    MODE -->|"Sim"| GA["Selecionar o próximo critério"]
    GA --> RC{"Aceite recuperado para este critério?"}
    RC -->|"Sim"| RV["Revalidar o critério e os anteriores"]
    RV -->|"Aprovado"| GV
    RV -->|"Falha funcional"| GC
    RV -->|"Inconclusivo"| J
    RC -->|"Não"| GP{"Investigação de aceite habilitada?"}
    GP -->|"Sim"| GQ["Selecionar trechos reais, investigar o ponto de entrada e conferir as referências"]
    GQ -->|"Referências conferidas e contrato definido"| DOC["Incluir trechos Markdown citados no Spec Kit ou indicar referências pendentes"]
    DOC --> GB["Usar o critério para orientar o teste no runner do projeto"]
    GQ -->|"Resposta inválida, com nova tentativa disponível"| GQ
    GQ -->|"Decisão ausente ou etapa encerrada"| J
    GP -->|"Não"| GD["Selecionar trechos a partir do teste de referência ou dos termos do critério"]
    GD --> DOC
    GB -->|"Excesso, possível cópia ou edição fora de tests/"| DL["Registrar evidência e restaurar a árvore"]
    DL -->|"Sem saldo"| J
    DL -->|"Há saldo para o critério"| GB
    DL -->|"Há saldo para o objetivo"| D
    GB -->|"Falta uma decisão de produto"| GI["Registrar a dúvida junto ao critério"]
    GI -->|"Ainda há tentativas"| GB
    GI -->|"Limite atingido"| J
    GB -->|"Erro recuperável e diff dentro do escopo"| GR["Registrar falha e preservar o teste"]
    GR -->|"Há tentativa"| GB
    GR -->|"Limite atingido"| J
    GB -->|"Chamada bem-sucedida sem entrega de teste"| GN["Registrar acceptance_not_delivered e pedir um cenário mínimo"]
    GN -->|"Há tentativa disponível"| GB
    GN -->|"Tentativas esgotadas"| J
    GB -->|"Aceite de caixa-preta encontrado dentro do escopo"| GT["Confirmar a falha em uma cópia temporária da árvore Git"]
    GT -->|"Entradas existentes comprovadas em cópias"| NEXT{"Há outro critério pendente?"}
    NEXT -->|"Sim"| GA
    NEXT -->|"Não"| C
    GT -->|"Falha funcional ou ausência de contrato confirmada"| GC["Implementar e validar a unidade e os aceites anteriores do plano"]
    GT -->|"Erro de execução repetido com saldo"| RETRYQA["Inspecionar chamadas, refazer a preparação e buscar referências conforme a repetição"]
    RETRYQA --> GB
    GT -->|"Outro aceite inconclusivo com saldo"| GB
    GT -->|"Tentativas esgotadas"| J
    GC -->|"Perda estrita de aprovações para os mesmos comandos"| BACK["Restaurar a árvore anterior e registrar restored_tree"]
    BACK -->|"Há saldo e não persiste falha já investigada no produto"| GC
    BACK -->|"Sem saldo ou falha já investigada no produto"| J
    GC -->|"Aceite aprovado"| GV["Executar a suíte de regressão quando configurada"]
    GV -->|"Falha após aceite obrigatório na implementação isolada"| BASE{"Ambiente informado pelo runner ou mesma falha na base?"}
    BASE -->|"Sim"| AUTO["Revalidar a candidata uma vez sem agente"]
    AUTO -->|"Passou"| EOL
    AUTO -->|"Falhou"| J
    BASE -->|"Três vezes seguidas na mesma árvore com a mesma falha"| J
    BASE -->|"Demais falhas com saldo"| GR["Preservar candidata e fornecer a saída da falha"]
    GR --> GC
    GV -->|"Regressão aprovada ou sem suíte"| EOL{"Comparação de finais de linha"}
    EOL -->|"Divergência confirmada, formato livre, teste elegível e saldo"| QARev
    EOL -->|"Inconclusiva ou divergência sem revisão autorizada"| J
    EOL -->|"Aprovada ou não aplicável"| MUT["Quando aplicável, remover campos e comparar estruturas equivalentes em cópias separadas"]
    MUT -->|"Unidade aprovada e há outro critério"| GA
    MUT -->|"Última unidade aprovada"| L
    MUT -->|"Aceite fraco com teste novo elegível e saldo"| QARev
    MUT -->|"Campo exigido sem controle, controle inconclusivo ou revisão indisponível"| J
    GV -->|"Tentativas esgotadas"| J
    GC -->|"Aceite recorrente com indícios de teste desconectado e saldo do QA"| QARev["Preservar implementação e revisar apenas o teste novo na base original"]
    GC -->|"Terceira falha equivalente ou alternância, teste gerado elegível e planejador configurado"| INVQA["Investigar teste e produto sem editar"]
    GC -->|"Três aceites inconclusivos com mesmo código e teste gerado elegível"| INVQA
    INVQA -->|"Evidências apontam o teste"| QARev
    INVQA -->|"Produto e saldo disponível"| GC
    INVQA -->|"Inconclusiva, escopo violado ou sem saldo"| J
    GC -->|"Mesma falha após diagnóstico do produto"| J
    QARev -->|"Falha funcional confirmada na base"| QAVal["Reaplicar teste e validar candidata preservada"]
    QARev -->|"Revisão sem sucesso"| J
    QAVal -->|"Perdeu cenários TAP"| QARestore["Restaurar a candidata anterior à revisão e registrar o resultado parcial"]
    QARestore -->|"Retomada com diário compatível e saldo para a revisão"| QARev
    QARestore -->|"Sem saldo ou registro incompatível"| J
    QAVal -->|"Controle reprovado ou revisão falhou em LF ou CRLF"| J
    QAVal -->|"Aceite ainda insuficiente, saldo de testes e menos de três revisões"| QARev
    QAVal -->|"Aceite, regressão e controles aprovados"| NEXT
    QAVal -->|"Mesmo critério reprovado, menos de três revisões e planejador disponível"| INVQA
    QAVal -->|"Sem planejador, falha funcional após aceite fraco ou decisão humana e saldo"| GC
    QAVal -->|"Falha de regressão e saldo"| GC
    QAVal -->|"Sem saldo ou falha impeditiva"| J
    GC -->|"Implementação bloqueada"| J
    GB -->|"Tentativas esgotadas"| J
    A -. "Nova rodada isolada compatível" .-> X["Carregar a última falha registrada por etapa para o primeiro prompt"]
    B -->|"Sim"| C["Executar validação inicial"]
    B -->|"Não, descoberta automática habilitada"| DA["Preparar contexto com referências locais quando houver"]
    DA --> D["Pedir ao agente apenas o teste"]
    B -->|"Não, sem teste a gerar"| J["Registrar bloqueio"]
    D -->|"Excesso, temporário, possível cópia ou edição fora de tests/"| DL
    D --> RC["Classificar o resultado do teste executado antes da implementação"]
    RC -->|"Operação planejada com evidência apenas textual"| CT01["Solicitar teste do comportamento observável"]
    CT01 -->|"Há tentativas de QA"| D
    CT01 -->|"Limite atingido"| M
    RC -->|"Demais resultados"| E{"Teste confirma falha funcional ou ausência do contrato planejado?"}
    D -->|"Erro de formato e diff dentro do escopo"| V["Preservar diff e pedir correção do envelope"]
    D -->|"Timeout do agente sem asserção reconhecida"| Y["Registrar timeout e informar a causa à próxima tentativa"]
    Y -->|"Há tentativa disponível"| D
    Y -->|"Limite esgotado"| J
    V -->|"Há tentativa na criação do aceite"| D
    V -->|"Há tentativa na implementação"| G
    V -->|"Limite esgotado"| W["Registrar AGENT_FORMAT_ERROR e preservar a worktree"]
    D -->|"Agente pede reinício disponível"| A
    E -->|"Entradas existentes comprovadas em cópias"| PUB
    E -->|"Sim"| G["Executar implementação com o agente"]
    E -->|"Erro de teste ou declaração divergente com diff autorizado e tentativas disponíveis"| D
    E -->|"Evidência obrigatória ausente"| J
    E -->|"Tentativas de criação esgotadas"| M
    C -->|"Passou"| K["Aceites e verificações aprovados"]
    C -->|"Falha funcional ou outra checagem reprovada"| G
    C -->|"Node informa que o arquivo de teste não existe"| J
    C -->|"Aceite obrigatório inconclusivo"| F{"Os aceites inconclusivos têm comando autorizado?"}
    F -->|"Não"| J
    F -->|"Sim"| H["Diagnosticar e conferir o escopo do diff"]
    H -->|"Diagnóstico executado"| I["Repetir a validação inicial"]
    H -->|"Agente pede reinício disponível"| A
    H -->|"Impedimento na etapa"| J
    H -->|"Erro corrigível e tentativas disponíveis no isolado"| H
    I -->|"Passou"| K
    I -->|"Falha funcional ou outra checagem reprovada"| G
    I -->|"Continua inconclusiva"| J
    G --> L["Validar aceites e demais verificações"]
    G -->|"Declaração incompleta na implementação isolada"| OMIT{"Somente omissões autorizadas ou preservadas?"}
    OMIT -->|"Sim, escopo válido"| REC["Registrar reconciled_paths"]
    REC --> L
    OMIT -->|"Não, com saldo"| G
    OMIT -->|"Não, sem saldo"| J
    G -->|"Sucesso sem envelope, com alterações e aceite obrigatório conhecido"| U
    G -->|"Erro de formato sem validação possível e diff dentro do escopo"| V
    G -->|"Timeout com aceite conhecido"| U["Verificar escopo da candidata"]
    U -->|"Escopo válido"| L
    U -->|"Escopo inválido"| G
    G -->|"Agente pede reinício disponível"| A
    D -->|"Agente propõe pré-requisito"| R{"Proposta válida e dentro da cota?"}
    H -->|"Agente propõe pré-requisito"| R
    G -->|"Agente propõe pré-requisito"| R
    R -->|"Sim"| S["Executar atividade interna e conferir seu aceite"]
    R -->|"Não"| J
    S -->|"Descobriu outra dependência"| R
    S -->|"Aceite aprovado"| T["Recomeçar pela validação inicial da atividade pai"]
    S -->|"Aceite sem aprovação"| J
    T --> A
    L -->|"Passou"| MC["Verificar mutações aplicáveis na execução isolada"]
    MC -->|"Controles aprovados ou sem mutações"| K
    MC -->|"Aceite fraco com teste novo elegível e saldo"| QARev
    MC -->|"Campo exigido sem controle, controle inconclusivo ou revisão indisponível"| J
    L -->|"Perda estrita de aprovações na implementação isolada"| RB["Restaurar o progresso anterior"]
    RB -->|"Há saldo e não persiste falha já investigada no produto"| G
    RB -->|"Sem saldo ou falha já investigada no produto"| M
    L -->|"Outra falha de aceite reparável ou suíte reprovada após aceite obrigatório"| RE["Preservar a candidata isolada dentro do escopo e orientar a correção"]
    RE -->|"Há tentativa disponível"| G
    RE -->|"Limite atingido"| M
    M -->|"Retomar implementação com candidata verificada"| RI["Recuperar o aceite e voltar ao critério registrado"]
    RI --> GC
    L -->|"Outra falha com tentativas disponíveis"| G
    L -->|"Aceite obrigatório inconclusivo"| J
    L -->|"Timeout com validação pendente registrada"| CP["Preservar checkpoint e registrar tarefa parcial"]
    CP -->|"Retomada com checkpoint íntegro"| RV["Revalidar checkpoint sem chamar o agente"]
    RV -->|"Aceites aprovados"| PUB
    RV -->|"Timeout ou falha"| RP["Manter a execução parcial"]
    L -->|"Falha com tentativas esgotadas"| M["Registrar reprovação"]
    K -->|"Execução isolada"| PUB["Conferir escopo, materializar arquivos pelo Git, revalidar comandos e controles e colher revisão humana quando exigida"]
    PUB -->|"Temporário novo não solicitado ou controle reprovado"| J
    PUB -->|"Aprovada com Spec Kit"| MARK["Marcar somente a tarefa aprovada na worktree"]
    MARK --> INTEGRATE["Criar commit das mudanças e integrar por fast-forward"]
    PUB -->|"Aprovada sem Spec Kit"| INTEGRATE
    INTEGRATE -->|"Integração concluída"| BYTES{"Arquivos integrados conferem com checkout_hashes?"}
    BYTES -->|"Sim"| N["Registrar progresso da tarefa"]
    BYTES -->|"Não"| J
    INTEGRATE -->|"Falha"| J
    PUB -->|"Timeout ao revalidar"| CP
    PUB -->|"Publicação bloqueada"| J
    K -->|"Spec Kit em execução direta"| N
    O["Ctrl+C durante agente ou teste"] --> P["Encerrar a árvore de processos e parar o lote"]
    P --> INT["Registrar INTERRUPTED e sair com código 130"]
```

O diagrama resume o fluxo por tarefa. No modo isolado, a publicação também depende da verificação da árvore candidata e de eventual revisão humana.

### Consulta de uma execução conhecida pelo Desktop

Na execução iniciada pelo Desktop, a CLI recebe o identificador da rodada pela variável
`EVOHARNESS_DESKTOP_RUN_ID` e o registra em `desktop_run_id` no relatório de telemetria.
O histórico da CLI continua usando o identificador próprio de cada relatório. Na consulta
de status, o Desktop verifica o projeto e usa a identidade durável da rodada para localizar
o resultado correspondente em `.harness/run_log.json` ou `.harness/runs/`.

```mermaid
flowchart TD
    A["Consultar execução CLI no projeto cadastrado"] --> B{"Identidade do projeto confere?"}
    B -->|"Não"| F["Estado indisponível"]
    B -->|"Sim"| C{"PID e hora de criação conferem?"}
    C -->|"Sim"| D["Execução ativa"]
    C -->|"Não"| E{"Índice ou relatório comprova o término da rodada?"}
    E -->|"Sim"| G["Resultado terminal"]
    E -->|"Não"| F
```

A CLI usa o valor passado no comando quando ele está presente. Caso contrário, lê `.harness/config.yaml` e usa o valor padrão se a configuração não definir um. As opções da linha de comando valem apenas para a execução atual.

**Idioma da execução.** Os prompts internos de implementação, teste e auditoria usam instruções em inglês. `locale` escolhe o idioma de apresentação ao usuário entre `pt-BR` (padrão) e `en`, inclusive o idioma solicitado para explicações do agente. O contexto do projeto e as saídas do runner entram como evidência no idioma de origem.

```mermaid
flowchart LR
    A["Instruções do EvoHarness em inglês"] --> B["Prompt da LLM"]
    C["Requisitos, código e evidência no idioma original"] --> B
    D["locale no YAML"] --> E["Mensagens da CLI"]
    D --> F["Idioma solicitado para as explicações ao usuário"]
    F --> B
```

Os relatórios em `.harness/run_log.json` e `.harness/runs/` registram a versão da CLI em `evoharness_version`. No diário isolado em `.harness/state/`, esse campo registra a versão que iniciou a tarefa e conserva seu valor após a retomada. Relatórios e diários antigos podem não ter o campo.

O registro `.harness/version.json` guarda a versão do pacote e o commit de origem da instalação, quando disponível. O YAML usa uma `config_schema_version` independente. A CLI avisa sobre um esquema antigo ao carregar a configuração da rodada. `init --migrate-config` acrescenta a versão e os padrões ausentes a arquivos antigos, preservando valores e comentários. A execução normal só lê a configuração.

O agente usa a soma de `timeout_sec` e `extend_timeout_sec`. Por padrão, cada comando de validação herda essa soma. Configure `validation_timeout_sec` ou passe `--validation-timeout` para usar um limite independente por comando de validação. `--timeout` substitui o limite base e `--extend-timeout` substitui os segundos adicionais.

Se o agente atingir o timeout depois de editar, o EvoHarness valida a candidata pelos aceites conhecidos após conferir o escopo aplicável. Na implementação isolada, um aceite reprovado com evidência permite reaproveitar a candidata na mesma rodada. A chamada seguinte recebe os caminhos preservados e a primeira falha. Uma alteração posterior que viola o escopo é revertida para a candidata preservada. Se o aceite voltar a falhar na mesma árvore, o EvoHarness registra a ocorrência e pede outra abordagem enquanto houver tentativas. A publicação continua sujeita às verificações finais. Se a verificação da candidata isolada expirar, `run --resume ID` repete a validação sobre o checkpoint registrado. `--validation-timeout` também pode ser informado na retomada. Em execução não isolada, o rollback restaura o índice e os arquivos graváveis ao estado do início da tarefa.

### Aceite de chaves JSON

Para conferir somente a presença de chaves na raiz de um objeto JSON, escreva o objetivo inteiro no formato “Chaves JSON de `settings.json`: `alpha`, `beta`” ou “JSON keys in `settings.json`: `alpha`, `beta`”. No TDD isolado, o EvoHarness executa o teste em cópias com o mesmo formato. A primeira mantém todas as chaves. Cada outra remove uma única chave. O teste deve passar no primeiro caso e demonstrar falha funcional em cada remoção. As cópias conservam os valores das demais chaves sem arredondar números.

O adaptador rejeita objetos com chaves duplicadas, valores não finitos e arquivos fora dos limites abaixo. A verificação de presença não comprova o valor, o tipo nem a integração com outro sistema. Declare esses requisitos como critérios separados com testes próprios.

### Aceite de entradas textuais existentes

No TDD isolado, o EvoHarness pode preservar um teste de aceite novo que já passa. O adaptador procura no objetivo da tarefa ou do critério um caminho entre crases, seguido de uma a oito entradas distintas entre crases. Cada entrada deve ocupar uma linha inteira, descontados os espaços nas pontas. Por exemplo, “Incluir em `rules.txt` as entradas `alpha` e `beta`”. O adaptador aceita arquivos UTF-8 de até 1 MiB com nome terminado em `ignore` ou extensão `.txt`, `.list`, `.md`, `.conf` ou `.ini`. O arquivo precisa existir dentro do projeto, fora das áreas reservadas e dos testes.

1. O agente entrega o teste com asserções nativas do runner. Na criação do teste, se a resposta indicar `alteracao_aplicada` e o diff contiver somente arquivos novos em `tests/`, o EvoHarness aceita a ausência de `hipotese_ou_duvida` como `null`. A declaração de arquivos ainda precisa coincidir com o Git.
2. Se o teste reproduz uma falha funcional, o agente recebe a falha para implementar a correção. Se passar e tiver uma asserção reconhecida, o EvoHarness executa o mesmo comando em cópias temporárias independentes.
3. O teste precisa passar com uma linha em branco adicional e falhar por asserção quando o EvoHarness remove cada entrada separadamente. Erros de execução, ausência de controle aplicável ou teste insensível à remoção pedem revisão do teste dentro do limite de tentativas.
4. Com essas provas, o diário registra `existing_behavior: true` na tentativa e as durações `positive_control` e `negative_control_N` em `validation_durations_sec`. A implementação dessa unidade é dispensada. A publicação continua exigindo os aceites, a regressão configurada e as revisões obrigatórias.

A verificação demonstra sensibilidade às entradas citadas. Ela não determina o significado de texto livre, a cobertura de outras regras ou o comportamento completo de uma integração. Para esses requisitos, use critérios e comandos de aceite específicos. As cópias temporárias separam os arquivos da árvore Git, mas não isolam serviços externos.

### Referências documentais do Spec Kit

Desde `0.29.0`, o EvoHarness procura referências a arquivos `.md` ao preparar o pedido do teste de aceite ou da implementação. O texto pode citar o nome sem crases, entre crases ou como destino de um link Markdown. A busca usa a tarefa e os critérios presentes na chamada. Mesmo quando a etapa mostra só um critério, o EvoHarness conserva as referências do objetivo original em `document_references`.

1. O EvoHarness usa a pasta do `tasks.md` selecionado. Na execução isolada, usa a cópia da worktree. Um nome simples precisa identificar um único arquivo nessa pasta e nas subpastas visíveis. Um caminho como `contratos/entrada.md` indica a localização relativa exata.
2. O adaptador compara a primeira palavra de cada título Markdown iniciado por `#` com termos da tarefa. Para um título correspondente, inclui as linhas até o próximo título. Se não encontrar correspondência, usa o início do documento. O pedido identifica cada trecho com o caminho relativo ao repositório e a linha inicial.
3. Os trechos compartilham até metade do orçamento calculado para arquivos, com teto de 6.000 caracteres no total. O EvoHarness pode abreviar ou omitir trechos quando não há espaço. A recuperação de uma violação de escopo mantém o pedido reduzido, sem pré-carregar arquivos.

O aviso `Unresolved document` no pedido do agente indica que a referência não pôde ser lida com segurança. Confira nomes repetidos, arquivos ausentes e permissões de leitura. Indique o caminho relativo dentro da pasta da tarefa para eliminar uma ambiguidade. O adaptador não segue URLs, caminhos absolutos, saídas por `..`, pastas ocultas ou redirecionamentos por links simbólicos. Use nomes sem espaços para a descoberta automática.

O aviso mantém a dúvida em aberto. Ele não concede novas permissões, não autoriza criar o documento e não bloqueia automaticamente o lote. A descoberta de referências não altera os comandos de aceite nem a proteção dos arquivos de especificação.

### Criação e diagnóstico do aceite

Por padrão, no Spec Kit isolado com TDD, o EvoHarness envia o recorte direto à chamada que escreve o teste e grava os trechos enviados em `attempts[].acceptance_context`. A primeira chamada ao modelo já pode criar o aceite.

Com a opção experimental `--investigate-acceptance`, o EvoHarness investiga cada critério que precisa de teste antes de pedir a escrita. A chamada recebe o critério, os trechos citados da especificação e um recorte de arquivos rastreados. O Evo seleciona trechos por termos encontrados no critério e na spec. Também procura referências relacionadas quando o recorte contém identificadores literais compartilhados entre arquivos. O agente procura a interface no projeto e responde com até quatro referências de arquivo e linha. O Evo confere as referências na worktree, grava a decisão em `attempts[].investigation` e passa os trechos, o ponto de entrada e o efeito esperado à chamada de criação. Quando o agente registra uma decisão de produto ausente, o Evo mostra a pergunta e bloqueia o critério.

Uma resposta inválida abre outra tentativa de investigação. O mesmo recorte é reaproveitado dentro dos limites de contexto. O diário grava o material enviado em `attempts[].investigation_context`. O Evo informa qual referência rejeitou e inclui até 30 caminhos rastreados que existem na worktree. A CLI usa `max_retries` como limite da etapa mesmo se a referência inválida se repetir.

A investigação pede apenas leitura. O Evo rejeita alterações detectadas na worktree e continua conferindo o checkout principal nas fronteiras da chamada. A decisão de investigação orienta o agente. O teste executado pelo runner continua sendo a evidência que libera a implementação.

Um **teste de aceite** verifica o comportamento pedido por um critério. O EvoHarness indica onde gravar o teste e como executá-lo com a ferramenta de testes do projeto. Para Node, também indica um teste existente como referência quando encontra um. O agente prepara o estado inicial, chama a operação do projeto e verifica o efeito produzido por essa chamada. Em seguida, o EvoHarness roda o comando.

Quando o teste só verifica texto e a tarefa pede uma operação executável identificada no plano, o EvoHarness pode registrar `INVALID_TEST` e pedir ao agente que exercite a operação. Consulte o [escopo da verificação CT01](contrato-publico-minimo.md#ct01-comportamento). Se faltar uma decisão sobre a API pública, esclareça o contrato antes de retomar.

Se o teste falhar durante a execução, o EvoHarness preserva o arquivo e informa a causa. Quando o erro indica uma operação ausente, a orientação é usar um ponto de entrada já disponível ou registrar qual decisão de produto falta para escrever o teste. Quando o teste consegue rodar e comprova que o comportamento ainda falha, o agente recebe essa evidência para implementar a correção. Depois, o EvoHarness repete o teste sobre os arquivos alterados.

Durante a criação isolada, o Evo verifica por amostragem os arquivos fora de `tests/`. Se detectar uma alteração, interrompe o agente e registra `125`. Quando há uma sessão OpenCode v2 gerenciada, solicita sua interrupção antes do encerramento dos processos locais. A conferência ao final continua valendo para comandos que terminam entre duas amostras. Essa verificação detecta alterações observáveis e atua depois da escrita.

Se o agente sair com sucesso e o diff respeitar o escopo, o Evo pode executar o teste descoberto sem uma resposta estruturada. Objetos JSON de ferramentas sem campos do protocolo não são tratados como a resposta do agente. Uma asserção funcional reprovada libera a implementação. O Evo continua tratando um bloqueio explícito, um envelope presente com campos inválidos, um teste inconclusivo e um diff fora de escopo conforme seus respectivos estados.

```mermaid
flowchart TD
    A["Enviar caminho, referência e comando do runner"] --> B["Agente escreve o teste"]
    B -->|"Alteração detectada fora de tests/"| C["Interromper sessão e processos; registrar 125"]
    B -->|"Agente devolve controle"| D{"Diff dentro do escopo?"}
    C --> E["Restaurar a candidata e registrar o erro"]
    D -->|"Não"| E
    E -->|"Há saldo, inclusive em reincidência"| R["Pedir somente o teste contra o produto real"]
    R --> B
    E -->|"Tentativas esgotadas"| J["Encerrar etapa e informar a causa"]
    D -->|"Sim"| F{"Resposta e teste permitem execução?"}
    F -->|"Envelope válido ou ausente com teste descoberto e saída zero"| G["Executar aceite usando o runner do projeto"]
    F -->|"Impedimento comunicado pelo agente"| K
    F -->|"Declaração divergente e diff autorizado do teste"| DECL["Preservar teste e informar caminhos reais do Git"]
    DECL -->|"Há tentativas"| B
    DECL -->|"Limite atingido"| J
    F -->|"Teste não localizado"| PATHS["Informar caminhos observados e convenção do adaptador"]
    PATHS --> K
    F -->|"Formato inválido ou teste ausente"| K["Registrar causa da tentativa"]
    G -->|"Operação planejada com evidência apenas textual"| K
    G -->|"Falha explícita e incondicional no fim do cenário"| K
    G -->|"Asserção funcional reprovada com cenário apto a passar"| I["Liberar implementação"]
    G -->|"Teste passa antes da implementação"| CTRL{"Arquivo textual, entradas explícitas e asserção reconhecida?"}
    CTRL -->|"Sim"| PROBE["Preservar as entradas com uma linha em branco e depois retirar uma por cópia"]
    PROBE -->|"Passou com linha extra e detectou cada ausência"| EXIST["Dispensar implementação e exigir verificações finais"]
    PROBE -->|"Falha de execução ou evidência insuficiente"| K
    CTRL -->|"Não"| P["Indicar o teste e pedir que verifique o efeito da operação real"]
    P -->|"Há tentativa"| B
    P -->|"Limite atingido"| J
    G -->|"Erro antes de verificar o comportamento"| K
    K -->|"Há tentativa"| R
    K -->|"Limite atingido"| J
```

Na criação do aceite, o EvoHarness indica o arquivo esperado e o runner. Para Node, aponta um teste existente do projeto como referência de convenção, quando disponível. A próxima chamada recebe o erro da tentativa e trabalha sobre o teste preservado quando o diff respeita o escopo. No fluxo por critério, um diff que tenta criar ou alterar arquivos convencionais de aceite de outro critério é rejeitado. Para um script Python independente gerado em execução isolada, o EvoHarness observa se a execução chegou a uma asserção do arquivo ligado à tarefa. Um código 1 sozinho deixa o aceite inconclusivo. Para Node, o EvoHarness procura o caso com o identificador da tarefa no relatório TAP gerado pelo runner. Para Python, o EvoHarness inclui a raiz do projeto no caminho de importação. Se o script capturar a falha de uma asserção e terminar com código de sucesso ou de erro de ambiente, o EvoHarness registra o resultado como inconclusivo. Comandos de aceite fornecidos pelo projeto continuam usando seu runner.

Na validação inicial de uma execução isolada, um erro ao rodar um teste Python, como uma importação ausente, deixa o resultado inconclusivo. Isso significa que o teste ainda não conseguiu verificar o comportamento esperado. O diagnóstico isolado permite alterações em `tests/` e pode tentar novamente até `max_retries` quando o erro for corrigível. O Evo verifica o diff antes de rodar o teste. Se houver mudanças de produto, restaura a candidata e envia o erro de escopo na próxima chamada, junto com o erro original. Depois de um diagnóstico válido, um aceite ainda reprovado por falha funcional libera a implementação, enquanto um aceite aprovado segue para as verificações finais.

Os adaptadores também podem reconhecer uma falha explícita no fim do teste, como `assert.fail()` em um caso Node ou `assert False` em um teste Python. Quando o padrão identificado impede que o cenário passe, o Evo indica o arquivo e a linha para o agente corrigir o teste preservado. Essa checagem reconhece padrões específicos. A análise do significado das asserções continua dependendo do requisito e da evidência do runner.

Essas verificações demonstram qual teste rodou e como falhou. A correção semântica da expectativa depende dos exemplos do requisito ou de um aceite independente. Use `acceptance_cmd` por critério em `--tasks-file` ou `--verify` quando executar um único requisito. A implementação preserva os aceites aprovados na fase de criação.

No TDD isolado guiado por critérios, o EvoHarness executa `verify_suite` após o aceite específico passar. Uma falha registra a etapa `verify_suite` e, se a candidata respeitar o escopo, preserva o diff e envia a saída da suíte ao próximo prompt de implementação. O critério seguinte começa quando as duas verificações passam.

#### Recuperação do escopo do aceite

A partir da versão `0.30.0`, na criação isolada do aceite, o EvoHarness registra a tentativa rejeitada e restaura a árvore antes de chamar o QA novamente. Cada chamada consome uma tentativa de `max_retries` da fase atual. A recuperação não reinicia esse contador nem libera novas permissões. Com três tentativas, o QA ainda pode corrigir o teste na terceira chamada após duas violações. Se o saldo acabar, consulte a última tentativa em `.harness/run_log.json` e o diário.

| Ocorrência | Evidência e ação |
| --- | --- |
| Edição fora de `tests/` | Confira os caminhos registrados. A repetição pode gerar `repeated_acceptance_scope`. Se for a falha terminal, o diagnóstico é `REPEATED_ACCEPTANCE_SCOPE`. |
| Excesso de linhas ou arquivos | Consulte os [totais do Git](#limites-da-alteração-no-git). Remova scripts auxiliares desnecessários e reduza o teste. |
| Possível cópia de produto | `acceptance_product_copy` registra os caminhos suspeitos. Quando o saldo acaba por esse motivo, o diagnóstico é `ACCEPTANCE_PRODUCT_COPY`. Verifique se o teste usa o arquivo real. |

O EvoHarness compara o nome de cada arquivo alterado em `tests/` com os nomes de arquivos de contexto da tarefa fora de `tests/`, sem distinguir maiúsculas de minúsculas. Um arquivo homônimo pode ser uma amostra legítima. Nesse caso, dê à amostra um nome distinto. A verificação não identifica toda cópia renomeada, código incorporado ao teste ou dependência já existente. Ela não comprova sozinha a ligação com o produto.

O QA recebe a causa da rejeição e o pedido de exercitar o alvo real sem criar cópias ou scripts auxiliares. O aceite rejeitado não é executado. A implementação continua condicionada à validação do teste. No fluxo por critério, arquivos de contexto já declarados e citados no critério atual têm prioridade. O adaptador do Node informa a identificação esperada pelo runner TAP. Em Python independente, a asserção precisa executar quando o arquivo roda como script.

A chamada de recuperação mantém o critério, o erro de escopo, as regras do projeto e a orientação do adaptador para criar o teste. O EvoHarness omite os trechos automáticos do repositório e da especificação nessa chamada. Quando disponível, o adaptador aponta um teste existente por caminho para consulta de convenções.

Na primeira chamada de criação direta de aceite por critério, o adaptador Node procura um teste existente com o ID da tarefa. Quando encontra chamadas a métodos declarados em módulos locais importados pelo teste, o EvoHarness envia trechos dessas declarações e da importação. Sem referências resolvidas, a seleção usa os termos do critério. A busca usa arquivos rastreados e os trechos enviados constam em `acceptance_context`.

O runner de asserções para scripts Python independentes desabilita a gravação de bytecode. Assim, importar um módulo do projeto durante o aceite não cria `__pycache__` na candidata nem interfere na checagem da árvore. O runner retorna código 1 para a falha de asserção observada e código 2 para erros de execução. O EvoHarness usa essa classificação mesmo quando a mensagem da asserção ocupa várias linhas ou o teste também escreve no terminal.

Na criação isolada do aceite, o EvoHarness confere primeiro se o diff está dentro do escopo. Em seguida, materializa os arquivos da árvore Git candidata em um diretório temporário e executa ali o mesmo comando descoberto pelo adaptador. Diretórios vazios, arquivos ignorados e metadados `.git` ficam de fora dessa cópia. A worktree da tarefa conserva o teste para as próximas fases. O timeout e as permissões do runner continuam valendo.

O adaptador Node reconhece asserções nativas também quando os argumentos ocupam várias linhas e o fechamento está alinhado com a chamada. O EvoHarness continua conferindo no relatório TAP se o cenário do critério falhou em uma asserção.

Cada chamada para criar ou corrigir o teste começa com um prompt novo. O agente escreve testes de caixa-preta para as operações elegíveis no critério atual. Ele usa entrada e resultado públicos, nomes descritivos e o padrão Arrange, Act, Assert, que separa preparação, ação e verificação. Cobre caminho feliz, bordas e erros aplicáveis. O agente substitui apenas dependências externas necessárias e justifica unidades ignoradas no resumo. O EvoHarness executa o teste e decide quando iniciar a implementação.

No YAML, `test_agent_cmd` seleciona um comando específico para criar ou corrigir o teste antes de implementar. Quando o campo é `null`, essa etapa usa `agent_cmd`. Na implementação guiada, o EvoHarness mantém o aceite preservado e bloqueia adições ou alterações em `tests/`. Uma retentativa com candidata preservada recebe instruções para corrigir a falha atual sobre o diff existente.

Para configurar a escrita restrita no OpenCode v2, crie um agente primário no projeto em `.opencode/agents/evo-qa.md`. Configure suas permissões para permitir leitura, busca e escrita em `tests/*`. Restrinja o shell e a delegação para que o agente use as ferramentas nativas e deixe a execução dos testes a cargo do EvoHarness. Selecione esse perfil com `--agent evo-qa` em `test_agent_cmd`, mantendo `--standalone` para abrir uma sessão nova por chamada. O controle de ferramentas vem do perfil escolhido e o EvoHarness continua conferindo o escopo pelo Git. [Permissões do OpenCode](https://opencode.ai/docs/permissions)

### Cancelamento do agente

No perfil host, o adaptador usa a API do OpenCode v2 para comandos iniciados por `opencode run --standalone` que deixam o servidor e a sessão a cargo do EvoHarness. Cada chamada ganha um servidor privado autenticado em loopback e uma sessão nova no diretório da tarefa. A preparação usa até cinco segundos do orçamento do agente. Em timeout ou `Ctrl+C`, o adaptador solicita a interrupção daquela sessão e verifica se ela saiu da lista de sessões ativas. A confirmação tem orçamento próprio de até três segundos. [API do OpenCode](https://opencode.ai/docs/build/api)

```mermaid
flowchart TD
    A["Timeout, Ctrl+C ou alteração de escopo detectada"] --> B{"Sessão privada do OpenCode v2 disponível?"}
    B -->|"Sim"| C["Solicitar interrupção da sessão e consultar sessões ativas"]
    C -->|"Sessão inativa"| D["Registrar confirmed"]
    C -->|"Erro ou prazo esgotado"| E["Registrar unconfirmed"]
    B -->|"API indisponível em comando compatível"| F["Registrar unavailable"]
    B -->|"Outro comando ou perfil sandbox"| G["Encerrar processos locais"]
    D --> G
    E --> G
    F --> G
    G --> H{"Motivo da parada"}
    H -->|"Timeout"| I["Registrar 124 e avaliar o trabalho produzido"]
    H -->|"Ctrl+C"| J["Interromper rodada e preservar a worktree isolada"]
    H -->|"Escopo"| K["Registrar 125 e aplicar recuperação de escopo"]
```

O diário isolado armazena etapa, número da tentativa e resultado em `agent_cancellations`. Se a preparação da API falhar, o adaptador usa o comando original e mantém o encerramento local. O cancelamento confirmado descreve a sessão no OpenCode. A liberação da vaga no provedor depende do serviço que recebeu a requisição.

### Recuperação de progresso

Na versão `0.41.0`, o EvoHarness compara os critérios automatizados obrigatórios durante o reparo de uma implementação isolada. Se o conjunto de aprovações diminuir sem nenhuma aprovação nova, com os mesmos identificadores e comandos, ele restaura a candidata preservada. Uma falha de `verify_suite` após o aceite obrigatório também permite guardar a implementação fora do fluxo guiado. Empates seguem com a candidata mais recente. Uma troca de aprovações entre critérios diferentes não estabelece qual versão é melhor.

Confira `results[].attempts[]` em `.harness/run_log.json`. O campo `tree` identifica a árvore avaliada e `restored_tree` indica qual árvore o EvoHarness recuperou após a perda. O resultado da tentativa registra a falha observada. A restauração não aprova a tarefa. Com saldo, a próxima chamada recebe a falha da candidata recuperada. Se o limite terminar, confira a árvore preservada no diário. A retomada guiada com `--continue-implementation` confere a árvore e usa a evidência correspondente. Se o runner validou a candidata após revisão do teste pelo QA, a tentativa de `revalidation` traz `acceptance_review` ativo. A árvore que contém apenas a revisão do teste continua como base do reparo. A opção `--no-reuse-candidate` continua restrita à busca em execuções anteriores.

Em `verify_suite` e `fast_check`, `retry_memory.observation.diagnostics` contém até duas mensagens reconhecidas pelo adaptador, mascaradas e abreviadas. O adaptador TypeScript mantém o caminho, o código e o texto do erro e ignora as coordenadas. O leitor TAP identifica cenários reprovados. Sem diagnóstico reconhecido, a contagem da suíte compara a saída com espaços normalizados. Na terceira ocorrência na etapa, mesmo em árvores distintas, o EvoHarness sinaliza o ciclo e orienta outra abordagem se houver saldo. O limite de tentativas continua valendo.

Quando a lista `arquivos_alterados` diverge do Git, confira os caminhos ausentes e excedentes. Após a reversão da edição rejeitada, revise os arquivos que permaneceram e declare cada caminho do diff acumulado uma única vez.

### Memória entre tentativas

Quando o agente altera um arquivo de implementação incluído no contexto e o runner encontra uma falha em `acceptance` ou `verify_suite`, o EvoHarness pode vincular a nova observação à versão avaliada. O diário registra essa referência em `observation_scope`. As entradas antigas continuam ligadas às suas próprias versões. Mudanças posteriores de conteúdo, regras, comandos ou requisitos continuam invalidando registros incompatíveis. A exceção para a própria edição não se aplica aos testes e documentos protegidos.

Desde a versão `0.40.0`, o EvoHarness pode incluir até três falhas distintas da mesma etapa no próximo prompt. O processo é automático e independe do fornecedor. Cada chamada recebe um prompt novo. A integração do agente continua responsável pela política de sessão da CLI.

O EvoHarness cria uma memória local ao iniciar uma sequência de tentativas de planejamento, investigação do aceite, criação ou revisão do teste, diagnóstico ou implementação. Uma nova sequência começa vazia, inclusive ao trocar de critério no fluxo guiado, reiniciar a tarefa ou passar da implementação para a revisão pelo QA. As demais etapas ainda recebem os resultados necessários pelo fluxo de validação normal.

| Informação | Origem e interpretação |
|---|---|
| `agent_approach` e `agent_hypothesis` | Resumo e hipótese do agente em `resumo_alteracao` e `hipotese_ou_duvida`. São relatos opcionais. O EvoHarness não deduz a causa de uma falha a partir deles. |
| `changed_files` e `referenced_files` | Até quatro caminhos do diff observado e três arquivos locais citados entre crases no relato. A existência do arquivo não comprova que o agente o leu. O diff pode ter sido revertido depois. |
| `checks`, `confirmed_passes` e `red_check` | Até três resultados sem aprovação com identificador, código de saída e evidência abreviada, até quatro aprovações anteriores e o resultado do teste antes da implementação, quando disponível. Cada critério ainda precisa passar na validação atual. |
| `stage`, `timeout`, `rejected_field` e `next_step` | Etapa que falhou, indicação de prazo excedido, campo rejeitado pelo planejador quando disponível e próxima verificação sugerida pelo EvoHarness. |

O diagnóstico imediato e o conteúdo obrigatório têm prioridade. A memória usa apenas o espaço restante de `max_context_chars`, até 2.400 caracteres por chamada. Cada registro entra por inteiro ou fica de fora. O EvoHarness mascara valores sensíveis reconhecidos antes de abreviar textos. A memória não inclui a transcrição da sessão e não cria regras de aprendizado.

```mermaid
flowchart TD
    A["Montar prompt da etapa com o diagnóstico atual"] --> B{"Há falha anterior na mesma sequência?"}
    B -->|"Sim"| C["Comparar contrato, comandos, regras e arquivos citados"]
    C --> D["Selecionar registros compatíveis que cabem no orçamento"]
    D --> E["Enviar prompt novo ao agente"]
    B -->|"Não"| E
    E --> F["Validar a resposta e executar os comandos aplicáveis"]
    F --> OBS["Extrair diagnósticos e contar recorrências da suíte"]
    OBS --> SCOPE["Vincular a observação à edição de implementação avaliada quando compatível"]
    SCOPE --> G["Registrar resultado e seleção em retry_memory"]
    G -->|"Falha com nova tentativa na etapa"| A
    G -->|"Etapa encerrada"| H["Encerrar a memória local da etapa"]
```

Na raiz do projeto, abra `.harness/run_log.json` após a execução e procure `results[].attempts[].retry_memory`. Na execução isolada, o diário em `.harness/state/` também contém esses registros. Por exemplo, `included: [2, 1]` indica que a chamada recebeu informações das tentativas 2 e 1, nessa ordem. Consulte `observation` nas tentativas de origem para ver os dados e `chars` na tentativa atual para medir o acréscimo. Uma tentativa sem chamada ao agente pode não ter memória.

O campo `scope` identifica a combinação de tarefa, critérios, comandos e revisões locais das regras e dos arquivos de contexto. Para arquivos com até 1 MiB, o EvoHarness compara o conteúdo. Acima disso, compara tamanho e data de modificação. Em `omitted`, procure `context_changed` para contexto incompatível, `duplicate` para registro repetido, `history_limit` para o limite de três registros e `budget` para falta de espaço. O arquivo de log serve para auditoria. A próxima execução usa a política de reaproveitamento descrita a seguir.

### Reaproveitamento entre execuções

Para [selecionar uma candidata](recuperacao-por-evidencia.md#mel-52), use `--restore-candidate ID` com uma única tarefa isolada. Para uma tentativa anterior, acrescente `:N` ao ID da execução. Conte a partir de 1 em `attempts`. O EvoHarness verifica a compatibilidade, apresenta o resumo das mudanças e pede confirmação antes de restaurar em uma nova árvore. Sem confirmação ou sem candidata válida, a tarefa para antes de chamar o agente.

Na raiz do projeto, repita o comando isolado após uma interrupção ou entrega parcial. Com `reuse_candidate: true` (padrão), o EvoHarness procura nos diários locais, do mais recente ao mais antigo, uma candidata para a mesma tarefa, fonte, publicação de entrada, branch e commit base. Uma rodada vazia não apaga o trabalho anterior. A retomada explícita com `--resume` segue seu próprio fluxo.

O EvoHarness confere o plano, o checkpoint (árvore Git salva), o índice e os arquivos da worktree anterior, os caminhos permitidos e os limites atuais. Copia a árvore para uma nova worktree e mantém a anterior intacta. Para cada teste criado pelo agente, redescobre o comando e repete a prova na árvore original do teste, inclusive os controles de entradas textuais quando aplicáveis. Se faltar evidência válida, busca outra candidata ou volta ao planejamento a partir da base.

O diário registra a origem em `reused_from`. A validação inicial usa os comandos atuais. Quando tudo passa, o EvoHarness pode concluir sem chamar o agente. Uma falha funcional orienta a correção. No fluxo guiado, a fase `revalidation` registra o resultado por critério e os critérios pendentes seguem o fluxo normal. A regressão configurada continua obrigatória. Para comparar com uma rodada a partir da base, acrescente `--no-reuse-candidate`. A opção `--reuse-candidate` prevalece sobre o YAML.

**Histórico sem candidata.** Numa nova rodada isolada, o EvoHarness consulta os registros em `.harness/state/` e exige correspondência do contrato, da fonte, da branch e do commit base. Se houver decomposição, o plano também deve coincidir. A primeira chamada de cada etapa recebe o diagnóstico da última tentativa registrada naquela etapa se ela falhou. O prompt indica a origem do diagnóstico e que a nova worktree parte do commit base. A aprovação continua sujeita aos aceites da rodada atual.

Com `agent_restart: true`, o agente pode pedir reinícios nas etapas que oferecem essa opção, até o limite de `max_agent_restarts` por tarefa. O padrão do limite é `1`. O EvoHarness registra cada decisão aceita como `agent_restart`, volta ao início da tarefa e revalida o estado atual dos arquivos. As chamadas focadas em um critério do fluxo guiado seguem o ciclo daquele critério até a aprovação ou o bloqueio.

### Atividades internas

A proposta interna identifica o critério obrigatório que ela destrava, o objetivo, o motivo e o comando para conferir o resultado. A chamada do agente pai termina antes de o filho rodar. O limite `max_internal_tasks` vale para toda a cadeia e tem padrão `3`. Cada proposta aceita consome uma vaga. Com `0`, o agente segue o fluxo comum.

Quando o filho passa no aceite, o EvoHarness recomeça a atividade pai pela validação inicial no estado atual dos arquivos. Caso precise chamar o agente, usa um novo prompt com a evidência obtida. Se uma dependência falhar ou a cota impedir sua criação, a atividade original fica pendente. O log mantém os vínculos entre pais e filhos e as respectivas evidências. A aprovação e a publicação pertencem à tarefa original.

### Seleção do teste de aceite

Desde a versão `0.35.0`, o EvoHarness usa um registro ordenado para descobrir o comando de cada teste de aceite. Se houver comando explícito, o EvoHarness preserva o comando e verifica a autorização existente. A descoberta considera apenas os caminhos permitidos pela etapa. Um conjunto vazio exclui todos os arquivos.

| Ordem | Adaptador | Exemplo para `T001` |
| --- | --- | --- |
| 1 | `python-script` | `tests/acceptance/T001.py` |
| 2 | `node-tap` | Cenários identificados em `tests/*.test.js` |
| 3 | `pytest` | `tests/test_t001.py` |
| 4 | `typescript` | `tests/acceptance/T001.ts` com compilador local |

```mermaid
flowchart TD
    REG["Adaptadores nativos e extensões da chamada"] --> A{"Comando explícito?"}
    A -->|Sim| B["Preservar comando e permissões"]
    A -->|Não| C{"Há outro adaptador na ordem de registro?"}
    C -->|Não| D["Sem comando de aceite"]
    C -->|Sim| E{"Resultado da descoberta"}
    E -->|Sem correspondência| C
    E -->|Runner indisponível informado| D
    E -->|Comando encontrado| F["Autorizar comando descoberto"]
    F --> G["Verificar permissão antes de executar"]
    B --> G
    D --> H["Manter a obrigação pendente até obter evidência"]
```

O contrato em `core/acceptance_adapter.py` entrega uma solicitação imutável a cada adaptador. A função `discover` retorna o comando, `None` se o adaptador não reconhecer o teste ou `Unavailable` quando reconhecer o teste e identificar que falta o runner. A seleção guarda o motivo da indisponibilidade. Por exemplo, confira a instalação de `node_modules/typescript/bin/tsc` se o teste estático ficar sem comando. A regressão geral não substitui o teste obrigatório. Desde a versão `0.36.0`, o adaptador indica o arquivo de referência e os trechos relevantes para a investigação. O núcleo mantém o filtro de arquivos rastreados, a remoção de segredos e o limite de contexto.

### Registro de um adaptador de aceite

Uma integração Python pode acrescentar um runner à CLI durante uma chamada. O processo que inicia o EvoHarness escolhe o código de confiança. A CLI não procura extensões no repositório de destino. O registro não altera o YAML nem a instalação.

Para testar a extensão de exemplo, na raiz do EvoHarness com as dependências de desenvolvimento instaladas, execute `python -m pytest -q tests/test_mel21_extension.py`. Os dois testes verificam o ciclo da CLI e o fim do registro. O [adaptador de exemplo](../tests/mel21_example.py) lê o formato `.equal` e usa o mesmo leitor de relatórios TAP do Node.js. O [teste de integração](../tests/test_mel21_extension.py) cria o runner e o projeto temporário.

Em uma integração própria, exponha uma instância de `AcceptanceAdapter` em um módulo instalado, como `meu_adaptador`. Use este ponto de entrada no ambiente Python que contém o EvoHarness. O argumento de `main` pode ser uma lista de argumentos da CLI. Sem a lista, o EvoHarness usa os argumentos do processo.

```python
from adapters.task_acceptance import register_adapter
from harness import main
from meu_adaptador import ADAPTER

with register_adapter(ADAPTER):
    raise SystemExit(main())
```

O registro exige um nome único e uma função `discover`. Ele acrescenta o adaptador depois dos nativos. Um nome duplicado causa `ValueError` antes da execução. A saída do bloco restaura o registro anterior, inclusive em caso de exceção. O comando retornado pela descoberta recebe autorização do EvoHarness. Construa esse comando com um runner conhecido, respeite `request.includes` e trate caminhos como argumentos. Um comando explícito conserva as permissões de origem.

| Capacidade opcional | Responsabilidade do adaptador |
| --- | --- |
| `supports`, `instructions` e `supplement` | Identificar o projeto, orientar a criação do teste e acrescentar instruções quando cabíveis. As instruções específicas precedem a orientação genérica. |
| `reference` e `hint` | Localizar exemplos rastreados e orientar o reparo da descoberta. |
| `sibling` e `assertion` | Identificar testes de critérios vizinhos e reconhecer asserções da tarefa. |
| `missing_target`, `execution_error` e `contract` | Identificar bloqueios e evidências de contrato. O núcleo decide a transição de fase. |
| `failure_identity` | Reconhecer a repetição da mesma falha em um relatório. |

O registro cobre testes de aceite. A descoberta da suíte de regressão por manifesto continua em `adapters/validation_defaults.py`. Consulte a [MEL-21](backlog-de-melhorias.md#mel-21) para acompanhar os critérios validados.

### Diagnóstico do aceite

Em `tests/*.test.js`, o adaptador Node aceita o identificador completo da tarefa ou do critério seguido de dois-pontos. Também aceita um hífen e um número de cenário antes dos dois-pontos. Por exemplo, `T004:` e `T004-01:` pertencem à tarefa `T004`. Os títulos `T0040:` e `T004-C02:` ficam de fora. A descoberta, o filtro do Node e a leitura do relatório TAP usam essa convenção. Uma exceção genérica não equivale à falha de uma asserção nativa. O agente deve usar `node:assert/strict` para que o adaptador reconheça `ERR_ASSERTION`.

Quando o adaptador não encontra o teste entregue, o EvoHarness informa os caminhos observados pelo Git e o formato esperado. Se o agente declarar arquivos diferentes dos observados em uma entrega de teste dentro do escopo, o EvoHarness preserva a edição para reparo e informa os caminhos reais. Ele só aceita a entrega após validar a resposta e o teste. Uma divergência de escopo ao fim das tentativas pode gerar `AGENT_SCOPE_ERROR`. Edições reais fora de `tests/` continuam sujeitas à restauração e à [recuperação enquanto houver saldo](#recuperação-do-escopo-do-aceite).

#### Tentativas e evidências

Na execução isolada, `max_retries` inclui a primeira chamada de cada etapa. Por exemplo, com o valor 15, duas respostas sem teste deixam 13 tentativas de criação. A implementação recebe seu próprio limite. Se o agente concluir antes, o EvoHarness avança imediatamente. O prazo `timeout_sec` se aplica a cada chamada.

O EvoHarness registra a causa no diário em `.harness/state/` e no relatório final em `.harness/run_log.json`. Durante criação, diagnóstico e implementação, confira `phase_attempt` (posição na etapa), `phase_limit` (limite), `stage_failed`, `error_output` e `failure_occurrence` (ocorrências da falha nessa etapa, agrupadas por critério e casos TAP no aceite da implementação, ou pela saída normalizada do critério quando esses casos não estão disponíveis). Uma aprovação tem zero ocorrências. A repetição orienta uma nova abordagem. Se o agente relata impedimento sem editar o teste preservado, o EvoHarness conserva o arquivo e repassa a justificativa.

A execução pode parar por cancelamento, modificação do checkout principal, esgotamento das tentativas de criação do teste ou expiração da validação. As proteções dos arquivos e a exigência de evidência continuam ativas.

#### Recusas de edição no agente de testes

O campo `attempts[].permission_denials` conta recusas identificadas na sessão ou na saída do agente. Consulte [perfis por etapa](#perfis-por-etapa) para verificar a origem e os limites dessa evidência.

Quando detecta uma recusa, o EvoHarness exibe a contagem e concentra o próximo pedido no arquivo de teste se ainda houver tentativa. O agente usa ferramentas de arquivo e o EvoHarness executa a validação. Se a recusa atingir o próprio teste, confira o caminho solicitado e se o perfil permite editar esse caminho em `tests/`. Mantenha protegidos os arquivos de produto e da especificação.

#### Descoberta no Spec Kit

No Spec Kit isolado, a validação inicial usa aceites declarados. Sem comando declarado para a tarefa ou para o critério específico, a descoberta considera os arquivos alterados na etapa de teste.

### Limites da alteração no Git

Desde a versão `0.28.1`, quando uma tentativa isolada excede `max_changed_files` ou `max_changed_lines`, o EvoHarness informa a fase, os dois totais e os limites no terminal. Por exemplo, em `test_first` (criação do teste de aceite), `23/1000` arquivos e `1099/1000` linhas indicam excesso de 99 linhas. Atingir exatamente o limite é permitido. O Git soma adições e remoções entre a base da etapa e a candidata, incluindo arquivos novos. A contagem independe do trecho de diff registrado.

No diário em `.harness/state/` e em `.harness/run_log.json`, procure `attempts[].diff_limit`. Os campos `files` e `lines` registram os totais. Os campos `max_files` e `max_lines` registram os limites aplicados. A tentativa do agente pode indicar `agent_scope`. Quando a fase termina por esse excesso, o diagnóstico é `DIFF_LIMIT_EXCEEDED`. O registro final `diff_limit` com `agent_called=false` não consome outra chamada.

Na criação inicial do aceite, o EvoHarness restaura a árvore e usa o saldo da fase para nova tentativa. Revise os arquivos auxiliares gerados e reduza o escopo da alteração antes de repetir a execução. Na implementação, se houver critérios suficientes e saldo de subdivisão, o EvoHarness pode dividir a tarefa e continuar. A medição permanece no histórico mesmo quando a recuperação funciona.

### Implementação sem envelope JSON

Desde a versão `0.18.1`, o EvoHarness usa as alterações reais do Git para verificar uma implementação isolada quando o agente termina com código zero e falta uma resposta estruturada legível. Objetos JSON de ferramentas sem campos do protocolo também entram nesse caso. A tentativa precisa ter alterações e pelo menos um comando de aceite obrigatório automatizado conhecido.

O EvoHarness verifica os limites do diff, os caminhos autorizados, os documentos protegidos e a integridade dos testes antes de executar os aceites e as demais verificações. A tentativa registra `validated_without_envelope: true` quando segue por esse caminho, inclusive se o teste falhar. O resultado dos testes orienta a próxima correção. Uma declaração de arquivos divergente, um bloqueio explícito ou um envelope com campos do protocolo inválidos continuam sujeitos às verificações próprias.

Erros de formato consomem o limite de `max_retries` da etapa, incluindo a primeira chamada. Com `max_retries: 15`, três erros de formato permitem uma quarta tentativa. Consulte [tentativas e evidências](#tentativas-e-evidências) para os limites e as condições de parada.

Na execução isolada, `resumo_alteracao` é opcional. O YAML define o limite de exibição por campo textual com `max_envelope_text_chars`, cujo padrão é 500 caracteres. O tamanho do texto não impede a validação dos aceites. Se o envelope estiver malformado, o diagnóstico identifica os campos ausentes, inesperados ou inválidos quando possível. O EvoHarness conserva o diff dentro do escopo na criação do teste e na implementação para corrigir o envelope na próxima tentativa. Se o erro persistir, a tarefa termina com `AGENT_FORMAT_ERROR`.

Quando o agente atinge o timeout na criação do aceite sem deixar uma asserção reconhecida, a tentativa registra `agent_timeout`. Se esse for o motivo do bloqueio final, a tarefa registra `TIMEOUT_EXCEEDED`.

No fluxo guiado do Spec Kit isolado com TDD e sem `--verify`, os itens pendentes de uma tarefa agrupada viram critérios quando o arquivo não declara aceites próprios. O agente cria ou corrige o teste, recebe a falha funcional confirmada e implementa o critério antes de avançar. O prompt inclui o objetivo, os trechos referenciados da especificação e o erro observado. Os testes dos critérios concluídos são protegidos e todos os aceites são reexecutados antes da publicação.

Se `node --test` informar que o arquivo indicado não existe, o EvoHarness registra o critério como inconclusivo e bloqueia a tarefa com `ACCEPTANCE_TEST_NOT_FOUND`. A saída preserva o caminho reportado e orienta a corrigir o comando ou incluir o teste no commit base. A CLI encerra essa execução antes de chamar o agente.

Quando um aceite inicial obrigatório e autorizado retorna erro de execução, o EvoHarness abre o diagnóstico com até `max_retries` chamadas no modo isolado e uma chamada no modo direto. A etapa pode corrigir a preparação do ambiente, as dependências ou as fixtures e deve preservar os comandos e as asserções do teste. Em seguida, o EvoHarness repete o aceite e decide com base no resultado observado.

| Resultado da revalidação | Ação do EvoHarness |
| --- | --- |
| Aceite e demais verificações passam | Aprova a tarefa. |
| O compilador confirma a ausência do tipo novo esperado | Envia o diagnóstico ao agente para implementar e repete o teste de aceite. |
| O teste roda e uma expectativa falha | Envia a falha funcional ao agente em um novo prompt de implementação. |
| O aceite obrigatório continua inconclusivo | Bloqueia a tarefa e conserva a evidência disponível. |

O arquivo `.harness/run_log.json` guarda a evidência inicial em `preflight_criteria_results`, a tentativa com fase `diagnostic` em `attempts` e o resultado final por critério em `criteria_results`. A causa registrada depende da saída do runner. Uma mensagem como `fetch failed` indica falha na requisição, mas por si só é insuficiente para identificar a origem.

### Interrupção com Ctrl+C

Ao pressionar `Ctrl+C` durante o agente ou o teste, a CLI encerra o comando ativo e seus subprocessos, para o lote, grava o resumo e sai com código `130`. A tarefa ativa recebe o estado `INTERRUPTED` e conta em `interrupted_tasks`. Aprovações anteriores continuam registradas e a tarefa interrompida permanece pendente. As alterações locais ficam disponíveis para inspeção. No modo isolado, consulte a worktree e o registro em `.harness/state/`.

## Proposta de execução com sessões curtas

A proposta abaixo descreve como o EvoHarness pode organizar a investigação, o plano e a memória de uma tarefa. Ela prevê uma memória que relaciona obrigações a passos e cartões de contexto por chamada ao modelo.

### Etapas e critérios de avanço

| Etapa | Resultado | Como o Evo valida |
| --- | --- | --- |
| 1. Levantar restrições | Regras da constituição, da especificação e do pedido do usuário, com fonte e escopo. | Cada regra aponta para sua origem. Conflitos que impedem a execução ficam explícitos. |
| 2. Levantar obrigações | Uma condição verificável por requisito da tarefa. | Cada requisito explícito tem cobertura. Suposições ficam identificadas e ambiguidades que afetam a entrega são resolvidas antes da implementação. |
| 3. Investigar o projeto | Inventário de arquivos, trechos, ocorrências e testes relevantes. | Arquivos e trechos existem. Quando o requisito envolve todas as ocorrências, uma busca confirma o inventário inicial. |
| 4. Gerar e revisar os passos | Uma ação por passo, ligada às obrigações, às restrições aplicáveis e à verificação. | Todas as obrigações têm cobertura. Cada passo tem um resultado observável e inclui as regras gerais e específicas aplicáveis. |
| 5. Preparar a verificação | Teste existente, teste novo ou outra evidência definida para a obrigação. | O Evo executa a checagem e distingue falha funcional, erro no teste e problema de ambiente. |
| 6. Executar e verificar um passo | Alteração pontual e evidência atualizada. | Uma sessão nova implementa o passo. O Evo confere os arquivos alterados e roda as verificações aplicáveis. |
| 7. Validar a tarefa completa | Evidências para todas as obrigações e resultado da regressão do projeto. | O Evo reexecuta os aceites específicos e a regressão. Se uma obrigação voltar a falhar, ela é reaberta. |
| 8. Registrar a conclusão | Resultado da tarefa e estado atualizado da fonte de tarefas, quando aplicável. | A aprovação exige evidência de cada obrigação. Em Spec Kit, apenas o Evo marca a tarefa aprovada no checklist. |

Quando a implementação existente já passa na verificação, o Evo registra a evidência e avança. Quando falta cobertura e um teste é viável, uma sessão escreve apenas o teste. O Evo confirma a falha funcional antes de iniciar a correção. Uma suíte genérica de regressão complementa os aceites específicos de cada obrigação.

### Memória estruturada da tarefa

A memória é um registro versionado, mantido pelo Evo durante a execução. Campos e estados são previsíveis. IDs estáveis ligam as regras, as obrigações, os passos e as verificações mesmo quando o plano muda.

| Campo | Conteúdo |
| --- | --- |
| Tarefa | ID, objetivo original e origem do pedido. |
| Restrições | ID, texto, origem, escopo e método de verificação quando disponível. |
| Obrigações | ID, condição observável, fonte, estado e evidências associadas. |
| Inventário | Caminho, trecho ou referência, motivo da inclusão e decisão sobre cada ocorrência relevante. |
| Passos | Ação, arquivos relevantes, obrigações atendidas, restrições aplicáveis e verificações. |
| Verificações | Comando ou procedimento, resultado esperado e vínculo com a obrigação ou com a regra. |
| Evidências | Resultado observado, revisão do código verificada e referência ao log. |
| Próxima ação | Passo selecionado, motivo, última falha relevante e condição para avançar. |

O Evo distingue fatos observados, hipóteses e decisões. O modelo pode sugerir ações e testes. O Evo registra o estado das obrigações a partir dos resultados obtidos. Evidências afetadas por uma mudança posterior são revalidadas antes da aprovação.

#### Restrições em cada passo

O Evo mantém as regras gerais no registro da tarefa e as inclui em cada cartão aplicável. O agente que gera os passos também identifica as regras específicas do trecho em que vai trabalhar. Uma regra geral continua aplicável se o plano esquecer de citá-la.

Cada regra essencial precisa de uma forma de verificação. Quando houver um comando capaz de testá-la, o Evo registra a saída como evidência. Quando a regra exigir revisão, o resultado dessa revisão precisa ser registrado antes da aprovação. Se faltar evidência essencial, a tarefa fica bloqueada.

Por exemplo, uma checagem do manifesto e do arquivo de dependências pode detectar que o Bomber ganhou um pacote proibido. Para impedir o download durante a execução, é preciso controlar o ambiente em que o agente roda.

#### Cartão entregue ao modelo

O Evo gera um cartão de texto a partir da memória. O cartão tem campos em ordem fixa e um teto de contexto por chamada. Se a ação não couber com as restrições e os trechos essenciais, ela é dividida em passos menores.

```text
Etapa: corrigir implementação
Tarefa: trocar “Nome Antigo” por “Nome Novo” nas referências públicas
Passo P02: atualizar o título da página
Obrigação O01: o título deve mostrar “Nome Novo”
Arquivo: public/index.html, elemento <title>
Trecho atual: <title>Nome Antigo</title>
Ação: trocar o título para “Nome Novo”
Restrições:
- R01, constituição: não introduzir dependências externas
- R02, pedido do usuário: preservar identificadores internos
Última falha: a checagem V03 ainda encontrou “Nome Antigo” no título
Verificação: executar V03 e a checagem de dependências
Resultado esperado: novo título presente e nenhuma dependência adicionada
```

O cartão carrega uma decisão por vez. A memória mantém o inventário completo e as saídas extensas. Em uma tarefa de renomeação, a busca final é comparada com o inventário. Cada ocorrência deve ter sido alterada ou ter uma justificativa registrada para ser preservada.

### Retomada após revisão recusada

Na raiz do projeto, use `evoharness run --resume ID` quando a revisão do teste perdeu cenários e o diário preservou a implementação do critério. Substitua `ID` pelo identificador do arquivo em `.harness/state/`, sem a extensão. O comando `--continue-implementation` é específico da etapa de implementação.

Desde `0.42.1`, quando a última revalidação da revisão registra `agent_scope` sobre a candidata preservada, o EvoHarness confere a fonte, a branch, o checkpoint, o comando de aceite e a árvore do teste original. Exige que a revisão se limite a um teste novo. O agente de testes recebe a versão anterior à implementação para corrigir a asserção sem trocar os nomes. O limite `max_retries` considera as chamadas de teste já registradas para o critério.

A correção precisa falhar na base, manter os cenários e passar nas validações da candidata. Só depois o EvoHarness segue para os próximos critérios e para a validação final. Se o agente renomear casos de novo, a implementação anterior permanece preservada. Se o saldo terminar, consulte o diário e revise a evidência antes de iniciar outra execução. Se interromper a retomada, o terminal informa o caminho do diário e devolve o código `130`.

### Retentativas e retomada

Na implementação isolada por critério, `run --resume ID --continue-implementation` pode continuar uma candidata com falha registrada no aceite ou em `verify_suite`. O EvoHarness confere o contrato, a fonte, a branch, o commit base e a árvore exata da worktree. Em seguida, confere o comando de aceite descoberto contra a evidência registrada e chama o agente para corrigir a falha sobre a implementação preservada. Os critérios restantes seguem pelo fluxo normal.

Se um critério posterior bloquear durante a investigação, a criação do teste ou a implementação, o resultado parcial conserva a evidência dos critérios anteriormente aprovados na worktree. O resultado da tarefa inteira continua pendente até a validação final.

- **Plano incompleto.** Voltar à investigação ou à geração dos passos para cobrir a obrigação ausente. Preservar as regras e as evidências válidas.
- **Falha funcional.** Abrir uma sessão nova com o passo afetado, o resultado esperado e a saída relevante do teste.
- **Teste quebrado ou ambiente indisponível.** Diagnosticar o teste ou o ambiente antes de editar a implementação.
- **Regressão em obrigação aprovada.** Reabrir a obrigação afetada e registrar a verificação que voltou a falhar.
- **Mesma falha sem mudança relevante.** Exigir uma nova hipótese ou registrar o bloqueio ao atingir o limite. O registro inclui o passo, a evidência disponível e o que falta para avançar.

Em uma retomada, o Evo lê a memória, confere se as fontes da tarefa mudaram e reaproveita as evidências que ainda se aplicam. Cada sessão recebe um cartão novo, com os trechos atuais e a falha relevante.

### Primeira validação da proposta

Usar a calculadora CLI para exercitar o ciclo com uma implementação incompleta, um teste quebrado e uma tarefa já atendida. Conferir se o Evo escolhe, respectivamente, corrigir a implementação, diagnosticar o teste e aprovar com evidência existente. Medir também o tamanho de cada cartão e verificar que nenhuma obrigação ou restrição essencial fica de fora.

## Planejamento de cada tarefa

No TDD isolado sem candidata reaproveitada, o EvoHarness usa `planning_agent_cmd` para planejar cada tarefa. Se não houver perfil de planejamento, usa `agent_cmd`. Isso vale para `--task`, `--tasks-file` e `--speckit`. Com `--no-decompose` ou `decompose: false`, o EvoHarness mantém o fluxo anterior. A seleção do lote com `--plan-only` ocorre antes do planejamento e dispensa o agente.

O EvoHarness numera trechos do objetivo ou de cada critério. O agente pode responder `{"atomic":true}` para manter o contrato ou agrupar os números em ordem de execução. Por exemplo, em “Entregar resultados: publicar alfa, publicar beta”, `{"shared":[1],"units":[[2],[3]]}` mantém a introdução nas duas unidades. O agente escolhe a ordem. O EvoHarness recupera os textos da fonte e confere a estrutura do plano. Essa checagem não comprova que a divisão faz sentido para o negócio.

- O plano admite até 12 grupos. Cada número deve aparecer uma vez. Os grupos não podem misturar critérios. Apenas tarefas com um critério podem compartilhar trechos. Revisões humanas e critérios opcionais permanecem inteiros.
- O EvoHarness conserva os comandos de aceite originais. Ele cria identificadores como `C01` para partes do objetivo ou `A-U01` para partes do critério `A`. A origem de cada parte continua vinculada à tarefa.
- A [recuperação de planos inválidos](#recuperação-de-planos-inválidos) respeita o limite de `max_retries`. Uma edição detectada durante o planejamento bloqueia a tarefa e o EvoHarness restaura a árvore anterior. A CLI registra a fase `planning` e o diário em `.harness/state/` guarda o plano em `decomposition`.
- Cada nova unidade passa pela criação do teste de aceite, confirmação da falha e implementação. O EvoHarness reexecuta os aceites anteriores e a suíte configurada. Ao final, valida o conjunto antes de integrar a tarefa. Nenhuma unidade altera o checklist individualmente.
- Quando a candidata permite `--resume ID --continue-implementation`, o EvoHarness confere o plano salvo e retoma o trabalho na mesma worktree. Uma execução nova solicita um plano novo.

#### Recuperação de planos inválidos

Quando um dos erros recentes aponta para `deliveries[i].name`, o EvoHarness procura identificadores entre crases nos trechos numerados da tarefa. O pedido de correção pode incluir `symbol_candidates`, uma lista de até 24 pares distintos de número do trecho e nome. Cada nome deve ter até 80 caracteres e formar um identificador simples. Caminhos com barras ou pontos ficam de fora. Um nome presente em dois trechos aparece com os dois números.

O agente decide quais símbolos são públicos. O EvoHarness valida o plano completo e mantém os critérios de aceite. Se as sugestões ultrapassarem `max_context_chars`, o EvoHarness as omite antes de reduzir o histórico de erros. A lista fica apenas no pedido ao agente, fora de `planning_rejection`.

Quando o planejamento bloquear, confira `results[].attempts[]` em `.harness/run_log.json` ou `attempts[]` em `.harness/state/<id>.json`. Desde a versão `0.37.0`, cada rejeição de formato tem um objeto `planning_rejection`. As demais tentativas podem ter valor nulo e registros antigos podem omitir o campo.

| Campo | Como interpretar |
| --- | --- |
| `field`, `reason` | Identificam a regra rejeitada. `json` indica falha de leitura, `plan` indica estrutura externa inválida e `deliveries[0].kind` indica a natureza do primeiro símbolo. |
| `sample`, `truncated` | Mostram até 384 caracteres da estrutura e indicam corte. O EvoHarness mantém nomes de campos conhecidos, índices limitados e classificações predefinidas. Substitui texto livre e chaves desconhecidas. Se o JSON for ilegível, mostra apenas pontuação estrutural e marcadores. |
| `cycle.period`, `cycle.repetitions` | Aparecem na rejeição que encerra o ciclo. Indicam quantas respostas formam o padrão e quantas vezes ele se repetiu. |

Na raiz do projeto, execute `evoharness audit` após um bloqueio. O relatório em `.harness/improvements.md` orienta a comparar `planning_rejection` ou, em registros anteriores, `error_output`.

O EvoHarness não transmite a saída bruta do planejador ao terminal. Em cada novo pedido, apresenta os dois formatos completos e até três diagnósticos distintos recentes. Se faltar espaço, remove os diagnósticos antigos antes de considerar o contexto insuficiente. Os trechos da tarefa e as restrições são preservados. Se o símbolo estiver em um único trecho diferente do indicado, o pedido de reparo informa o número desse trecho. O agente ainda precisa entregar a correção. O validador confere o objeto JSON externo inteiro e recusa campos duplicados. Não copie o exemplo de resposta para outra tarefa sem conferir os trechos.

O EvoHarness compara a árvore Git, o campo rejeitado, o motivo e o conteúdo do plano. Para JSON legível, ignora diferenças de indentação e ordem das chaves. Para saída ilegível, compara o texto sem espaços nas extremidades. A comparação usa uma assinatura temporária, sem gravar a resposta original rejeitada. Um diagnóstico igual com conteúdo diferente não basta para confirmar um ciclo.

| Diagnóstico final | Quando ocorre | Próxima ação |
| --- | --- | --- |
| `PLANNING_CYCLE` | Um padrão de uma a quatro rejeições se repete três vezes seguidas. Três planos idênticos ou seis planos alternados bastam. | Compare os campos rejeitados e ajuste as instruções do planejador ou esclareça os símbolos e trechos na origem antes de repetir a tarefa. |
| `PLANNING_FORMAT` | O orçamento termina com formato inválido e sem ciclo confirmado. | Confira a estrutura, as referências de origem e os valores aceitos. |
| `PLANNING_AGENT` | A última chamada falha e não há saldo. Falhas de execução interrompem a sequência de rejeições. | Confira o código de saída, a disponibilidade do agente e o tempo limite. |
| `PLANNING_SCOPE` | O agente altera a árvore na fase de leitura. | Revise as permissões do planejador. O EvoHarness restaura a árvore e bloqueia a tarefa. |

A comparação começa de novo para cada planejamento. Um plano válido segue para a validação inicial ou a criação do teste de aceite. Nenhuma rejeição autoriza implementar ou marcar o checkbox. O limite de `max_retries` continua valendo quando for menor que o necessário para confirmar um ciclo. Essa regra não altera a investigação, a escrita de testes nem a implementação.

#### Classificação das entregas

Desde a versão `0.31.0`, consulte `decomposition.deliveries` no diário em `.harness/state/` para ver como o planejador interpretou cada símbolo público citado. Por exemplo, para o trecho 1 “Criar o tipo Result em src/public.api”, o agente pode devolver o plano abaixo.

```json
{"atomic":true,"deliveries":[{"row":1,"name":"Result","target":"src/public.api","kind":"type","availability":"new"}]}
```

O campo `row` identifica o trecho original antes de qualquer reordenação. O EvoHarness confere se `name` aparece nesse trecho e se `target` aparece nos trechos, no objetivo enviado ou nos caminhos permitidos. Use `null` quando faltar o caminho. O agente pode classificar vários símbolos por trecho. Cada combinação de trecho, alvo e nome deve ser única.

| Campo | Valores |
| --- | --- |
| `kind` | `type` indica uma declaração estática, `value` um valor disponível na execução, `both` ambos os papéis e `unknown` uma natureza incerta. |
| `availability` | `new` indica criação, `existing` indica um símbolo existente e `unknown` indica falta de informação. |

O mesmo campo cabe em planos com `shared` e `units`. A lista vazia indica ausência de classificações. Planos anteriores sem o campo continuam válidos. Se o agente enviar dados inválidos, o EvoHarness registra `planning_format` e pede a correção enquanto houver tentativas e nenhum ciclo confirmado. A classificação é uma hipótese textual. Ela não comprova a existência do símbolo, não autoriza edições e não altera a decisão de aceite.

## Resultado do teste antes da implementação

Desde a versão `0.32.0`, consulte `results[].attempts[].red_check_outcome` em `.harness/run_log.json` ou `attempts[].red_check_outcome` no diário isolado. O campo descreve a verificação principal do teste de aceite criado pelo agente. Ele fica nulo quando essa verificação não ocorreu. Registros anteriores podem omitir o campo.

| Resultado | Evidência e interpretação |
| --- | --- |
| `PASSED` | O teste já passou. Consulte a decisão da tentativa e os controles adicionais antes de concluir que o requisito está atendido. |
| `BEHAVIOR_FAILURE` | O runner indicou falha funcional e o EvoHarness reconheceu uma asserção. A tentativa de criar o teste pode ter `passed=true` porque reproduziu a falha procurada. |
| `CONTRACT_MISSING` | O diagnóstico confirma a ausência do tipo planejado. O agente pode implementar e o EvoHarness repete o teste antes de aprovar. |
| `INVALID_TEST` | O EvoHarness identificou um alvo de teste ausente ou uma falha incondicional. Revise o teste. |
| `ENVIRONMENT_FAILURE` | A verificação excedeu o tempo permitido ou o ambiente isolado informou falha de inicialização. Confira o ambiente e os limites. |
| `INCONCLUSIVE` | Faltou evidência para atribuir a falha. Consulte `error_output`. Uma mensagem de importação ausente sozinha entra aqui. |

Desde a versão `0.33.0`, o EvoHarness registra `CONTRACT_MISSING` quando o comando de aceite retorna código `2` e um único diagnóstico do TypeScript em inglês, sem formatação. O adaptador confere linha e coluna no arquivo alterado da cópia que o runner executou.

Para reconhecer a ausência do módulo (`TS2307`) ou da exportação (`TS2305`), o adaptador exige uma importação de tipo em uma linha, como `import type { Result } from './result.ts';`. O caminho relativo com extensão `.ts` e o símbolo devem coincidir com uma entrega `new` de natureza `type` ou `both` do plano aprovado. Sem essa correspondência ou com diagnósticos adicionais, a falha de código `2` permanece `INCONCLUSIVE`.

Desde a versão `0.34.0`, o EvoHarness aceita `CONTRACT_MISSING` para iniciar a implementação mesmo sem asserção em tempo de execução. O agente deve verificar a estrutura exigida no teste de aceite. O EvoHarness repete o teste após a mudança. Se o tipo existir mas faltar um campo exigido pelo teste, a tarefa continua pendente.

Para testar uma declaração nova, o agente cria `tests/acceptance/T01.ts`, substituindo `T01` pelo identificador da tarefa. Nesse caminho, a importação de um arquivo da raiz usa `import type { Result } from '../../result.ts';`. O EvoHarness procura primeiro os testes Python e JavaScript convencionais. Para o teste estático, usa Node.js e `node_modules/typescript/bin/tsc` do projeto original, inclusive na execução isolada. O comando verifica o arquivo com `--noEmit --pretty false --allowImportingTsExtensions --skipLibCheck --strict --target esnext --module nodenext`. Esse teste pontual não cobre toda a configuração do projeto. Mantenha a regressão configurada.

Se não houver compilador local, confira a instalação das dependências do projeto. Sem plano correspondente ou com erro alheio, o EvoHarness pede reparo enquanto houver tentativas. A coleta de `CONTRACT_MISMATCH` continua pendente. Consulte a [CT05-11-06](avaliacao-de-contratos.md#resultado-ct05-11-06).

Consulte `stage_failed` e `passed` para saber a decisão da tentativa.

## Proposta de protocolo compacto

A [MEL-11](backlog-de-melhorias.md#mel-11--decompor-tarefas-e-avaliar-um-protocolo-compacto-para-modelos-pequenos) já inclui o planejamento por trechos. A proposta abaixo investiga a escolha da representação de cada etapa pelo adaptador do modelo.

```mermaid
flowchart TD
    A["Solicitação ou tarefa de uma fonte estruturada"] --> B["Interpretar e decompor em etapas verificáveis"]
    B --> C["Modelo estruturado da etapa com requisitos, escopo e aceite"]
    C --> D["Adaptador escolhe o formato e conta tokens com o tokenizer disponível"]
    D --> E["Prompt compacto com instruções em inglês"]
    E --> F["Modelo recebe uma etapa"]
    F --> G["Resposta estruturada"]
    G --> H["Validar estrutura, escopo e aceite da etapa"]
    H -->|"Falha corrigível"| D
    H -->|"Etapa aprovada e há outra pendente"| C
    H -->|"Última etapa aprovada"| I["Revalidar todos os critérios da tarefa original"]
```

## Reinicialização do projeto

Use `evoharness reset` para visualizar a limpeza na raiz do projeto. O EvoHarness lista os itens de primeiro nível de `.harness/`, as worktrees, as branches temporárias reconhecidas e as skills gerenciadas que serão removidas. A prévia funciona mesmo com um YAML inválido e dispensa uma chamada ao agente.

Após salvar o que quiser manter fora de `.harness/`, execute `evoharness reset --apply`. O EvoHarness refaz a inspeção sob o bloqueio de execução do projeto. O comando descarta as alterações locais das worktrees de execução e remove as branches correspondentes. Uma branch órfã precisa de um diário que a vincule ao caminho da execução. O EvoHarness limpa a pasta local, preserva o arquivo de controle `run.lock` e usa o instalador para recriar o YAML, o registro de versão e as skills padrão. As skills personalizadas permanecem. A opção `--agent` aceita os mesmos agentes de `init`.

A limpeza é destrutiva e não oferece desfazer. Se o sistema operacional ou o Git impedir uma remoção durante a aplicação, revise a mensagem, resolva a pendência e confira uma nova prévia. Para manter a configuração, use `clean` em vez de reinicializar.

```mermaid
flowchart TD
    A["Selecionar a raiz com reset"] --> B{"Recebeu --apply?"}
    B -->|"Não"| C["Inspecionar e mostrar prévia sem gravar"]
    B -->|"Sim"| D{"Conseguiu bloquear o projeto?"}
    D -->|"Não"| E["Aguardar o fim da execução ativa"]
    D -->|"Sim"| F{"Caminhos e worktrees seguros?"}
    F -->|"Não"| G["Informar o impedimento antes de excluir"]
    F -->|"Sim"| H["Remover worktrees e branches identificadas"]
    H --> I["Limpar dados e reinstalar a configuração padrão"]
```

| Bloqueio | Ação possível |
| --- | --- |
| Outra execução mantém o bloqueio do projeto | Aguarde o fim da execução ou interrompa-a pelo terminal de origem. |
| Há arquivos versionados em `.harness/` | Confira `git ls-files -- .harness` e revise os arquivos que devem permanecer no Git. |
| O caminho aponta para outro local ou existe um repositório aninhado | Confira o caminho informado e mova o conteúdo independente para fora da área de limpeza. |
| Worktree bloqueada ou de outra origem dentro da pasta | Consulte `git worktree list --porcelain` e resolva a pendência antes de repetir a prévia. |

## Revisão do teste de aceite

Na implementação, o EvoHarness compara os nomes dos cenários que falharam por critério. O adaptador lê o relatório completo com dados sensíveis mascarados antes do corte de linhas. A tentativa guarda os nomes em `criteria_results[].failed_cases`. Se o adaptador não identificar cenários, o EvoHarness usa a saída disponível. O limite de linhas continua valendo para o texto exibido.

O agente de implementação continua impedido de editar testes. Quando o teste JavaScript espera que uma função vazia lance uma exceção com `assert.throws` ou `assert.rejects`, o EvoHarness devolve a localização ao agente de testes antes de pedir a implementação.

Na versão `1.27.1`, duas reprovações do mesmo caso podem ter causas diferentes. O EvoHarness compara o critério, os nomes dos casos com suas repetições e os identificadores de asserção em `criteria_results[].failure_sites`. Uma asserção nova recebe contagem própria em `failure_occurrence`. Isso permite usar o saldo da etapa sem reiniciar o orçamento nem aprovar o critério. Uma alternância continua sujeita à investigação.

Em TAP, o adaptador procura o primeiro quadro da pilha de uma asserção no arquivo do teste. Usa linha e coluna para distinguir verificações e ignora duração e valores recebidos. Em Python, pode usar a expressão de asserção isolada ou destacada pelo pytest. A localização é uma pista. Duas condições avaliadas pelo mesmo auxiliar podem compartilhar a mesma localização. Se a primeira falha de um grupo de casos nomeados não informar localização, a comparação continua pelos nomes. Se a informação desaparecer depois, o EvoHarness mantém a última referência desse grupo. Após uma revisão, a nova validação serve de referência.

Na execução isolada, na terceira reprovação equivalente do teste de aceite, o EvoHarness verifica se há um único teste novo em `tests/`, uma alteração separada no produto e saldo em `test_first`. O agente de implementação continua sem permissão para editar o teste. Se o adaptador reconhecer que o teste usa apenas dados locais, o EvoHarness pede revisão diretamente ao agente de testes. Essa detecção é heurística em JavaScript e Python.

Desde `0.42.2`, a mesma regra vale para uma nova execução isolada que recupera um teste gerado. O EvoHarness associa a base Git à árvore do teste em `reused_tests` depois de redescobrir o comando e confirmar a falha funcional. Essa associação vale apenas para a tarefa ou o critério correspondente. O agente de testes recebe a árvore anterior à implementação, mesmo quando a candidata já contém mudanças no produto. A diferença entre a base e essa árvore deve conter somente um teste novo. Testes presentes na base continuam protegidos. Quando a implementação de uma tarefa simples falha e a revalidação após a revisão passa, o relatório registra `PASSED` com diagnóstico `RECOVERED_AFTER_RETRY`.

Desde a versão `0.38.0`, para os demais testes elegíveis, defina `planning_agent_cmd` para obter uma investigação independente. Com o valor padrão `null`, o agente de implementação continua recebendo as falhas. Na fase `acceptance_investigation`, o planejador recebe o objetivo, o resultado do runner e trechos das alterações. O EvoHarness verifica se as citações `test_evidence` e `product_evidence` aparecem nas respectivas linhas adicionadas. O planejador cita os dois trechos antes de justificar a decisão em uma frase e indicar a origem. A atribuição da causa é uma avaliação do planejador.

| Resultado em `investigation.origin` | Decisão |
|---|---|
| `test` | O agente de testes recebe as evidências e pode revisar apenas o teste novo. |
| `product` | A próxima tentativa disponível recebe o diagnóstico. Se a mesma falha voltar, a etapa termina. |
| `unknown` ou evidência inválida | A etapa termina. Confira `error_output` e os trechos antes de repetir. |

Se a investigação alterar a árvore, o EvoHarness restaura a candidata e registra `investigation_scope`. Quando houver revisão, o EvoHarness segue estas etapas.

1. O EvoHarness guarda a candidata e apresenta ao QA o produto anterior à implementação com o teste original. O diário marca `acceptance_review: true`.
2. O QA pode alterar somente esse teste. O comando deve continuar igual e reproduzir uma falha funcional na base. Se a revisão falhar, o EvoHarness restaura a candidata e registra o impedimento. Confira `error_output` e o arquivo indicado no diário.
3. O EvoHarness reaplica apenas o teste corrigido e registra `revalidation` sem chamar o modelo. Se o mesmo critério falhar, o EvoHarness verifica a origem antes de devolver a tarefa ao agente de implementação. A aprovação continua sujeita às validações do projeto.

### Quando o teste revisado continua falhando

Na versão `1.26.1`, o EvoHarness mantém a base do teste gerado separada da candidata. Com `planning_agent_cmd`, uma nova investigação em modo de leitura compara o teste revisado, o produto preservado e o resultado atual. Confira `attempts[].phase` no diário.

| Evidência | Próxima ação |
| --- | --- |
| `acceptance_investigation` aponta o teste com trechos verificáveis | O agente de testes recebe o diagnóstico atualizado e uma estratégia diferente. A etapa `test_first` só pode editar o teste novo. O EvoHarness exige falha funcional na base e executa `revalidation` na mesma implementação. |
| A investigação aponta o produto | A próxima implementação recebe o diagnóstico. Com dúvidas habilitadas, o EvoHarness aguarda a decisão antes de prosseguir. Se os mesmos casos falharem de novo, confira o diário e a candidata preservada. |
| Evidência inválida, inconclusiva ou alteração durante a investigação | A tarefa fica pendente. Confira a origem registrada e os casos com falha. Uma alteração indevida é revertida. |
| Sem planejador configurado | Uma falha funcional revelada ao fortalecer um teste insuficiente ou uma decisão humana pelo canal de dúvidas permite nova implementação com saldo. Nos demais casos, examine o teste e a candidata preservada. |

O ciclo admite até três revisões revalidadas, sempre dentro do saldo da fase de testes. Cada pedido de revisão admite até três chamadas, incluindo edições recusadas. Na recuperação de um teste insuficiente, permanece o limite conjunto de três chamadas. Se a revalidação continuar falhando no limite, examine o último resultado antes de retomar. Um nome de caso repetido, sozinho, não comprova erro no teste.

O adaptador de TAP, formato de relatório de testes, compara os nomes e a quantidade de ocorrências dos cenários ativos nos dois relatórios. Se um cenário desaparecer ou virar `SKIP` ou `TODO`, o EvoHarness restaura a candidata anterior e registra `agent_scope`. A comparação não comprova equivalência semântica de asserções com o mesmo nome.

## Controles da candidata isolada

Desde `0.39.0`, o EvoHarness verifica os arquivos novos e mede se o teste de aceite detecta a ausência de cada propriedade identificada pelo adaptador. A execução com `--isolated` aplica os controles automaticamente. A configuração do agente e o comando de aceite permanecem os mesmos.

### Gravação do diário

A partir de `1.1.2`, quando o sistema recusa a substituição de um arquivo de estado com `PermissionError`, o EvoHarness aguarda 10, 20, 40 e 80 milissegundos antes das próximas tentativas. Ele usa o mesmo arquivo temporário sem chamar o agente novamente. Se as cinco tentativas falharem, o EvoHarness informa o erro e preserva a versão anterior. Confira as permissões do diretório e os programas que mantêm o arquivo aberto antes de tentar novamente.

### Arquivos temporários

Ao conferir o diff do agente e antes de publicar, o EvoHarness rejeita arquivos novos com sufixos `.tmp`, `.temp`, `.swp`, `.bak` ou `~`. Na raiz de `tests/`, também rejeita arquivos ocultos e arquivos `.txt` vazios. As exceções para arquivos ocultos são `.gitignore`, `.gitkeep` e `.gitattributes`. Arquivos já rastreados na base e caminhos exatos solicitados no objetivo, nos critérios ou em `allowed_paths` mantêm as regras normais de escopo.

O diagnóstico `agent_scope` lista os caminhos recusados. O EvoHarness restaura a etapa e, se houver saldo, pede ao agente que entregue somente os arquivos necessários. Na publicação, uma candidata com esses resíduos fica bloqueada. Se o arquivo for uma entrega intencional, informe o caminho exato na tarefa.

### Atividade durante a chamada

Quando a integração fornece eventos, consulte `attempts[].tool_activity`. O adaptador entrega a sequência da chamada em andamento por `AgentRunner.activity_source`. Cada evento informa a ação e uma chave que distingue os pedidos. O núcleo conta consultas (`reads`) e edições (`edits`) concluídas. Uma edição concluída ainda precisa passar pelas verificações de escopo e de aceite. O resumo não grava as chaves nem o conteúdo consultado.

O adaptador do OpenCode consulta em modo de leitura os metadados da sessão privada gerenciada. Consultas ao mesmo arquivo com intervalos diferentes contam como pedidos distintos. Sem uma fonte compatível, o resumo fica vazio e os limites da chamada continuam valendo.

```mermaid
flowchart TD
    A["Executar agente"] --> B{"Sequência repetida durante a chamada?"}
    B -->|"Sim"| C["Avisar uma vez e continuar a chamada"]
    B -->|"Não ou sem eventos"| D["Aguardar o resultado"]
    C --> D
    D --> E{"Há nova tentativa da mesma tarefa e fase?"}
    E -->|"Não"| F["Seguir a decisão do fluxo normal"]
    E -->|"Sim"| G{"Como terminou a chamada?"}
    G -->|"Em repetição"| H["Pedir outra abordagem ou a indicação do bloqueio"]
    G -->|"Tempo esgotado após pelo menos 12 consultas sem edição"| I["Concentrar a análise no critério que falhou"]
    G -->|"Outro resultado"| J["Usar a orientação habitual"]
```

O EvoHarness identifica seis pedidos iguais consecutivos ou três repetições consecutivas de um bloco de dois ou três pedidos. A tentativa registra `repetition` se isso ocorreu em algum momento e `repeating` se a chamada terminou assim. Uma edição encerra a sequência. Se os dois motivos para mudar a orientação coincidirem, a repetição tem prioridade.

### Sensibilidade do teste de aceite

Desde `1.1.0`, o adaptador pode fornecer uma cópia com estrutura equivalente para validar um teste de aceite gerado. Se o teste passar na candidata e falhar funcionalmente nessa cópia, o EvoHarness registra `weak_acceptance` e segue as regras de revisão. O controle nunca altera o produto original.

O adaptador TypeScript reconhece um campo explícito como `Item.part` que usa diretamente uma interface auxiliar privada no mesmo arquivo. Para renomeá-la na cópia, o adaptador exige uma declaração simples iniciada na primeira coluna, um único uso e um nome livre no contrato. Ele preserva nomes exportados. Para `Item.part.id`, o adaptador também testa a retirada de `id` em uma interface local reconhecida, mantendo `part`. Esses controles cobrem formas simples e não demonstram equivalência geral de tipos.

Escreva o nome exato da interface e do campo no critério, por exemplo `Item.código`. Desde `0.42.3`, quando o adaptador TypeScript encontra a declaração `export interface Item {`, cada propriedade explícita precisa de uma verificação independente. Se o agente declarar apenas `codigo`, o EvoHarness registra `control_error`, marca o critério como `INCONCLUSIVE` e impede a publicação. Confira a grafia no contrato, no produto e no teste. A verificação diferencia acentos e maiúsculas.

O adaptador examina arquivos `.ts` modificados de até 1 MiB. Reconhece propriedades simples de primeiro nível terminadas com `;`, inclusive nomes entre aspas simples ou duplas e uniões com um membro por linha iniciado por `|` após os dois-pontos. Campos com sintaxe que o adaptador não consegue isolar também ficam inconclusivos em uma interface reconhecida. O nome do próprio arquivo, como `Item.ts`, não conta como referência a uma propriedade. O controle não comprova a presença da própria interface. Declarações genéricas, aliases de tipo e arquivos fora desse escopo continuam dependendo dos demais testes.

1. Depois de aprovar o aceite e as verificações configuradas, antes da primeira remoção, o EvoHarness repete o comando do critério obrigatório em uma cópia temporária da árvore Git. Essa cópia precisa passar sem alterações.
2. Para cada propriedade identificada, o adaptador gera uma versão sem aquele campo. O EvoHarness executa o mesmo comando em outra cópia. A remoção deve provocar uma falha funcional. As cópias são descartadas ao final de cada verificação.
3. Se o teste continuar passando, o EvoHarness registra `weak_acceptance`, marca o critério como `INCONCLUSIVE` e informa os campos ignorados. Se houver um único teste novo elegível e saldo em `test_first`, solicita a [revisão do teste de aceite](#revisão-do-teste-de-aceite) imediatamente. O QA recebe a base anterior à implementação. A candidata preservada precisa passar novamente no aceite, na regressão e nos controles. Sem revisão elegível ou se o teste continuar fraco, não há publicação.
4. Se a cópia original falhar ou o comando da mutação apresentar erro de execução, consulte `control_error` e corrija o ambiente ou o validador. O EvoHarness não considera esse erro uma comprovação do critério.
5. Antes da publicação, o EvoHarness repete as verificações, inclusive para candidatas reaproveitadas. A execução pode demorar mais porque cada propriedade exige outra chamada ao runner.

No diário, consulte `validation_durations_sec` na implementação e em `revalidation`. A chave `control:objetivo` mostra o tempo do comando sem alteração. A chave `mutation:objetivo:Item.código` identifica a remoção e o tempo do comando. Outros adaptadores podem fornecer `AcceptanceAdapter.mutations`, que recebe caminho relativo, conteúdo em bytes e descrição do critério e devolve pares de identificador e conteúdo alterado. O núcleo mantém a execução e a decisão de aceite.

## Dúvidas de implementação

Na CLI `1.2.0`, habilite a capacidade `questions:1` quando puder responder durante a execução. Sem `--questions`, o fluxo anterior permanece ativo. No PowerShell, na raiz de um projeto Git configurado, ajuste o caminho da fonte e escolha um banco local fora do projeto.

```powershell
$db = Join-Path $HOME "evo-decisoes.sqlite"
evoharness run --isolated --non-interactive --speckit specs/001-exemplo/tasks.md --batch-size 1 --questions $db
```

Em outro terminal, consulte as pendências e substitua `ID_DA_DUVIDA` pelo campo `id`. O segundo comando lê a resposta pela entrada padrão. Não inclua credenciais. O arquivo guarda as decisões em texto e deve ficar acessível apenas aos operadores autorizados.

```powershell
$db = Join-Path $HOME "evo-decisoes.sqlite"
evoharness questions --db $db
"Use JSON para o resultado." | evoharness questions --db $db --answer ID_DA_DUVIDA
```

A CLI gera um identificador por execução. Para recuperar as decisões após reiniciar, use o mesmo banco e informe o valor de `run` em `--question-run ID`. A CLI verifica o caminho do projeto, a tarefa, o objetivo, a etapa e a tentativa. Escolha um identificador novo para outra rodada. Recuperar uma decisão não recupera uma cópia de trabalho nem substitui a validação de `--resume`.

O evento `question.pending` da versão 1 pode incluir `decision`. Perguntas do agente incluem o objetivo e pedem alternativas com consequências no contexto. Após a revisão do teste de aceite, confira `criteria` com os resultados atuais. Cada critério exibe até dez casos com falha e informa quantos ficaram de fora em `omitted`. O campo `repeated` compara cada nome ao mesmo critério antes da revisão. Sem lista anterior, o valor é `null`. Um nome diferente pode indicar uma mudança no teste. A hipótese em `previous_hypothesis` antecede a revisão. As alternativas em `suggestions` servem de rascunho. Só a resposta enviada orienta a próxima tentativa. O EvoHarness mantém os critérios e executa o aceite novamente. Perguntas antigas continuam disponíveis no formato original.

O notificador opcional recebe um evento JSON em UTF-8 pela entrada padrão. Para escolher um programa local de confiança, acrescente `--question-hook` com uma lista JSON de argumentos. Por exemplo, no PowerShell, use `--question-hook '["python","C:/config/notificar.py"]'` se o script existir. O EvoHarness executa o programa uma vez por evento, sem interpretar a saída como decisão. Uma falha ou limite de cinco segundos mantém a pergunta disponível. A integração padrão da Web usa o banco local e dispensa um programa externo.

```mermaid
flowchart TD
    A["Agente implementa"] --> B{"Pediu decisão antes de editar?"}
    B -->|Sim| C["Persistir pergunta e notificar"]
    C --> D["Aguardar fora do tempo do agente"]
    D -->|Parada| E["Interromper com segurança"]
    D -->|Editar rascunho na Web| D
    D -->|Resposta única enviada| F["Montar novo prompt de implementação"]
    R["Teste revisado e aceite ainda reprovado"] -->|"Origem aponta o teste e há saldo"| QA["Revisar novamente e revalidar a candidata"]
    R -->|"Cabe nova implementação com canal ativo e saldo"| H["Separar critérios, hipótese anterior e sugestões"]
    H --> C
    F --> A
    B -->|Não| G["Validar resposta, escopo e aceite"]
```

Na versão `1.2.1`, o EvoHarness também procura alternância entre falhas de aceite. A sequência A, B, A pode antecipar a investigação da terceira ocorrência de A. Se houver vários arquivos gerados em `tests/`, o adaptador deve identificar um único arquivo que reproduza o comando de aceite. A revisão só pode alterar esse teste novo. Se a [investigação após revisão](#quando-o-teste-revisado-continua-falhando) permitir outra tentativa de implementação, o canal de dúvidas ativo solicita orientação para essa tentativa. A resposta não muda o comando de aceite.

O agente usa o envelope existente com `status_proposto` igual a `informacao_insuficiente`, `arquivos_alterados` vazio, pergunta em `hipotese_ou_duvida` e contexto curto em `resumo_alteracao`. Uma pergunta idêntica repetida após a resposta na mesma tentativa volta ao tratamento de bloqueio. Uma pergunta nova pode exigir outra decisão. O EvoHarness conserva o limite de contexto e valida o estado do projeto antes de voltar ao agente.

## Recuperação progressiva

Acrescente `--progressive-recovery` a `evoharness run` para orientar o agente em falhas recorrentes da implementação. O padrão mantém as retentativas atuais. A opção destaca a falha, restringe o foco e pede outro plano dentro do orçamento existente. `test_progressive_recovery_uses_only_matching_failures` verificou a sequência e a troca de falha.

## Pistas entre tarefas

Use `--related-context` em `evoharness run` para comparar até 30 rodadas locais da implementação. O EvoHarness compara termos do objetivo e exige compatibilidade de contexto, regras, critérios explícitos e comandos. Verifica as revisões das referências e registra a origem ou o descarte em `retry_memory`. A opção fica desativada por padrão. `test_related_hints_only_from_matching_project_context` confirmou o descarte após mudança de arquivo ou comando.

## Formato compacto do prompt

Use `evoharness run --prompt-format compact` com a fonte escolhida para reduzir o texto fixo das etapas de execução. O padrão `standard` preserva o formato anterior. Templates personalizados permanecem intactos. `test_compact_preserves_contract_and_custom_template` conferiu os critérios e uma medição local da mesma tarefa passou de 2.004 para 1.662 caracteres.

## Comparação de rodadas

Use `evoharness audit --history` no projeto para comparar variantes de recuperação, formato e pistas por contrato, fase, modelo e perfil. O relatório indica rodadas, aprovações, bloqueios, tempo sem timeouts, caracteres e chamadas ou tokens por aprovação incluindo o esforço das falhas. Com três rodadas distintas com a mesma falha, sugere uma hipótese sem aplicá-la. `test_history_compares_equivalent_attempts_and_preserves_missing_values` verificou separação, referências e dados ausentes.

## Diagnóstico da suíte

Na implementação isolada, se os aceites automáticos obrigatórios passarem e `verify_suite` falhar, o EvoHarness compara o resultado com o mesmo comando autorizado em uma cópia temporária da base Git. A cópia contém os arquivos versionados. Dependências locais ignoradas podem faltar. O comando precisa tolerar nova execução.

| Evidência | Campo `suite_origin` | Decisão |
|---|---|---|
| O runner informou falha de ambiente na candidata | `ENVIRONMENT_FAILURE` | Preservar a candidata |
| Mesmos casos com falha ou mesma saída não vazia, com o mesmo código de saída na base | `BASELINE_FAILURE` | Preservar e investigar a base e o ambiente. A causa específica permanece em aberto |
| A base passou | `CANDIDATE_ONLY` | Permitir correção da candidata |
| A comparação não identificou a mesma falha | `INCONCLUSIVE` | Manter a validação pendente e evitar atribuir uma causa |

Se o diário indicar `validation_pending` após falha na base ou no ambiente, corrija a causa e execute `evoharness run --resume ID` na raiz do projeto com o identificador do diário. O EvoHarness confere a base, o contrato e a árvore preservada. Repete as verificações sem chamar o agente. O diário registra `revalidation` com `agent_called=false`. A mesma falha mantém a validação pendente. A publicação depende de todos os aceites e controles finais.

Na implementação, a primeira falha de ambiente ou reproduzida na base aciona uma revalidação automática completa da candidata. Se passar, o EvoHarness segue para os controles e a publicação. Se a falha persistir, confira a orientação do diário. Se a base passar ou a comparação for inconclusiva, três tentativas consecutivas na mesma árvore com a mesma falha encerram a rodada com `SUITE_NO_PROGRESS`. Alterar a árvore ou mudar a falha reinicia essa contagem.

## Revisar um teste insuficiente

Quando um teste novo elegível deixa de detectar uma obrigação, o EvoHarness registra os controles em `weak_controls`. O agente de testes trabalha na base sem a implementação e edita apenas o teste escolhido. Primeiro deve verificar o contrato diretamente. Depois deve conferir a declaração ou o comportamento no escopo correto. Na terceira estratégia deve isolar cada obrigação restante. O limite é de três chamadas para essa revisão ou o saldo menor de `test_first`. A cada revisão aceita, o EvoHarness reaplica a candidata e executa novamente os controles. Sem evidência completa a tarefa permanece pendente.

Se a criação do aceite incluiu mais de um arquivo, a revisão indica o arquivo que o agente pode editar e a lista acumulada de arquivos a declarar em `arquivos_alterados`. Declarar os demais arquivos não autoriza modificá-los.

Consulte o [diário de comandos](diario-de-comandos.md) para acompanhar as chamadas da execução e comparar tentativas.

## Uma execução ativa

A CLI reserva a máquina antes de executar ou retomar tarefas. A reserva vale para processos atualizados, inclusive com projetos e bases Web diferentes. A Web verifica a disponibilidade antes de iniciar o processo. Em caso de disputa simultânea, a reserva definitiva da CLI permite que apenas um processo execute tarefas. Aguarde a rodada ativa e revise novamente a prévia.

No Windows a reserva usa um objeto nomeado global. No Linux usa um endereço abstrato local no mesmo espaço de rede. Contêineres com redes separadas não compartilham esse endereço. Em outras plataformas a reserva fica limitada ao diretório pessoal. A saída do processo libera a reserva. A consulta `--plan-only` permanece disponível.

## Recuperar uma tentativa sem progresso

O EvoHarness [compara a evidência de aceite](recuperacao-por-evidencia.md) antes de repetir uma edição. Três falhas consecutivas com a mesma tarefa, árvore e evidência levam a diagnóstico. Uma mudança de asserção inicia nova comparação.

Se o diário mostrar `inconclusive_repeated`, confira a saída do teste de aceite. Em três tentativas consecutivas de implementação com um único critério inconclusivo, o EvoHarness compara tarefa, reinício, critérios, comandos, código de saída e códigos de erro explícitos. A árvore pode mudar. Um tempo esgotado ou uma saída sem código específico não ativa essa regra.

Em execução isolada com teste gerado elegível e planejamento autorizado, o EvoHarness investiga a origem. Se o diagnóstico apontar o produto e houver saldo, a implementação pode continuar com essa orientação. Sem evidência suficiente, confira o comando e a candidata preservada antes de retomar. A recorrência sozinha não autoriza editar o teste.

Na regressão recorrente de um aceite recém-criado, o perfil de planejamento autorizado compara as saídas da candidata preservada e da rejeitada. Se houver prova de defeito no teste e um único arquivo elegível, o QA revisa o aceite. O EvoHarness verifica os cenários e executa a validação novamente. Se a revisão falhar, recupera a árvore anterior. Uma dúvida pode seguir para o operador quando houver canal e tentativas disponíveis.

```mermaid
flowchart TD
  A[Três regressões iguais] --> B[Restaurar candidata anterior]
  B --> C{Há perfil e teste elegíveis?}
  C -->|Sim| D[Investigar com leitura e conferir citações]
  D -->|Defeito no aceite| E[Revisar teste e revalidar]
  E -->|Aprovada| F[Continuar]
  E -->|Recusada| G[Preservar candidata anterior]
  C -->|Não| G
  D -->|Sem prova de defeito no teste| G
  G --> H[Consultar operador quando possível ou bloquear]
```

Na mesma etapa, repetir a abordagem declarada com a mesma árvore e a mesma falha gera `discarded_strategy` na memória da tentativa. A nota é histórica, sem autoridade para aprovar ou modificar critérios. Uma evidência nova libera a hipótese para nova análise.

## Dependência local indisponível (MEL-53)

Antes de chamar o agente, o adaptador local procura o executável dos comandos simples de agente e validação. Se faltar um programa, o EvoHarness preserva a evidência disponível, registra `ENVIRONMENT_UNAVAILABLE` e bloqueia a chamada. Corrija o caminho ou disponibilize o programa e execute a tarefa novamente. O EvoHarness não instala dependências. O ambiente de execução resolve comandos compostos, expansões e comandos em sandbox. Encontrar o programa não garante que ele funcione.

No Node, o EvoHarness também reconhece um cenário `test` ou `it` de uma linha com função de seta e uma única asserção nativa no corpo. A identificação do cenário e a verificação dos operandos continuam obrigatórias quando aplicáveis.

Na retomada, um registro com versão incompatível é recusado. Para uma interrupção, confira a etapa e a árvore indicada antes de repetir a execução. Consulte a [matriz de recuperação](eventos-de-execucao.md#mel-58).

## Skills por etapa

Na raiz do projeto, execute `evoharness configure --skills` para revisar as instruções reutilizáveis enviadas ao agente. Na Web, use **Skills** no projeto. O backend recusa mudanças durante uma execução. Nenhuma etapa da configuração requer um modelo.

1. Revise cada `SKILL.md` localmente. O catálogo busca uma pasta por skill em `.agents/skills/`, `.opencode/skills/`, `.claude/skills/` e `.harness/skills/`. Use a última pasta para disponibilizar ao EvoHarness uma cópia revisada de uma skill pessoal. O catálogo ignora links, arquivos maiores que 64 KiB e nomes fora do formato alfanumérico com hífen ou sublinhado.
2. Confira os [quatro modos](detalhes-das-melhorias.md#mel-63). O modo `automatic` compara palavras do objetivo com componentes de pelo menos três caracteres no nome da skill. O modo `explicit` inclui as autorizadas para a etapa. As instruções podem ser enviadas ao provedor configurado. Use `{prompt_file}`. Comandos com `{prompt}` em linha não recebem conteúdo adicional das skills.
3. Escolha o orçamento e autorize cada versão para planejamento, criação do teste, implementação ou diagnóstico. O limite sugerido é de 1.024 tokens estimados por chamada. O EvoHarness considera três bytes por token e respeita também `max_context_chars`. Se faltar espaço, omite a skill inteira. O agente pode medir outro consumo.
4. Revise as diferenças. Na CLI, use `/back` para voltar e Enter na confirmação para cancelar. Na Web, use **Voltar à seleção** ou **Cancelar**. A aplicação grava `skill_policy` em `.harness/config.yaml`. Um arquivo alterado ou removido fica suspenso até nova autorização.

Para automatizar, consulte `evoharness configure --skills --json`. Monte `answers.json` com os identificadores e as opções retornadas em `questions`. Confira a prévia com `evoharness configure --skills --json --answers answers.json --revision REVISAO`, substituindo `REVISAO` pelo campo `revision`. Acrescente `--apply` apenas para confirmar. O identificador inclui o catálogo e a configuração.

Na linha do tempo, abra o evento de skills para conferir a seleção, as exclusões e o orçamento. `tool_filtered` descreve a filtragem da ferramenta nativa no perfil gerenciado. `unknown` indica que o adaptador não garante o controle. A inclusão de instruções no prompt não comprova carregamento nativo. O diário omite os textos adicionados ao prompt, mas as saídas do agente podem reproduzir informações. Evite incluir segredos.

## Limite de contexto

Um bloqueio `CONTEXT_LIMIT` antes da chamada informa a tarefa, o tamanho obrigatório do cartão e o limite em caracteres. No projeto, confira `.harness/run_log.json` e reduza o requisito por etapa ou repita o comando com `--max-context-chars N` usando pelo menos o tamanho indicado. O limite do modelo em tokens é independente.

Ao executar `evoharness init --migrate-config` no projeto, confira o caminho e as diferenças salvas. A CLI mostra apenas valores de opções conhecidas e seguras. Os demais aparecem como `***`. Repetir a migração sem novos padrões informa que a configuração já está atualizada.
