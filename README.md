# EvoHarness

O EvoHarness ajuda um agente de código a executar **uma tarefa por vez**. Ele dá ao agente a tarefa e os arquivos que ajudam a entendê-la. Depois, roda os testes. Se um teste falhar, mostra ao agente o erro para que ele tente corrigir.

Você pode usar OpenCode, Claude Code, Codex ou outro agente de terminal. O projeto também pode usar qualquer linguagem. O EvoHarness roda os comandos de teste que você indicar ou que ele encontrar no projeto.

A [versão 1.0](docs/estabilizacao-1.0.md#escopo-da-versão-10) tem como foco exclusivo a CLI, o núcleo e os adaptadores. O [EvoHarness Web](specs/004-evoharness-web/quickstart.md) está disponível para testes locais. O aceite pela internet continua pendente.

O [diário local de comandos](docs/diario-de-comandos.md) registra as invocações de `evoharness run`. Proteja essa pasta, pois instruções e saídas podem conter informações do projeto.

## Testar a interface Web

Ao selecionar um projeto, confira primeiro a execução atual ou a mais recente. O [painel da Web](specs/004-evoharness-web/quickstart.md#acompanhar-pelo-celular) indica se você precisa intervir.

Instale o pacote uma vez na raiz do repositório. Depois, inicie o servidor de qualquer diretório.

```powershell
python -m pip install .
evoharness serve
```

O pacote inclui o backend, a interface e as dependências. Use `evoharness serve --help` para consultar as opções e `evoharness web --help` para administrar o serviço. O comando anterior `python -m apps.web` continua disponível.

Um único backend serve a interface e a API. No primeiro início, crie a conta e confirme a senha no terminal. Para [redefinir a senha](specs/004-evoharness-web/quickstart.md#redefinir-a-senha), use `evoharness web reset-password NOME`. Abra [o painel](http://localhost:7443) e siga o [guia de autorização de projetos](specs/004-evoharness-web/quickstart.md#autorizar-um-projeto). A execução dos projetos permanece com a CLI local. Confira o nome do projeto e as tarefas antes de iniciar. Para acesso remoto, configure HTTPS no [Caddy ou Nginx](specs/004-evoharness-web/quickstart.md#acesso-por-proxy-reverso).

O comando `evoharness serve` escuta em todas as interfaces IPv4 na porta `7443`. Para mudar a porta, use `evoharness serve --port 8080`. Para restringir o acesso à própria máquina, use `evoharness serve --bind 127.0.0.1`. Confira as [opções de rede](specs/004-evoharness-web/quickstart.md#acesso-direto-pela-vpn) e restrinja a porta no firewall. O HTTP depende da proteção da rede.

## Responder a uma dúvida durante a implementação

Na Web, selecione **Aguardando decisão** para ver o projeto, a tarefa e a pergunta. A CLI aguarda sem consumir tentativas e usa a resposta na próxima chamada. Se o aceite continuar reprovado após uma revisão do teste, a Web também pode pedir uma decisão antes da próxima tentativa. O teste de aceite continua obrigatório. Consulte o [guia da Web](specs/004-evoharness-web/quickstart.md#responder-a-uma-dúvida).

Se um teste avança até outra asserção identificável, o EvoHarness distingue a nova falha sem aumentar o limite de tentativas. Quando o teste revisado ainda falha, o EvoHarness pode [investigar a origem novamente](docs/fluxo-de-execucao.md#quando-o-teste-revisado-continua-falhando) e revisar o teste na base original, preservando a implementação. Se houver uma pergunta, ela mostra o objetivo, os critérios e sugestões para a sua decisão. Na Web, use uma sugestão como rascunho ou escreva sua resposta antes de selecionar **Enviar decisão**. A resposta orienta a próxima tentativa e o EvoHarness continua exigindo aprovação nos testes.

No terminal, o recurso é opcional. Acrescente `--questions CAMINHO_DO_BANCO` a uma execução isolada e use `evoharness questions --db CAMINHO_DO_BANCO` em outro terminal. Veja [como responder ou configurar um notificador](docs/fluxo-de-execucao.md#dúvidas-de-implementação).

## Instalar ou atualizar

Você precisa do Python 3.11 ou mais recente e do Git. Para usar commits e rollback, comece com pelo menos um commit no projeto.

Abra o PowerShell e rode:

```powershell
python -m pip install --upgrade "C:\estudo\ia\EvoHarness"
evoharness --help
```

Use o caminho onde você guardou o EvoHarness. O mesmo comando instala pela primeira vez e atualiza uma instalação anterior.

## Preparar um projeto

Entre na pasta do projeto e rode `init` uma vez. Neste exemplo, usamos o OpenCode:

```powershell
Set-Location "C:\Speckit\bomber-remake"
evoharness init --agent opencode
```

Para conferir a versão instalada, use `evoharness --version`. Para integrações, use `evoharness capabilities --json`. A saída contém `contract_version`, `product`, `version` e `capabilities`. A capacidade `init-repo:1` indica suporte a `init --repo <caminho>`. A capacidade `reset-repo:1` identifica a reinicialização local.

O `init` cria `.harness/config.yaml` e instala um guia para o agente. Se você omitir `--agent`, o EvoHarness tenta detectar qual agente está disponível. Para usar outro comando, ajuste `agent_cmd` no arquivo de configuração ou passe `--agent-cmd` ao rodar.

Na raiz do projeto, execute `evoharness configure` para escolher os agentes de planejamento, teste e implementação. O assistente conta as etapas com perfil próprio e recomenda as que faltam. Revise a prévia antes de confirmar. Execute `evoharness configure --check` para consultar as recusas da última execução. Com `planning_agent_cmd: null` ou `test_agent_cmd: null`, a respectiva etapa usa `agent_cmd`. Consulte o [guia de perfis](docs/fluxo-de-execucao.md#perfis-por-etapa).

Com `--speckit`, o EvoHarness inclui [trechos de documentos Markdown citados na tarefa](docs/fluxo-de-execucao.md#referências-documentais-do-spec-kit) junto com o caminho e a linha de origem. Uma referência como `data-model.md` pode aparecer sem crases. Para distinguir arquivos com o mesmo nome, indique o caminho relativo à pasta de `tasks.md`.

Se aparecer `DIFF_LIMIT_EXCEEDED`, confira a fase e os totais de arquivos e linhas no terminal. O [diagnóstico dos limites do Git](docs/fluxo-de-execucao.md#limites-da-alteração-no-git) explica como conferir os valores mesmo com um diff resumido.

Se aparecer `Permission denied: edit`, confira o alvo da escrita. O perfil de testes pode bloquear corretamente alterações no produto. O EvoHarness registra as recusas visíveis em `permission_denials` e aceita cenários Node numerados como `T004-01:`. Consulte o [diagnóstico do aceite](docs/fluxo-de-execucao.md#diagnóstico-do-aceite).

Todos os comandos usam a pasta atual por padrão. Se estiver em outra pasta, passe `--repo "C:\caminho\do\projeto"`.

## Rodar tarefas

### Usar o Spec Kit

Neste repositório, abra o Codex ou o OpenCode na raiz para usar o Spec Kit. As [tarefas da Web](specs/004-evoharness-web/tasks.md) ficam na entrega 004. A [constituição da Web](.specify/memory/constitution.md) rege a entrega 004. As entregas 001 e 002 documentam o protótipo anterior.

Na pasta do projeto, rode:

```powershell
evoharness run --speckit
```

O EvoHarness abre o `tasks.md` da feature ativa. Ele segue a ordem das dependências, executa as tarefas pendentes e para na primeira tarefa bloqueada ou que falhar de vez.

Para ver as próximas tarefas antes de executar:

```powershell
evoharness run --speckit --batch-size 3 --plan-only
```

No TDD isolado, o EvoHarness pede ao agente um plano para **cada tarefa**, mesmo curta ou com critérios explícitos. O agente pode manter a tarefa inteira ou agrupar trechos em unidades menores. Cada unidade nova recebe seu próprio teste de aceite e suas tentativas. A CLI mostra a ordem antes da primeira mudança. O arquivo de tarefas permanece intacto até a aprovação final. Consulte o [fluxo de planejamento](docs/fluxo-de-execucao.md#planejamento-de-cada-tarefa).

Desde a versão `0.37.0`, o EvoHarness interrompe o planejamento com `PLANNING_CYCLE` quando um padrão de até quatro planos inválidos se repete três vezes consecutivas sem mudança de evidência. Consulte `attempts[].planning_rejection` no diário para identificar os campos rejeitados antes de tentar novamente. [Como diagnosticar e corrigir](docs/fluxo-de-execucao.md#recuperação-de-planos-inválidos).

Desde a versão `0.37.1`, quando o agente erra o nome de um símbolo ou seu trecho, o EvoHarness inclui sugestões da própria tarefa no pedido de correção se houver espaço no contexto.

Na raiz do projeto, use `evoharness run --speckit --isolated --tdd --batch-size 1` para planejar e executar a próxima tarefa. Para comparar com o fluxo anterior, use `--no-decompose`. O diário pode incluir a [classificação dos símbolos públicos](docs/fluxo-de-execucao.md#classificação-das-entregas) sugerida pelo planejador. A opção `--plan-only` continua exibindo apenas a seleção do lote, sem chamar o agente.

Na execução isolada com TDD, o EvoHarness usa cada critério já escrito, recorta as referências da especificação e orienta o agente a localizar o ponto de entrada e o resultado observável no projeto. O EvoHarness executa o teste no runner do projeto. Uma falha funcional confirmada ou a [ausência comprovada de um tipo planejado](docs/fluxo-de-execucao.md#resultado-do-teste-antes-da-implementação) permite iniciar a implementação. Se faltar uma decisão de produto, o Evo mostra a dúvida junto ao critério. Comandos antigos com `--require-readiness` continuam aceitos e seguem o mesmo fluxo.

No Spec Kit isolado com TDD, o Evo envia os trechos reais do projeto diretamente à chamada que cria o teste. Use `--investigate-acceptance` para comparar com o fluxo experimental que pede um relatório de investigação antes de criar cada aceite. O Evo procura os termos do critério em arquivos rastreados e envia trechos numerados do código. O agente usa esses trechos para indicar o ponto de entrada, o efeito esperado e as referências. As tentativas do mesmo critério reaproveitam a seleção. O Evo confere os caminhos e as linhas, registra a investigação no diário e entrega esses trechos à chamada que escreve o teste. Se uma referência for inválida, a investigação pode tentar de novo com a causa e uma lista de arquivos rastreados, até o limite de `max_retries`. Uma referência inválida pode ser corrigida até o limite da etapa. Uma decisão de produto ausente na investigação exige revisão.

Retire `--plan-only` para executar o lote. Sem `--batch-size`, ele seleciona todas as tarefas pendentes. Para escolher outra feature, passe o caminho, como `--speckit "specs/001-feature/tasks.md"`.

Use `--speckit` quando quiser delegar a implementação das tarefas ao EvoHarness. Ele usa o agente e o modelo configurados em `agent_cmd`. Continue usando seu agente padrão para criar a especificação, o plano e a lista de tarefas, e para as etapas seguintes. Em projetos sem Spec Kit, use `--task` ou `--tasks-file`.

Na descoberta automática, o EvoHarness confere se o `tasks.md` fica na pasta da feature indicada pelo Spec Kit. Quando uma tarefa passa na validação, o EvoHarness troca seus checkboxes de `[ ]` para `[x]` e preserva o restante do arquivo. Tarefas reprovadas ou bloqueadas ficam pendentes. Na próxima execução, aprovações já registradas em `.harness/speckit-progress.json` são refletidas no checklist se os documentos ainda forem da mesma revisão. A prévia com `--plan-only` só lê os arquivos.

O EvoHarness protege `specs/`, `.specs/` e `.specify/` durante a execução e o rollback. Em `--isolated --speckit`, somente o EvoHarness inclui a marcação da tarefa aprovada no mesmo commit da entrega. Os demais documentos continuam protegidos.

O leitor de tarefas ignora legendas de marcadores como `- [P]` e `- [Story]`, inclusive em execução não interativa.

### Rodar no OpenCode e interromper

Na conversa do OpenCode, digite `!evoharness run --speckit` para abrir o modo terminal e rodar o comando diretamente. A skill também pode pedir ao agente que rode o EvoHarness, mas a conversa pode continuar chamando ferramentas ou editando arquivos. Para acompanhar a saída e ter controle sobre a interrupção, rode o comando diretamente no terminal.

Pressione `Ctrl+C` no terminal em que o EvoHarness está rodando para encerrar o agente ou teste ativo e seus subprocessos. A CLI para o lote, grava o resumo em `.harness/run_log.json` e sai com código `130`. Aprovações anteriores continuam registradas. A tarefa interrompida fica pendente e suas alterações locais ficam disponíveis para inspeção. No modo isolado, elas ficam na worktree da tarefa.

O EvoHarness aceita uma execução ativa por projeto. Uma segunda chamada a `run` recebe um aviso e encerra. O arquivo `.harness/run.lock` pode continuar na pasta após a execução. O bloqueio é liberado pelo sistema quando o processo encerra.

### Rodar uma tarefa avulsa

Escreva o que você quer e indique um teste que confirme o resultado:

```powershell
evoharness run --task "Fazer GET /health responder HTTP 200" `
  --context "src/app.py,tests/test_app.py" `
  --verify "pytest tests/test_app.py -q"
```

O `--context` indica os arquivos que ajudam o agente. Se quiser que o EvoHarness procure ou peça ao agente para criar o teste, use `--tdd`.

### Rodar uma lista de tarefas

Se já tem uma lista em YAML, use:

```powershell
evoharness run --tasks-file backlog.yaml
```

Um arquivo `backlog.yaml` pode ter uma ou mais tarefas:

```yaml
tasks:
  - id: T001
    objective: Fazer GET /health responder HTTP 200.
    context_files:
      - src/app.py
      - tests/test_app.py
    acceptance_cmd: pytest tests/test_app.py -q
    constraints:
      - Preservar as outras rotas.
```

O `--tdd` também funciona com `--tasks-file`.

## Como a tarefa é aprovada

1. **Testa o código atual.** Se o aceite e as outras verificações passarem, a tarefa pode ser aprovada de imediato.
2. **Escreve um teste quando falta cobertura.** No Spec Kit, ou quando você usa `--tdd`, o EvoHarness pode pedir ao agente que escreva só o teste em `tests/`. Ele verifica que os arquivos da aplicação ficaram intactos e confirma que o teste falha pelo comportamento esperado antes de pedir a implementação.
3. **Pede a correção.** O agente recebe a tarefa e o erro do teste em um prompt novo. O EvoHarness roda o aceite de novo e, se estiver configurada, roda também a suíte geral para verificar o que já funcionava.
4. **Registra o resultado.** Se todos os critérios e verificações passarem, aprova. Se uma expectativa falhar, pode tentar de novo. Se faltar evidência, a tarefa fica bloqueada. O resultado fica em `.harness/run_log.json`.

Quando um teste obrigatório já configurado e autorizado retorna um erro de execução no aceite inicial, o EvoHarness permite até `max_retries` chamadas no modo isolado e uma no modo direto para diagnosticar e corrigir a preparação do teste, preservando as asserções. Em seguida repete o aceite. Se a execução revelar uma falha funcional, segue para a implementação com esse erro. Se continuar inconclusiva, bloqueia a tarefa. O log preserva o resultado inicial e registra a tentativa de diagnóstico separadamente.

Veja os campos de evidência e os estados da CLI no [fluxo de execução](docs/fluxo-de-execucao.md).

Um teste de **aceite** verifica o resultado pedido por uma tarefa. Uma **suíte de regressão** verifica se o que já funcionava continua funcionando. Os dois podem ser usados na mesma execução.

Se o agente atingir o limite de tempo, o EvoHarness pode testar o trabalho que ele deixou e aprovar a tarefa se o aceite e as demais verificações passarem.

### Executar em uma branch isolada

A Web pode acompanhar o diário durante a execução. Se um leitor bloquear uma atualização, o EvoHarness [repete a gravação por um período curto](docs/fluxo-de-execucao.md#gravação-do-diário).

```powershell
evoharness run --isolated --task "Corrigir o resultado da calculadora" --verify "pytest -q tests/test_calculadora.py"
evoharness run --isolated --speckit --batch-size 1
evoharness run --resume ID_DA_EXECUCAO
```

`--isolated` exige um repositório Git com commit inicial, branch ativa e árvore limpa. Cada tarefa usa uma branch e uma worktree próprias. O agente encerra com um envelope JSON contendo `status_proposto`, `arquivos_alterados`, `resumo_alteracao` e `hipotese_ou_duvida`; o EvoHarness extrai o último objeto JSON da resposta, tolerando a transcrição que a CLI do agente imprime antes do envelope. O EvoHarness confere os caminhos com o Git, aplica os limites do diff, executa novamente os aceites sobre a árvore candidata e integra via fast-forward. Com `--speckit`, o EvoHarness marca a tarefa na worktree antes do commit. Se o código já passar na validação inicial, o commit contém apenas a marcação. O próximo lote pode começar com a árvore limpa.

`--non-interactive` também ativa a execução isolada e exige um caminho de validação executável, incluindo descoberta e criação de aceites com `--tdd` ou Spec Kit. Use `{prompt_file}` no comando do agente. O orçamento de contexto é medido em caracteres. Em caso de conflito, consulte o registro em `.harness/state/` e a worktree indicada no relatório. `--resume` recupera a publicação de um candidato já validado, incluindo o checklist e a limpeza da branch.

Se a árvore de trabalho do Git estiver suja, a CLI bloqueia a execução isolada e mostra a branch, o caminho do repositório e os primeiros 20 registros no formato de `git status --short`. Revise os caminhos, faça commit ou stash das alterações e rode novamente.

Na execução isolada, um caminho absoluto em `rules_files` que aponta para um arquivo do projeto passa a apontar para a cópia na worktree da tarefa. O EvoHarness também confere o checkout principal antes e depois dos comandos do agente e dos testes, inclusive quando um comando expira. Se detectar uma alteração, interrompe o lote com `ORIGINAL_CHECKOUT_CHANGED`, lista os caminhos e preserva as duas árvores para revisão. [Proteção do checkout principal](docs/fluxo-de-execucao.md#proteção-do-checkout-principal)

O perfil `host` é o padrão. No Linux com Bubblewrap, `--execution-profile sandbox` ativa a execução isolada e coloca agente e aceites em namespaces sem rede, com a worktree gravável e diretórios de runtime do sistema somente para leitura. O agente precisa funcionar offline com os recursos disponíveis na worktree e no runtime.

Quando há uma intenção de rollback gravada, `--resume` restaura o checkpoint da tentativa interrompida. Uma execução parcial pode ser retomada com o mesmo ID se o contrato, o commit base, a fonte e a árvore preservada continuarem correspondendo ao registro.

Desde `0.42.3`, o [controle de campos TypeScript](docs/fluxo-de-execucao.md#sensibilidade-do-teste-de-aceite) bloqueia a publicação quando uma interface reconhecida não permite verificar a grafia exata de um campo exigido. O diagnóstico `control_error` identifica o arquivo e o campo.

Desde `0.42.2`, uma nova execução isolada pode [investigar a terceira falha repetida](docs/fluxo-de-execucao.md#revisão-do-teste-de-aceite) também com um teste gerado e reutilizado. O EvoHarness preserva os testes que já pertenciam ao projeto.

Na versão `1.1.0`, o EvoHarness identifica os testes de aceite que falharam antes de abreviar relatórios TAP longos. Consulte `criteria_results[].failed_cases` na tentativa para ver os nomes.

Em execuções isoladas, o EvoHarness pode [comparar estruturas equivalentes](docs/fluxo-de-execucao.md#sensibilidade-do-teste-de-aceite) para detectar testes que exigem um nome auxiliar livre. Quando a integração informa a [atividade do agente](docs/fluxo-de-execucao.md#atividade-durante-a-chamada), o EvoHarness avisa sobre consultas repetidas e pode orientar a tentativa seguinte. As duas verificações usam os adaptadores disponíveis e dispensam alterações no YAML.

Para acompanhar uma execução, leia a data e a hora local no início de cada linha de `evoharness run`, inclusive nas mensagens do agente e da retomada. A prévia `--plan-only` e a saída JSON mantêm o formato anterior.

Se o teste gerado não conseguir executar, a CLI `1.1.0` [muda a orientação após erros repetidos](docs/fluxo-de-execucao.md#recuperação-de-erros-na-criação-do-teste) e continua com as tentativas disponíveis.

Na execução isolada, a CLI `1.1.0` pode pedir a revisão de um teste gerado quando o resultado muda entre LF e CRLF. A implementação fica preservada. Consulte [finais de linha no teste de aceite](docs/fluxo-de-execucao.md#finais-de-linha-no-teste-de-aceite).

Se a revisão do teste de um critério perdeu cenários e o EvoHarness restaurou a candidata, execute `evoharness run --resume ID` na raiz do projeto. A partir de `0.42.1`, com saldo para o agente de testes, o EvoHarness repete a revisão na base original, confere a falha funcional e revalida a implementação preservada. Consulte a [retomada após revisão recusada](docs/fluxo-de-execucao.md#retomada-após-revisão-recusada).

Para continuar a implementação de um critério do Spec Kit com falha registrada no aceite ou em `verify_suite`, use `evoharness run --resume ID --continue-implementation` na raiz do projeto. O EvoHarness exige o checkout principal limpo, confere a candidata preservada e recupera o teste e a falha registrada. Depois de aprovar o critério, continua os critérios pendentes e só atualiza o checklist após validar a tarefa inteira.

Se um critério posterior bloquear, o relatório mantém os aceites já aprovados na worktree e mostra as pendências dos demais. A integração da tarefa exige a validação conjunta.

Ao iniciar uma nova rodada isolada da mesma tarefa, o EvoHarness busca na última execução compatível a falha registrada para a etapa atual. A recuperação exige a mesma branch, o mesmo commit base e o mesmo contrato e revisão da fonte. O primeiro prompt da etapa recebe um trecho do diagnóstico com o ID da execução anterior quando houver espaço no orçamento de contexto. A nova worktree começa no commit base e o diff antigo fica fora dela. Depois de um reinício em `running_agent`, execute novamente o comando original da tarefa para usar esse contexto.

Na implementação isolada, se a candidata respeitar o escopo e o aceite reprovar, a próxima tentativa começa com os arquivos preservados e trabalha na primeira falha de aceite. Se o erro se repetir, o EvoHarness registra a ocorrência e pede outra abordagem até o limite da etapa. Consulte [tentativas e evidências](docs/fluxo-de-execucao.md#tentativas-e-evidências).

Se a validação de uma candidata isolada atingir o prazo, o EvoHarness preserva a árvore. Execute `evoharness run --resume ID --validation-timeout 600` para repetir o aceite sobre aquela árvore, sem outra chamada ao agente. Se o aceite reprovar, a falha fica registrada para orientar a próxima tentativa de implementação.

Em uma sessão isolada interativa, um comando de aceite fora da allowlist exige aprovação registrada, válida para a tarefa atual. Em execução desassistida ele fica inconclusivo.

No YAML, `dependencies` lista IDs de pré-requisitos e `allowed_paths` lista padrões de caminhos autorizados para o diff isolado. Um critério com `required: false` tem seu resultado registrado e pode permanecer sem evidência. O objetivo da tarefa continua exigindo aceite. Use `--batch-policy skip-dependents` para continuar pelas tarefas independentes ou `--batch-policy fail-fast` para parar na primeira falha.

Para um critério subjetivo em YAML, use `human_review: true` sem `acceptance_cmd`. Em um terminal interativo com `--isolated`, a decisão é registrada junto ao identificador da árvore candidata. `--non-interactive` rejeita essas tarefas antes de criar a branch.

### Verificar mais de um critério

Se a tarefa tiver dois critérios, você pode guardar um teste para cada um:

```yaml
tasks:
  - id: T001
    objective: Controlar a entrada em salas.
    preserve:
      - Manter o limite atual de jogadores.
    out_of_scope:
      - Mudar a tela do lobby.
    criteria:
      - id: C01
        description: Uma sala lotada responde HTTP 409.
        acceptance_cmd: node --test tests/sala-lotada.test.js
      - id: C02
        description: Uma sala com vaga aceita um novo jogador.
        acceptance_cmd: node --test tests/sala-com-vaga.test.js
```

No Spec Kit, um critério pode estar escrito abaixo da tarefa como `- Aceite [C01]: Uma sala lotada responde HTTP 409.`. Se a tarefa é `T001`, o EvoHarness procura um teste associado a `T001-C01`.

Cada critério fica como **aprovado**, **reprovado** ou **inconclusivo**. O log mostra a origem do critério, o comando usado e o resultado. Um critério inconclusivo mantém a tarefa bloqueada.

### Como os testes são encontrados

Para integrar outro runner, [registre um adaptador de aceite](docs/fluxo-de-execucao.md#registro-de-um-adaptador-de-aceite) na chamada Python da CLI. O projeto de destino não precisa fornecer código de integração.

Em projetos mistos, confira a [ordem de seleção dos testes de aceite](docs/fluxo-de-execucao.md#seleção-do-teste-de-aceite). Um comando explícito continua sujeito à autorização da execução isolada.

A descoberta automática reconhece cenários do Node.js com nomes como `T001-C01: sala lotada` em `tests/*.test.js` e arquivos Python como `tests/test_t001.py`. Você também pode usar `--verify` ou colocar um pequeno programa em `tests/acceptance/T001.py` para chamar o comando de teste que seu projeto usa.

No Spec Kit isolado, informe `--verify` com um comando de aceite específico para reaproveitar um teste existente na validação inicial. Sem um aceite declarado, o EvoHarness abre a etapa de teste e procura evidência nos arquivos de teste alterados nessa etapa. Assim, um teste que só compartilha o ID da tarefa fica fora da validação inicial.

Antes de passar `--verify "node --test caminho/do/teste.js"`, confirme que o teste existe no commit base e que o comando executa o cenário. Se o Node informar que o arquivo do teste não existe, o EvoHarness mostra o caminho e bloqueia antes de chamar o agente.

Na implementação isolada, se o agente encerrar com sucesso sem um envelope JSON legível, o EvoHarness pode validar as mudanças pelo Git e pelos testes. Isso exige alterações dentro do escopo e um comando de aceite obrigatório conhecido. O registro da tentativa indica `validated_without_envelope: true`. Erros de formato usam o orçamento de `max_retries` da etapa. [Veja as condições de validação](docs/fluxo-de-execucao.md#implementação-sem-envelope-json).

O resumo do envelope JSON é opcional. Um texto acima do limite de exibição é abreviado e a validação segue normalmente. Se faltar um campo obrigatório ou o envelope tiver um erro de formato, o EvoHarness preserva o diff dentro do escopo durante a criação do aceite ou a implementação e pede apenas a correção do envelope. Se as tentativas se esgotarem, a saída identifica `AGENT_FORMAT_ERROR` e informa a worktree preservada quando houver alterações.

Se o agente atingir `--timeout` durante a criação do aceite isolado sem entregar um teste com asserção reconhecida, o EvoHarness registra o timeout e leva a causa à próxima tentativa. Uma candidata dentro do escopo que já contém uma asserção continua sujeita à confirmação independente da falha funcional.

No Spec Kit isolado com TDD e sem `--verify`, o EvoHarness conduz tarefas agrupadas um critério por vez. O prompt inclui trechos da especificação quando o critério cita uma referência como `FR-006` ou `Regra 2`. O agente cria o teste e recebe a etapa de implementação depois de o EvoHarness confirmar a falha funcional. Se o teste quebrar durante a execução, a próxima chamada recebe o erro e corrige o teste preservado quando o diff passou nas verificações de escopo. Ao final, o EvoHarness roda todos os aceites e as verificações globais antes de marcar a tarefa como concluída.

Para o aceite, o código de saída `0` indica sucesso, `1` indica uma expectativa que falhou e os demais códigos deixam o resultado inconclusivo. Um teste que não conseguiu rodar, por exemplo por falta de uma dependência, precisa ser corrigido antes de servir de prova.

Quando o teste gera um relatório no formato TAP, o EvoHarness pode ler esse relatório para identificar o resultado. O mesmo leitor pode ser usado com ferramentas de teste diferentes.

## Configurar tempos e limites

O `evoharness init` gera `.harness/config.yaml` com os padrões de execução. A CLI usa primeiro a opção informada no comando, depois o valor do YAML e por fim o padrão interno se a chave estiver ausente. As opções da CLI valem só para a rodada e o comando `run` preserva o YAML. A fonte das tarefas, o caminho do repositório e o arquivo de configuração alternativo são selecionados na CLI.

| Opção | O que controla |
|---|---|
| `timeout_sec` | Limite base por chamada ao agente. Validações herdam o limite efetivo do agente quando não há limite independente. |
| `extend_timeout_sec` | Segundos adicionais por comando, com padrão `0`. `--extend-timeout` substitui esse valor na rodada. |
| `validation_timeout_sec` | Limite opcional e independente por comando de validação. `--validation-timeout` tem precedência. |
| `max_retries` | Limite por etapa, incluindo a primeira chamada. Um ciclo confirmado de planos inválidos pode encerrar a etapa antes desse limite. A [revisão do teste de aceite](docs/fluxo-de-execucao.md#revisão-do-teste-de-aceite) usa o saldo do QA. |
| `max_restarts` | Rodadas extras depois de um rollback. Use `0` para evitar recomeços. |
| `agent_restart` | Permite que o agente peça reinícios da tarefa. O padrão é `false`. |
| `max_agent_restarts` | Limite de pedidos de reinício aceitos por tarefa. O padrão é `1`. |
| `max_internal_tasks` | Total de atividades internas por tarefa original, incluindo as encadeadas. O padrão é `3`. Use `0` para desativar. |
| `max_context_chars` | Orçamento do prompt em caracteres, incluindo a memória opcional das tentativas. |
| `max_envelope_text_chars` | Limite de exibição por campo de texto livre no envelope da execução isolada. Padrão `500`; aceita inteiro positivo no YAML. |
| `locale` | Idioma das mensagens do EvoHarness e das explicações solicitadas ao agente para o usuário. Aceita `pt-BR` (padrão) ou `en`. |
| `max_log_lines` | Quantas linhas da saída de cada erro são mantidas. |
| `fast_check` | Uma checagem rápida, como compilação ou lint. |
| `reuse_candidate` | `true` por padrão. Em nova execução isolada, procura trabalho preservado antes de planejar e revalida com os comandos atuais. Use `--restore-candidate ID` ou `--restore-candidate ID:N` (posição em `attempts`, começando em 1) na CLI interativa para revisar uma execução específica, `--no-reuse-candidate` para partir da base ou `--reuse-candidate` para ativar. Consulte o [fluxo](docs/fluxo-de-execucao.md#reaproveitamento-entre-execuções). |
| `decompose` | `true` por padrão. Ativa o planejamento por tarefa no TDD isolado. As opções `--decompose` e `--no-decompose` prevalecem sobre o YAML. |
| `verify_suite` | A suíte geral de testes do projeto. No TDD isolado guiado por critérios do Spec Kit, roda após cada aceite aprovado e volta a rodar antes da integração. |
| `auto_commit` | Se o EvoHarness cria um commit ao aprovar uma tarefa. |
| `rollback_on_fail` | Na execução não isolada, controla a restauração dos arquivos graváveis e do índice ao esgotar as tentativas. |
| `keep_runs` | Quantas rodadas antigas guarda. O padrão é 20. |
| `isolated` | Ativa branches e worktrees dedicadas por tarefa. `init` grava `true`; configurações antigas que omitem a chave mantêm o fluxo anterior. |
| `max_changed_files` | Limite de arquivos por tentativa isolada. Padrão 20. |
| `max_changed_lines` | Limite da soma de linhas adicionadas e removidas. Padrão 1000. |
| `max_subdivisions` | Níveis de subdivisão de critérios quando uma tentativa isolada excede contexto ou diff. Padrão 2. |
| `allowed_commands` | Comandos literais de aceite declarados em arquivos de tarefas autorizados no perfil isolado. `--verify`, verificações do projeto e aceites descobertos pelos adaptadores já são autorizados. |
| `execution_profile` | `host` por padrão. `sandbox` exige Linux com Bubblewrap. |
| `verify` | Aceite padrão para tarefas sem comando ou critérios próprios. |
| `context_files` | Lista de arquivos de contexto para tarefas avulsas. `--context` aceita uma lista separada por vírgulas. |
| `tdd` | Habilita descoberta e criação de aceite. `null` ativa esse comportamento automaticamente no Spec Kit. |
| `batch_size`, `plan_only` | Seleção do lote e prévia do Spec Kit. Com `batch_size: null`, seleciona todas as pendentes. |
| `batch_policy` | Com `null`, o Spec Kit e a execução isolada param na primeira tarefa sem aprovação. No modo direto, o lote para se encontrar uma tarefa bloqueada. Use `skip-dependents` para seguir com as tarefas independentes. |

O EvoHarness escreve em inglês as instruções internas dos prompts de implementação, testes e auditoria. A configuração `locale` controla a apresentação ao usuário. Requisitos, arquivos, trechos de código e saídas de ferramentas são mantidos no idioma original. As chaves JSON, comandos e códigos de estado continuam com os mesmos nomes.
| `non_interactive` | Ativa a execução isolada sem diálogo. |

Com `timeout_sec: 180` e `extend_timeout_sec: 60`, cada comando tem 240 segundos. `evoharness run --speckit --batch-size 1 --extend-timeout 120` usa 300 segundos por comando. Passe `--extend-timeout 0` para usar só o limite base. Use `--no-plan-only` para executar um lote quando o YAML estiver configurado para prévia.

No perfil host, comandos iniciados por `opencode run --standalone` usam uma sessão privada do OpenCode v2 quando a API está disponível. Em timeout ou `Ctrl+C`, o EvoHarness pede a interrupção, confere se a sessão ficou inativa e encerra os processos locais. A CLI informa o resultado e registra o estado no diário da execução isolada. [Cancelamento do agente](docs/fluxo-de-execucao.md#cancelamento-do-agente)

Com `agent_restart: true`, o prompt oferece ao agente a opção de pedir um reinício nas etapas que permitem essa ação, enquanto houver saldo em `max_agent_restarts`. Um pedido aceito leva a tarefa de volta à validação inicial, preserva o trabalho já escrito e fica registrado como `agent_restart` no log. O limite é por tarefa e independe de `max_restarts`. Use `max_agent_restarts: 0` para aceitar zero pedidos.

Quando encontra um pré-requisito indispensável, o agente pode encerrar a chamada e propor uma atividade interna ligada a um critério obrigatório, com comando próprio de aceite. No modo isolado, o comando precisa estar autorizado. O EvoHarness executa a atividade interna e só volta à validação inicial da atividade pai quando esse aceite passa. Uma falha ou uma proposta acima de `max_internal_tasks` impede o prosseguimento da tarefa original. O log da tarefa guarda as propostas e as evidências dos aceites internos. A tarefa original continua sendo a unidade de aprovação.

`verify_suite: ""` é válido. Com Spec Kit ou TDD, o EvoHarness tenta encontrar uma suíte se o campo estiver vazio. Para definir uma na criação da configuração, use `init --verify-suite "npm test"`, por exemplo.

Use opções na linha de comando para mudar os limites de uma única execução:

```powershell
evoharness run --speckit --no-isolated --batch-size 1 --timeout 600 `
  --max-retries 3 --max-restarts 0 --no-commit --no-rollback
```

Nesse exemplo, o EvoHarness seleciona uma tarefa, tenta até três vezes por rodada e deixa as alterações na pasta para você revisar. Quando habilitado no modo não isolado, o rollback restaura os arquivos graváveis e o índice ao estado do início da tarefa, incluindo alterações locais que já existiam.

Na raiz do projeto, use `evoharness configure --languages` para separar o idioma de interação do idioma de trabalho, da documentação e dos novos identificadores. Confira os [padrões e a configuração sem diálogo](docs/fluxo-de-execucao.md#idiomas-do-projeto).

Na CLI `1.1.0`, os perfis gerenciados compatíveis do [OpenCode recebem um catálogo de ferramentas por papel](docs/fluxo-de-execucao.md#ferramentas-do-opencode). Durante a implementação isolada, o EvoHarness também [confere omissões na declaração de arquivos](docs/fluxo-de-execucao.md#arquivos-omitidos-na-implementação) antes de decidir se precisa chamar o agente novamente.

Veja todas as opções em `evoharness run --help` ou consulte o [exemplo de configuração](core/assets/config.example.yaml).

## Ver logs e melhorar as próximas rodadas

Desde `0.42.0`, a execução isolada aplica as conversões do Git antes da validação final e confere os arquivos alterados após integrar. Consulte a [proteção do checkout principal](docs/fluxo-de-execucao.md#proteção-do-checkout-principal). A memória também pode preservar a falha observada após a edição do próprio arquivo de implementação.

Na versão `0.41.0`, se uma tentativa isolada perder aprovações obrigatórias sem ganhar nenhuma, o EvoHarness restaura a implementação anterior para os mesmos critérios e comandos. O campo `restored_tree` identifica a árvore recuperada. A tarefa continua pendente até passar pelas validações. A opção `--no-reuse-candidate` só afeta o reaproveitamento entre execuções. Consulte a [recuperação de progresso](docs/fluxo-de-execucao.md#recuperação-de-progresso).

Desde `0.40.0`, o EvoHarness inclui no prompt novo até três falhas distintas da mesma etapa, quando há espaço. Consulte `retry_memory` em `.harness/run_log.json` para identificar as tentativas usadas, as evidências do runner e as hipóteses do agente. Veja [memória entre tentativas](docs/fluxo-de-execucao.md#memória-entre-tentativas).

Desde `0.39.0`, a execução isolada verifica se o teste detecta a remoção de campos explícitos como `Item.código` em interfaces TypeScript suportadas. O EvoHarness também bloqueia arquivos temporários não solicitados antes da publicação. Consulte os [controles da candidata](docs/fluxo-de-execucao.md#controles-da-candidata-isolada) para entender o escopo e os diagnósticos.

Desde `0.38.0`, a [revisão do teste de aceite](docs/fluxo-de-execucao.md#revisão-do-teste-de-aceite) pode usar `planning_agent_cmd` para investigar a terceira falha igual em uma execução isolada. Consulte `investigation` e `acceptance_review` no log. O relatório de `evoharness audit` conta tarefas interrompidas e só indica execução limpa quando todas passaram de primeira.

Use `evoharness audit --history` para consolidar falhas recorrentes por fase e levantar hipóteses com base nas execuções arquivadas. O relatório fica em `.harness/history-audit.md`.

`evoharness audit --benchmark BASE.json CANDIDATO.json CAOS.xml` compara rodadas equivalentes e evidências JUnit de caos. O resultado exige menos chamadas ao agente, nenhuma tarefa antes aprovada regressando e os casos `merge_conflict`, `malformed_json`, `orphan_timeout` e `concurrent_checklist` aprovados no relatório. Os artefatos versionados por hash ficam em `.harness/benchmarks/`. A promoção de orientações continua sujeita a aprovação explícita.

No terminal, as linhas `Atividade [T-032-C01] | Criando aceite | Executando agente` mostram qual tarefa ou critério está em execução. Quando o comando demora, a CLI repete a atividade com a data e a hora locais no formato `DD/MM/AAAA HH:MM:SS` e com o tempo decorrido em segundos.

`.harness/run_log.json` guarda a rodada mais recente. O histórico fica em `.harness/runs/`. Na criação do teste de aceite, consulte [`red_check_outcome`](docs/fluxo-de-execucao.md#resultado-do-teste-antes-da-implementação) em cada tentativa para entender o que o teste demonstrou. Cada relatório registra a versão da CLI em `evoharness_version`. Na execução isolada, o arquivo em `.harness/state/` registra a versão que iniciou a tarefa. Use `keep_runs: 0` se quiser guardar só o último log. O progresso do Spec Kit fica em outro arquivo e continua disponível para retomar as tarefas. Desde a versão `0.33.0`, o campo `red_check_outcome` identifica também a ausência de um tipo planejado quando o diagnóstico do TypeScript confirma o arquivo e o símbolo.

Para analisar o que falhou e gerar `.harness/improvements.md`:

```powershell
evoharness audit
evoharness audit --run-log ".harness/runs/NOME-DO-LOG.json"
```

Na raiz do projeto, execute `evoharness audit` para investigar uma etapa de escrita de testes demorada. Em `.harness/improvements.md`, procure `test_first`. Cada tentativa mostra a duração total, o tempo da chamada ao agente e a soma dos tempos de validação registrados. O traço indica ausência de medição. A diferença pode incluir operações do Git e preparação do contexto.

A auditoria padrão usa o próprio log. Use `audit --use-llm` se quiser que o agente configurado também analise os resultados.

Para revisar problemas que se repetiram em pelo menos duas rodadas:

```powershell
evoharness learn
evoharness learn --approve test-first-scope
evoharness learn --revoke test-first-scope
```

Use o ID mostrado por `learn` para aprovar ou desativar uma orientação. Só as orientações aprovadas entram nos prompts. Quando houver resultados comparáveis para a mesma tarefa, modelo e testes, o comando mostra as aprovações, as chamadas ao agente e o tempo antes e depois.

## Reinicializar o EvoHarness em um projeto

Na raiz do projeto, execute `evoharness reset` para ver a prévia. Copie para fora de `.harness/` qualquer configuração ou trabalho parcial que queira guardar. Para descartar os dados listados e reinstalar a configuração padrão, execute `evoharness reset --apply`.

**A confirmação apaga todo o conteúdo de `.harness/`, inclusive arquivos pessoais, o YAML, a memória, os logs e as implementações ainda não integradas.** A operação remove também as branches temporárias identificadas e reinstala as skills gerenciadas. O arquivo de controle `run.lock` permanece. O histórico de commits integrados, o código do projeto e os checkboxes em `tasks.md` continuam como estavam.

Use `--repo` para indicar outra raiz e `--agent` para escolher o agente da instalação. O padrão é a detecção automática. [Veja as verificações e os bloqueios do reset](docs/fluxo-de-execucao.md#reinicialização-do-projeto).

## Limpar a pasta .harness

```powershell
evoharness clean
evoharness clean --apply
evoharness clean --keep-runs 0 --apply
```

O primeiro comando mostra a prévia. O segundo remove rodadas que passaram do limite e arquivos temporários do EvoHarness com pelo menos 24 horas. O terceiro remove todo o histórico arquivado e preserva o último log. A limpeza também preserva a configuração, o progresso e seus arquivos pessoais.

O EvoHarness registra a versão do pacote, o hash Git de origem em `commit` e o indicador de alterações locais em `dirty`, no arquivo `.harness/version.json`. Quando a identidade muda, `previous_installation` guarda a identidade anterior. Instalações sem metadados de origem registram `commit: null`. Ao executar tarefas, o EvoHarness pode atualizar os guias gerenciados que continuam iguais aos originais. Guias editados manualmente são preservados.

O YAML tem sua própria `config_schema_version`. O comando `run` avisa quando encontra um esquema antigo e continua usando padrões internos para opções ausentes. Para incluir a versão do esquema e os padrões no arquivo, execute:

```powershell
evoharness init --migrate-config
```

A migração preserva valores, comentários e chaves personalizadas. Rodar tarefas continua sem regravar o YAML. Uma configuração com esquema mais recente exige uma instalação que entenda esse esquema.

## Para quem desenvolve o EvoHarness

- `harness.py` recebe os comandos do terminal.
- `core/` monta os prompts, executa o ciclo das tarefas e registra resultados.
- `adapters/` conecta fontes de tarefas, agentes e ferramentas de teste.
- `tests/` guarda a regressão da CLI e do núcleo Python.
- `tests_desktop/` guarda os testes de aceite e as fixtures do protótipo Desktop.
- `tests_web/` guarda os testes de aceite da Web.

Execute a regressão da CLI na raiz do repositório.

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q
```

Execute a validação do Desktop depois que a regressão da CLI passar. Para rodar ambas em sequência, a partir da raiz:

```powershell
python -m pytest -q
if ($LASTEXITCODE -eq 0) { python -m pytest -q tests_desktop }
```

Para executar apenas os aceites do Desktop com a CLI já validada, use `python -m pytest -q tests_desktop`. Consulte os requisitos nativos no [guia de validação do Desktop](specs/002-execucao-segura-bandeja/validation.md).

Para medir a cobertura de linhas, decisões e fluxos da CLI Python, siga o [guia de cobertura](docs/cobertura-cli.md).

A [avaliação do contrato público](docs/contrato-publico-minimo.md#validação-experimental-em-python) dispõe de um validador experimental em Python. O fluxo de `evoharness run` permanece inalterado.

Na raiz do EvoHarness, execute `python scripts/benchmark_contracts.py --scenario T06` para [simular um cenário de contratos](docs/avaliacao-de-contratos.md#como-executar-uma-simulação). O script confere os controles correto e defeituoso sem chamar o modelo. Cada execução preserva as evidências anteriores.

O laboratório usa `--protocol v2` por padrão desde a versão 0.27.0. Use `--protocol v1` para solicitar o formato anterior. Use `--protocol v3` para [separar dados da origem e proposta do planner](docs/contrato-publico-minimo.md#protocolo-experimental-v3). A opção pertence a `scripts/benchmark_planner.py`. O fluxo de `evoharness run` continua igual.

Para avaliar a geração de um contrato com o modelo local em uma tarefa de laboratório, consulte [como repetir um cenário do planner](docs/avaliacao-de-contratos.md#como-repetir-um-cenário-do-planner). Uma proposta encaminhada para revisão ainda precisa ser comparada com os requisitos.

Para comparar mudanças de prompt com os mesmos cenários, aceites e modelos, consulte o [benchmark de prompts](docs/benchmark-de-prompts.md).

Para acompanhar a ordem dos experimentos com modelos locais e as decisões tomadas após cada rodada, consulte o [plano de validação com modelos locais](docs/plano-de-validacao-modelos-locais.md).

Na primeira criação de aceite por critério em projetos Node, o EvoHarness prioriza o teste já associado à tarefa e os métodos que ele chama em módulos locais importados. Quando essas referências não podem ser resolvidas, usa a seleção por termos do critério.

Para comparar os dois Qwen na instalação atual, execute `python scripts/benchmark_qwen.py`. A matriz cobre aceite pronto, reparo de teste, criação de aceite e avanço entre critérios. Edite os modelos, cenários e limites em [scripts/benchmark_qwen.json](scripts/benchmark_qwen.json).

Na execução isolada, o EvoHarness confere se o diagnóstico ficou em `tests/` e executa o teste antes de decidir se a implementação pode começar. Um aceite Python independente gerado pelo agente precisa chegar a uma asserção nativa do teste descoberto. Para expectativas que exigem evidência independente, forneça o comando de aceite do critério. [Fluxo de execução](docs/fluxo-de-execucao.md#criação-e-diagnóstico-do-aceite)

Na criação de aceite, o modelo escreve o teste no runner do projeto. O EvoHarness executa o aceite, confere a evidência e controla a passagem para a implementação.

No isolado, o EvoHarness pode interromper a chamada ao detectar escrita em produção durante a criação do teste. Se o agente sair com sucesso sem envelope, o Evo ainda roda o teste descoberto quando o diff ficou no escopo. Se o teste novo passar antes da implementação, o Evo preserva o arquivo e pede ao agente que prepare o estado inicial, chame a operação do projeto e confira o efeito produzido pela chamada. Se o teste chamar uma operação ausente, o Evo orienta o agente a usar uma interface existente ou registrar qual decisão de produto falta. Se o adaptador reconhecer uma falha explícita e incondicional no fim do cenário, o Evo informa o arquivo e a linha e pede a correção do teste. A implementação só começa após a falha funcional ser confirmada. [Etapas de aceite](docs/fluxo-de-execucao.md#criação-e-diagnóstico-do-aceite)

Desde `0.30.0`, uma violação de escopo durante a criação isolada do teste de aceite consome uma tentativa da etapa. O EvoHarness registra a evidência, restaura a árvore e, enquanto houver saldo em `max_retries`, pede novamente apenas o teste. Isso vale para violações repetidas, excesso de arquivos ou linhas e possíveis cópias de arquivos de produto em `tests/`. Consulte [como conferir a recuperação](docs/fluxo-de-execucao.md#recuperação-do-escopo-do-aceite).

Se a chamada terminar com sucesso e sem entregar nenhum arquivo, o EvoHarness registra `acceptance_not_delivered` na tentativa e pede um cenário mínimo em `tests/` na próxima chamada. Sem entrega ao fim das tentativas, o diagnóstico da tarefa é `INCONCLUSIVE_ACCEPTANCE`.

Na criação isolada do aceite, o EvoHarness verifica a falha funcional em uma cópia temporária. Para [entradas textuais existentes](docs/fluxo-de-execucao.md#aceite-de-entradas-textuais-existentes), um teste novo que passa pode dispensar a implementação se detectar cada remoção e tolerar uma linha em branco. A regressão continua obrigatória quando configurada. [Etapas de aceite](docs/fluxo-de-execucao.md#criação-e-diagnóstico-do-aceite)

## Gerar o EvoHarness Desktop no Windows

Esta seção preserva as instruções do protótipo anterior. O planejamento atual está nas [tarefas da Web](specs/004-evoharness-web/tasks.md). O uso e a validação da CLI 1.0 dispensam essas etapas.

Instale o Microsoft C++ Build Tools com a carga de trabalho **Desenvolvimento para desktop com C++**, o Microsoft Edge WebView2 Runtime e o Rust via rustup com destino MSVC. O arquivo `apps/desktop/rust-toolchain.toml` fixa a versão do Rust. Use as versões de Node.js e npm indicadas em `apps/desktop/package.json`. [Pré-requisitos do Tauri no Windows](https://v2.tauri.app/start/prerequisites/#windows).

Na raiz do repositório, execute no PowerShell.

```powershell
Set-Location apps/desktop
npm ci
npm run tauri -- build --no-bundle -- --locked
```

O Tauri compila a interface, incorpora os arquivos no aplicativo e grava `apps/desktop/src-tauri/target/release/evoharness-desktop.exe` no diretório padrão do Cargo. `--locked` usa as dependências do `Cargo.lock`. O build gera um executável, com a geração de instaladores desabilitada.

Ainda em `apps/desktop`, abra o executável com `.\src-tauri\target\release\evoharness-desktop.exe`. Para executar tarefas no modo CLI do Desktop, instale o EvoHarness e confirme que `evoharness capabilities --json` funciona no mesmo PowerShell.

| Comando em `apps/desktop` | Quando usar |
|---|---|
| `npm run tauri -- dev` | Abre o aplicativo nativo em desenvolvimento, com recarga da interface. |
| `npm run dev` | Abre o servidor Vite para trabalhar na interface no navegador. As funções nativas do Tauri exigem o aplicativo. |
| `npm run build` | Verifica o TypeScript e gera os arquivos estáticos da interface em `dist`. |
| `npm run typecheck` | Verifica os tipos do TypeScript sem gerar arquivos. |
| `npm test` | Executa os testes unitários da interface sem abrir o aplicativo. |
| `cargo test --locked --manifest-path src-tauri/Cargo.toml` | Executa os testes Rust sem abrir o aplicativo. |
| `npm run test:e2e` | Compila a variante de teste e executa o WebDriver em uma sessão gráfica do Windows. |

## Comandos práticos

Rode os comandos na pasta do projeto onde quer trabalhar. `init`, `run`, `audit`, `learn` e `clean` também aceitam `--repo "C:\caminho\do\projeto"`.

### Instalação e configuração

| Comando | O que ele faz |
|---|---|
| `python -m pip install --upgrade "C:\estudo\ia\EvoHarness"` | Instala ou atualiza o EvoHarness a partir da pasta indicada. |
| `evoharness --version` | Mostra a versão instalada. |
| `evoharness capabilities --json` | Mostra a versão e as capacidades declaradas pela CLI instalada. |
| `evoharness init` | Cria a configuração se faltar e instala o guia do agente detectado. |
| `evoharness init --agent codex --verify-suite "python -m pytest -q"` | Instala o guia do Codex e define a suíte ao gerar o YAML. Também aceita `opencode`, `claude` e `all`. |
| `evoharness init --migrate-config` | Atualiza o esquema preservando valores e comentários. Mostra chaves adicionadas, alteradas e removidas. |
| `evoharness init --force` | Sobrescreve a configuração e a skill do agente quando você quer regenerar os arquivos. |

### Escolher tarefas e validações

| Comando | O que ele faz |
|---|---|
| `evoharness run --task "Corrigir a soma" --verify "pytest tests/test_soma.py -q"` | Executa uma tarefa avulsa e roda o teste indicado para confirmar o resultado. |
| `evoharness run --task "Corrigir a soma" --tdd` | Descobre ou cria o aceite da tarefa antes de implementar. O Spec Kit já ativa esse comportamento por padrão. |
| `evoharness run --tasks-file backlog.yaml` | Executa as tarefas descritas no arquivo YAML. |
| `evoharness run --speckit` | Executa tarefas pendentes da feature ativa. |
| `evoharness run --speckit "specs/002-execucao-segura-bandeja/tasks.md" --batch-size 3 --plan-only` | Mostra até três tarefas pendentes do arquivo escolhido e a ordem de execução, sem chamar o agente. |
| `evoharness run --speckit --batch-size 3 --no-plan-only --batch-policy skip-dependents` | Executa o lote e, após uma falha, pula as dependentes e segue com as independentes. `fail-fast` encerra o lote na falha. |

Use `--fast-check` para lint ou compilação rápida e `--verify-suite` para acrescentar uma suíte global. `--no-tdd` desativa a descoberta ou criação de aceite. `--config` seleciona outro YAML. `--agent-cmd` substitui o comando do agente só naquela execução. `--context` e `--rules` recebem listas de arquivos separadas por vírgula. [Exemplo de configuração](core/assets/config.example.yaml).

### Isolamento, tempo e recuperação

| Comando | O que ele faz |
|---|---|
| `evoharness run --speckit --isolated --non-interactive --batch-size 1` | Executa uma tarefa em worktree própria, sem diálogos. Use `--interactive` num terminal para tarefas que exigem revisão humana. |
| `evoharness run --speckit --no-isolated --batch-size 1 --no-commit --no-rollback` | Executa direto na árvore local e deixa as alterações disponíveis para revisão, mesmo após falha. |
| `evoharness run --speckit --batch-size 1 --timeout 300 --validation-timeout 900 --max-retries 3 --max-restarts 0` | Dá cinco minutos a cada chamada do agente e quinze a cada comando de validação. Permite até três tentativas contando a inicial e desativa recomeços após rollback. |
| `evoharness run --resume ID --validation-timeout 1200` | Retoma a execução isolada registrada. Se a validação expirou, verifica o checkpoint preservado sem chamar o agente novamente. |

`--execution-profile host` usa o ambiente da máquina. `--execution-profile sandbox` exige Linux com Bubblewrap e restringe o agente e os comandos de aceite a um ambiente sem rede. `--extend-timeout` acrescenta segundos ao limite do agente e às verificações que herdam esse limite. Os estados de recuperação e as condições de publicação estão descritos no [fluxo de execução](docs/fluxo-de-execucao.md).

### Auditoria e manutenção

| Comando | O que ele faz |
|---|---|
| `evoharness audit` | Lê o último log e grava um relatório em `.harness/improvements.md`. |
| `evoharness audit --run-log ".harness/runs/NOME-DO-LOG.json"` | Audita uma rodada arquivada. Acrescente `--use-llm` para incluir a análise do agente configurado. |
| `evoharness audit --history` | Consolida padrões de falha no histórico em `.harness/history-audit.md`. |
| `evoharness audit --benchmark BASE.json CANDIDATO.json CAOS.xml` | Compara duas rodadas equivalentes e verifica os casos de caos no relatório JUnit. |
| `evoharness learn` | Mostra sugestões baseadas em problemas que se repetiram no histórico. |
| `evoharness learn --approve test-first-scope` | Aprova a orientação indicada para as próximas rodadas. Use `--revoke test-first-scope` para desativá-la. |
| `evoharness clean` | Mostra quais arquivos antigos do EvoHarness podem ser removidos. |
| `evoharness reset` | Mostra os dados e as branches que serão descartados. |
| `evoharness reset --apply` | Descarta o estado local do EvoHarness e recria a instalação padrão no projeto. |
| `evoharness clean --apply` | Remove os arquivos listados pela limpeza, como logs antigos e temporários. |
| `evoharness clean --keep-runs 0 --apply` | Remove os logs arquivados e preserva o último log. |
| `evoharness --help` | Lista os subcomandos. Use `evoharness run --help` ou a opção `--help` no subcomando desejado para ver seus parâmetros. |

### Recuperação progressiva

Acrescente `--progressive-recovery` a `evoharness run` para orientar o agente em falhas recorrentes da implementação. Consulte o [fluxo de execução](docs/fluxo-de-execucao.md).

### Pistas entre tarefas

Use `--related-context` em `evoharness run` para comparar até 30 rodadas locais da implementação. Consulte o [fluxo de execução](docs/fluxo-de-execucao.md).

### Formato compacto do prompt

Use `evoharness run --prompt-format compact` com a fonte escolhida para reduzir o texto fixo das etapas de execução. Consulte o [fluxo de execução](docs/fluxo-de-execucao.md).

### Comparação de rodadas

Use `evoharness audit --history` no projeto para comparar variantes de recuperação, formato e pistas por contrato, fase, modelo e perfil. Consulte o [fluxo de execução](docs/fluxo-de-execucao.md).

Na Web, abra **Detalhes da CLI** antes de iniciar. Revise as opções por execução no [guia da Web](specs/004-evoharness-web/quickstart.md).

Em `--isolated`, se a suíte falhar após o aceite, consulte o [diagnóstico da suíte](docs/fluxo-de-execucao.md#diagnóstico-da-suíte) antes de pedir outra alteração ao agente. O EvoHarness tenta revalidar automaticamente uma vez na implementação quando a base reproduz a falha ou o runner informa falha de ambiente. Quando o EvoHarness indicar validação pendente, corrija a causa e use `evoharness run --resume ID` para repetir os testes sem chamar o agente.

Na Web, acompanhe a chamada atual, a última tentativa e as falhas recorrentes no [painel de execução](specs/004-evoharness-web/quickstart.md#acompanhar-a-execução).

Se o plano do Spec Kit estiver vazio ou inválido, consulte [como corrigir a prévia](specs/004-evoharness-web/quickstart.md#corrigir-a-prévia-do-spec-kit).

Consulte o [roteiro de aceite privado pela VPN](specs/004-evoharness-web/quickstart.md#validar-a-t017-pela-vpn) para comparar o histórico da Web com os relatórios locais da CLI.

Se o controle detectar `WEAK_ACCEPTANCE` em um teste novo elegível no modo isolado, o EvoHarness preserva a implementação e permite até três revisões do teste dentro do saldo de `test_first`. Cada revisão exige nova validação.

Use `evoharness commands` na raiz do projeto para [consultar comandos, resultados e diferenças entre tentativas](docs/diario-de-comandos.md).

Consulte o [compositor de opções](docs/compositor.md) com `evoharness capabilities --json --run-options`.

Para conferir valores antes de executar, use `capabilities --json --preview-options` conforme o [guia](docs/compositor.md).

A partir de `1.38.0`, uma execução de tarefas ocupa a máquina até terminar. A CLI e a Web compartilham a [reserva de execução](docs/fluxo-de-execucao.md).

Execute `evoharness web retention` para revisar a [política de retenção](specs/004-evoharness-web/quickstart.md) sem gravar mudanças.

Consulte a [recuperação por evidência](docs/recuperacao-por-evidencia.md) para interpretar repetições de aceite e a preservação de candidatas.

Use `evoharness commands --simulate ID` para [simular a recuperação em um histórico](docs/diario-de-comandos.md).

Lotes com `--tasks-file` (YAML com a lista `tasks`) ou `--speckit` aguardam 30 segundos entre tarefas. Use `--task-delay 0` para desativar ou defina `task_delay_sec` no YAML.

Use `run --active-limit SEGUNDOS` em execuções novas para [limitar o trabalho acumulado por tarefa](docs/compositor.md).

Antes de chamar o agente local, o EvoHarness verifica se encontra os executáveis simples configurados. Se aparecer `ENVIRONMENT_UNAVAILABLE`, revise o caminho do programa e o `PATH` do processo. Consulte o [fluxo de execução](docs/fluxo-de-execucao.md).

Depois de uma pausa por `ACTIVE_LIMIT` no planejamento, após criar o teste ou entre critérios na execução isolada, [revise a candidata antes de retomar](docs/compositor.md). A retomada pode chamar o agente novamente.

O EvoHarness detecta [erros recorrentes na execução do teste de aceite](docs/fluxo-de-execucao.md#recuperar-uma-tentativa-sem-progresso) mesmo quando o agente modifica arquivos a cada tentativa. Consulte o diário para identificar a regra `inconclusive_repeated`.

Para operações públicas executáveis, o EvoHarness pode [pedir ao agente que substitua verificações apenas textuais por testes do comportamento](docs/contrato-publico-minimo.md#ct01-comportamento) antes de liberar a implementação.

O [fluxo de execução](docs/fluxo-de-execucao.md) também aceita cenários compactos de Node com uma asserção nativa em uma linha.

Para conferir a [linha do tempo](docs/diario-de-comandos.md), execute `evoharness commands --run ID --events` na raiz do projeto.

Na Web, abra **Comandos e resultados** e escolha **Linha do tempo** para consultar as saídas e filtrar falhas.

Antes de retomar uma tarefa interrompida, consulte a [matriz de recuperação](docs/eventos-de-execucao.md#mel-58). A CLI recusa registros incompatíveis.

## Selecionar skills por etapa

Na raiz do projeto, execute `evoharness configure --skills` ou use **Skills** na Web. Revise os arquivos antes de autorizar o envio de instruções ao agente. Consulte o [guia de configuração](docs/fluxo-de-execucao.md#skills-por-etapa). Sem configuração, os comandos existentes permanecem inalterados.

Em novas execuções, acrescente `--slice-context` para [priorizar trechos por linha](docs/compositor.md) no contexto do agente.

Quando aparecer `CONTEXT_LIMIT`, confira a quantidade de caracteres indicada e [ajuste o contexto](docs/fluxo-de-execucao.md#limite-de-contexto).

O [diário de comandos](docs/diario-de-comandos.md) pode ser correlacionado com as tentativas por `metrics.command_run` em `.harness/run_log.json`.

Para experimentar a [calibração por fase](docs/compositor.md#calibração-do-tempo), use `run --auto-calibration`. A opção vem desligada. `--timeout` e `--extend-timeout` prevalecem, inclusive com extensão zero.

Use `evoharness audit --history` no projeto para comparar os primeiros cartões com e sem `--slice-context` em rodadas comparáveis.

O campo `metrics.statistics_sec` do histórico separa durações e timeouts do agente e das verificações por fase.

A prévia da Web estima o tempo de espera se o lote inteiro for executado.

Em `tasks.md`, use `## Checklist auxiliar` antes das verificações que não representam tarefas. Inicie a lista de tarefas em outro título.

O TDD isolado aceita [controles de presença de chaves JSON](docs/fluxo-de-execucao.md#aceite-de-chaves-json) com objetivo explícito e teste de aceite.
