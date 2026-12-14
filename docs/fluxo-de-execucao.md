# Fluxo de execução de tarefas com modelos pequenos

O EvoHarness divide o trabalho em etapas, chama o agente e verifica o resultado de cada etapa. Este guia descreve o que a CLI faz hoje e apresenta, ao final, as propostas para sessões curtas e decomposição de tarefas.

## Escopo

O fluxo serve para tarefas avulsas, listas de tarefas e Spec Kit. O agente e o modelo são escolhidos pela configuração da execução. As verificações usam os comandos e as ferramentas nativas do projeto.

Com `--speckit`, o Evo assume a implementação e a validação. O agente padrão do usuário continua responsável pelas demais etapas do Spec Kit. Depois da aprovação, o Evo marca os checkboxes da tarefa no `tasks.md` da feature e preserva o restante do documento.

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
    P --> C[Escolher ferramenta, perfis, modelos e regressão]
    C --> D[CLI valida respostas e apresenta prévia]
    D -->|Voltar| C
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
    PLAN -->|"Sim"| PROPOSE["Pedir um plano para a tarefa"]
    PROPOSE --> VERIFY{"Plano válido?"}
    VERIFY -->|"Erro corrigível e há tentativas"| PROPOSE
    VERIFY -->|"Esgotou ou editou arquivos"| J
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
    GQ -->|"Referências conferidas e contrato definido"| GB["Usar o critério para orientar o teste no runner do projeto"]
    GQ -->|"Resposta inválida, com nova tentativa disponível"| GQ
    GQ -->|"Decisão ausente ou etapa encerrada"| J
    GP -->|"Não"| GD["Selecionar trechos a partir do teste de referência ou dos termos do critério"]
    GD --> GB
    GB -->|"Falta uma decisão de produto"| GI["Registrar a dúvida junto ao critério"]
    GI -->|"Ainda há tentativas"| GB
    GI -->|"Limite atingido"| J
    GB -->|"Erro recuperável e diff dentro do escopo"| GR["Registrar falha e preservar o teste"]
    GR -->|"Há tentativa"| GB
    GR -->|"Limite atingido"| J
    GB -->|"Chamada bem-sucedida sem entrega de teste"| GN["Registrar acceptance_not_delivered e pedir um cenário mínimo"]
    GN -->|"Há tentativa disponível"| GB
    GN -->|"Tentativas esgotadas"| J
    GB -->|"Primeira alteração fora de tests/"| GF["Restaurar candidata e enviar critério, caminho do teste e erro de escopo"]
    GF --> GB
    GB -->|"Mesmos caminhos fora de tests/ na tentativa seguinte"| GS["Registrar REPEATED_ACCEPTANCE_SCOPE"]
    GS --> J
    GB -->|"Aceite de caixa-preta encontrado dentro do escopo"| GT["Confirmar a falha em uma cópia temporária da árvore Git"]
    GT -->|"Entradas existentes comprovadas em cópias"| NEXT{"Há outro critério pendente?"}
    NEXT -->|"Sim"| GA
    NEXT -->|"Não"| C
    GT -->|"Falha funcional confirmada"| GC["Implementar e validar a unidade e os aceites anteriores do plano"]
    GT -->|"Aceite inconclusivo com tentativa disponível"| GB
    GT -->|"Tentativas esgotadas"| J
    GC -->|"Aceite aprovado"| GV["Executar a suíte de regressão quando configurada"]
    GV -->|"Regressão falhou e há tentativa disponível"| GR["Preservar candidata e fornecer a saída da falha"]
    GR --> GC
    GV -->|"Há outro critério pendente"| GA
    GV -->|"Último critério aprovado"| L
    GV -->|"Tentativas esgotadas"| J
    GC -->|"Implementação bloqueada"| J
    GB -->|"Tentativas esgotadas"| J
    A -. "Nova rodada isolada compatível" .-> X["Carregar a última falha registrada por etapa para o primeiro prompt"]
    B -->|"Sim"| C["Executar validação inicial"]
    B -->|"Não, descoberta automática habilitada"| D["Pedir ao agente apenas o teste"]
    B -->|"Não, sem teste a gerar"| J["Registrar bloqueio"]
    D --> E{"Teste confirma falha funcional?"}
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
    L -->|"Passou"| K
    L -->|"Aceite reprovado e candidata isolada dentro do escopo"| RE["Preservar a candidata e orientar a correção da primeira falha"]
    RE -->|"Candidata nova e há tentativa"| G
    RE -->|"Candidata já verificada ou limite atingido"| M
    M -->|"Retomar implementação com candidata verificada"| RI["Recuperar o aceite e voltar ao critério registrado"]
    RI --> GC
    L -->|"Outra falha com tentativas disponíveis"| G
    L -->|"Aceite obrigatório inconclusivo"| J
    L -->|"Timeout com validação pendente registrada"| CP["Preservar checkpoint e registrar tarefa parcial"]
    CP -->|"Retomada com checkpoint íntegro"| RV["Revalidar checkpoint sem chamar o agente"]
    RV -->|"Aceites aprovados"| PUB
    RV -->|"Timeout ou falha"| RP["Manter a execução parcial"]
    L -->|"Falha com tentativas esgotadas"| M["Registrar reprovação"]
    K -->|"Execução isolada"| PUB["Revalidar a candidata e coletar revisão humana quando exigida"]
    PUB -->|"Aprovada com Spec Kit"| MARK["Marcar somente a tarefa aprovada na worktree"]
    MARK --> INTEGRATE["Criar commit das mudanças e integrar por fast-forward"]
    PUB -->|"Aprovada sem Spec Kit"| INTEGRATE
    INTEGRATE -->|"Integração concluída"| N["Registrar progresso da tarefa"]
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

### Aceite de entradas textuais existentes

No TDD isolado, o EvoHarness pode preservar um teste de aceite novo que já passa. O adaptador procura no objetivo da tarefa ou do critério um caminho entre crases, seguido de uma a oito entradas distintas entre crases. Cada entrada deve ocupar uma linha inteira, descontados os espaços nas pontas. Por exemplo, “Incluir em `rules.txt` as entradas `alpha` e `beta`”. O adaptador aceita arquivos UTF-8 de até 1 MiB com nome terminado em `ignore` ou extensão `.txt`, `.list`, `.md`, `.conf` ou `.ini`. O arquivo precisa existir dentro do projeto, fora das áreas reservadas e dos testes.

1. O agente entrega o teste com asserções nativas do runner. Na criação do teste, se a resposta indicar `alteracao_aplicada` e o diff contiver somente arquivos novos em `tests/`, o EvoHarness aceita a ausência de `hipotese_ou_duvida` como `null`. A declaração de arquivos ainda precisa coincidir com o Git.
2. Se o teste reproduz uma falha funcional, o agente recebe a falha para implementar a correção. Se passar e tiver uma asserção reconhecida, o EvoHarness executa o mesmo comando em cópias temporárias independentes.
3. O teste precisa passar com uma linha em branco adicional e falhar por asserção quando o EvoHarness remove cada entrada separadamente. Erros de execução, ausência de controle aplicável ou teste insensível à remoção pedem revisão do teste dentro do limite de tentativas.
4. Com essas provas, o diário registra `existing_behavior: true` na tentativa e as durações `positive_control` e `negative_control_N` em `validation_durations_sec`. A implementação dessa unidade é dispensada. A publicação continua exigindo os aceites, a regressão configurada e as revisões obrigatórias.

A verificação demonstra sensibilidade às entradas citadas. Ela não determina o significado de texto livre, a cobertura de outras regras ou o comportamento completo de uma integração. Para esses requisitos, use critérios e comandos de aceite específicos. As cópias temporárias separam os arquivos da árvore Git, mas não isolam serviços externos.

### Criação e diagnóstico do aceite

Por padrão, no Spec Kit isolado com TDD, o EvoHarness envia o recorte direto à chamada que escreve o teste e grava os trechos enviados em `attempts[].acceptance_context`. A primeira chamada ao modelo já pode criar o aceite.

Com a opção experimental `--investigate-acceptance`, o EvoHarness investiga cada critério que precisa de teste antes de pedir a escrita. A chamada recebe o critério, os trechos citados da especificação e um recorte de arquivos rastreados. O Evo seleciona trechos por termos encontrados no critério e na spec. Também procura referências relacionadas quando o recorte contém identificadores literais compartilhados entre arquivos. O agente procura a interface no projeto e responde com até quatro referências de arquivo e linha. O Evo confere as referências na worktree, grava a decisão em `attempts[].investigation` e passa os trechos, o ponto de entrada e o efeito esperado à chamada de criação. Quando o agente registra uma decisão de produto ausente, o Evo mostra a pergunta e bloqueia o critério.

Uma resposta inválida abre outra tentativa de investigação. O mesmo recorte é reaproveitado dentro dos limites de contexto. O diário grava o material enviado em `attempts[].investigation_context`. O Evo informa qual referência rejeitou e inclui até 30 caminhos rastreados que existem na worktree. A CLI usa `max_retries` como limite da etapa mesmo se a referência inválida se repetir.

A investigação pede apenas leitura. O Evo rejeita alterações detectadas na worktree e continua conferindo o checkout principal nas fronteiras da chamada. A decisão de investigação orienta o agente. O teste executado pelo runner continua sendo a evidência que libera a implementação.

Um **teste de aceite** verifica o comportamento pedido por um critério. O EvoHarness indica onde gravar o teste e como executá-lo com a ferramenta de testes do projeto. Para Node, também indica um teste existente como referência quando encontra um. O agente prepara o estado inicial, chama a operação do projeto e verifica o efeito produzido por essa chamada. Em seguida, o EvoHarness roda o comando.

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
    E -->|"Primeira ocorrência e há tentativa"| R["Enviar recuperação focada no teste"]
    R --> B
    E -->|"Violação repetida ou limite atingido"| J["Encerrar etapa"]
    D -->|"Sim"| F{"Resposta e teste permitem execução?"}
    F -->|"Envelope válido ou ausente com teste descoberto e saída zero"| G["Executar aceite usando o runner do projeto"]
    F -->|"Impedimento comunicado pelo agente"| K
    F -->|"Declaração divergente e diff autorizado do teste"| DECL["Preservar teste e informar caminhos reais do Git"]
    DECL -->|"Há tentativas"| B
    DECL -->|"Limite atingido"| J
    F -->|"Teste não localizado"| PATHS["Informar caminhos observados e convenção do adaptador"]
    PATHS --> K
    F -->|"Formato inválido ou teste ausente"| K["Registrar causa da tentativa"]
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

Durante a criação de aceite isolada, a primeira alteração fora de `tests/` restaura a candidata e aciona um prompt de recuperação focado no arquivo do teste. Se a violação dos mesmos caminhos reaparecer durante a recuperação, o Evo encerra a etapa com `REPEATED_ACCEPTANCE_SCOPE`, mesmo que o conteúdo escrito ou o código de saída do agente tenham mudado. No fluxo por critério, arquivos de contexto já declarados e citados no critério atual têm prioridade. O adaptador do Node informa a identificação esperada pelo runner TAP. Em Python independente, a asserção precisa executar quando o arquivo roda como script.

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

### Reaproveitamento entre execuções

Na raiz do projeto, repita o comando isolado após uma interrupção ou entrega parcial. Com `reuse_candidate: true` (padrão), o EvoHarness procura nos diários locais, do mais recente ao mais antigo, uma candidata para a mesma tarefa, fonte, publicação de entrada, branch e commit base. Uma rodada vazia não apaga o trabalho anterior. A retomada explícita com `--resume` segue seu próprio fluxo.

O EvoHarness confere o plano, o checkpoint (árvore Git salva), o índice e os arquivos da worktree anterior, os caminhos permitidos e os limites atuais. Copia a árvore para uma nova worktree e mantém a anterior intacta. Para cada teste criado pelo agente, redescobre o comando e repete a prova na árvore original do teste, inclusive os controles de entradas textuais quando aplicáveis. Se faltar evidência válida, busca outra candidata ou volta ao planejamento a partir da base.

O diário registra a origem em `reused_from`. A validação inicial usa os comandos atuais. Quando tudo passa, o EvoHarness pode concluir sem chamar o agente. Uma falha funcional orienta a correção. No fluxo guiado, a fase `revalidation` registra o resultado por critério e os critérios pendentes seguem o fluxo normal. A regressão configurada continua obrigatória. Para comparar com uma rodada a partir da base, acrescente `--no-reuse-candidate`. A opção `--reuse-candidate` prevalece sobre o YAML.

**Histórico sem candidata.** Numa nova rodada isolada, o EvoHarness consulta os registros em `.harness/state/` e exige correspondência do contrato, da fonte, da branch e do commit base. Se houver decomposição, o plano também deve coincidir. A primeira chamada de cada etapa recebe o diagnóstico da última tentativa registrada naquela etapa se ela falhou. O prompt indica a origem do diagnóstico e que a nova worktree parte do commit base. A aprovação continua sujeita aos aceites da rodada atual.

Com `agent_restart: true`, o agente pode pedir reinícios nas etapas que oferecem essa opção, até o limite de `max_agent_restarts` por tarefa. O padrão do limite é `1`. O EvoHarness registra cada decisão aceita como `agent_restart`, volta ao início da tarefa e revalida o estado atual dos arquivos. As chamadas focadas em um critério do fluxo guiado seguem o ciclo daquele critério até a aprovação ou o bloqueio.

### Atividades internas

A proposta interna identifica o critério obrigatório que ela destrava, o objetivo, o motivo e o comando para conferir o resultado. A chamada do agente pai termina antes de o filho rodar. O limite `max_internal_tasks` vale para toda a cadeia e tem padrão `3`. Cada proposta aceita consome uma vaga. Com `0`, o agente segue o fluxo comum.

Quando o filho passa no aceite, o EvoHarness recomeça a atividade pai pela validação inicial no estado atual dos arquivos. Caso precise chamar o agente, usa um novo prompt com a evidência obtida. Se uma dependência falhar ou a cota impedir sua criação, a atividade original fica pendente. O log mantém os vínculos entre pais e filhos e as respectivas evidências. A aprovação e a publicação pertencem à tarefa original.

### Diagnóstico do aceite

Em `tests/*.test.js`, o adaptador Node aceita o identificador completo da tarefa ou do critério seguido de dois-pontos. Também aceita um hífen e um número de cenário antes dos dois-pontos. Por exemplo, `T004:` e `T004-01:` pertencem à tarefa `T004`. Os títulos `T0040:` e `T004-C02:` ficam de fora. A descoberta, o filtro do Node e a leitura do relatório TAP usam essa convenção. Uma exceção genérica não equivale à falha de uma asserção nativa. O agente deve usar `node:assert/strict` para que o adaptador reconheça `ERR_ASSERTION`.

Quando o adaptador não encontra o teste entregue, o EvoHarness informa os caminhos observados pelo Git e o formato esperado. Se o agente declarar arquivos diferentes dos observados em uma entrega de teste dentro do escopo, o EvoHarness preserva a edição para reparo e informa os caminhos reais. Ele só aceita a entrega após validar a resposta e o teste. Uma divergência de escopo ao fim das tentativas pode gerar `AGENT_SCOPE_ERROR`. Edições reais fora de `tests/` continuam sujeitas à restauração e ao bloqueio por reincidência.

#### Tentativas e evidências

Na execução isolada, `max_retries` inclui a primeira chamada de cada etapa. Por exemplo, com o valor 15, duas respostas sem teste deixam 13 tentativas de criação. A implementação recebe seu próprio limite. Se o agente concluir antes, o EvoHarness avança imediatamente. O prazo `timeout_sec` se aplica a cada chamada.

O EvoHarness registra a causa no diário em `.harness/state/` e no relatório final em `.harness/run_log.json`. Durante criação, diagnóstico e implementação, confira `phase_attempt` (posição na etapa), `phase_limit` (limite), `stage_failed`, `error_output` e `failure_occurrence` (ocorrências da mesma falha, mensagem e árvore Git nessa etapa). Uma aprovação tem zero ocorrências. A repetição orienta uma nova abordagem. Se o agente relata impedimento sem editar o teste preservado, o EvoHarness conserva o arquivo e repassa a justificativa.

A execução pode parar por cancelamento, modificação do checkout principal, violação de escopo reincidente na criação do teste ou expiração da validação. As proteções dos arquivos e a exigência de evidência continuam ativas.

#### Recusas de edição no agente de testes

O campo `attempts[].permission_denials` conta recusas identificadas na sessão ou na saída do agente. Consulte [perfis por etapa](#perfis-por-etapa) para verificar a origem e os limites dessa evidência.

Quando detecta uma recusa, o EvoHarness exibe a contagem e concentra o próximo pedido no arquivo de teste se ainda houver tentativa. O agente usa ferramentas de arquivo e o EvoHarness executa a validação. Se a recusa atingir o próprio teste, confira o caminho solicitado e se o perfil permite editar esse caminho em `tests/`. Mantenha protegidos os arquivos de produto e da especificação.

#### Descoberta no Spec Kit

No Spec Kit isolado, a validação inicial usa aceites declarados. Sem comando declarado para a tarefa ou para o critério específico, a descoberta considera os arquivos alterados na etapa de teste.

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

No TDD isolado sem candidata reaproveitada, o EvoHarness chama o agente configurado em `agent_cmd` uma vez por tarefa para decidir a divisão. Isso vale para `--task`, `--tasks-file` e `--speckit`. Com `--no-decompose` ou `decompose: false`, o EvoHarness mantém o fluxo anterior. A seleção do lote com `--plan-only` ocorre antes do planejamento e dispensa o agente.

O EvoHarness numera trechos do objetivo ou de cada critério. O agente pode responder `{"atomic":true}` para manter o contrato ou agrupar os números em ordem de execução. Por exemplo, em “Entregar resultados: publicar alfa, publicar beta”, `{"shared":[1],"units":[[2],[3]]}` mantém a introdução nas duas unidades. O agente escolhe a ordem. O EvoHarness recupera os textos da fonte e confere a estrutura do plano. Essa checagem não comprova que a divisão faz sentido para o negócio.

- O plano admite até 12 grupos. Cada número deve aparecer uma vez. Os grupos não podem misturar critérios. Apenas tarefas com um critério podem compartilhar trechos. Revisões humanas e critérios opcionais permanecem inteiros.
- O EvoHarness conserva os comandos de aceite originais. Ele cria identificadores como `C01` para partes do objetivo ou `A-U01` para partes do critério `A`. A origem de cada parte continua vinculada à tarefa.
- Uma resposta inválida recebe o motivo da rejeição até o limite de `max_retries`. Uma edição detectada durante o planejamento bloqueia a tarefa e o EvoHarness restaura a árvore anterior. A CLI registra a fase `planning` e o diário em `.harness/state/` guarda o plano em `decomposition`.
- Cada nova unidade passa pela criação do teste de aceite, confirmação da falha e implementação. O EvoHarness reexecuta os aceites anteriores e a suíte configurada. Ao final, valida o conjunto antes de integrar a tarefa. Nenhuma unidade altera o checklist individualmente.
- Quando a candidata permite `--resume ID --continue-implementation`, o EvoHarness confere o plano salvo e retoma o trabalho na mesma worktree. Uma execução nova solicita um plano novo.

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
