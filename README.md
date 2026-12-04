# EvoHarness

O EvoHarness ajuda um agente de código a executar **uma tarefa por vez**. Ele dá ao agente a tarefa e os arquivos que ajudam a entendê-la. Depois, roda os testes. Se um teste falhar, mostra ao agente o erro para que ele tente corrigir.

Você pode usar OpenCode, Claude Code, Codex ou outro agente de terminal. O projeto também pode usar qualquer linguagem. O EvoHarness roda os comandos de teste que você indicar ou que ele encontrar no projeto.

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

O `init` cria `.harness/config.yaml` e instala um guia para o agente. Se você omitir `--agent`, o EvoHarness tenta detectar qual agente está disponível. Para usar outro comando, ajuste `agent_cmd` no arquivo de configuração ou passe `--agent-cmd` ao rodar.

Todos os comandos usam a pasta atual por padrão. Se estiver em outra pasta, passe `--repo "C:\caminho\do\projeto"`.

## Rodar tarefas

### Usar o Spec Kit

Na pasta do projeto, rode:

```powershell
evoharness run --speckit
```

O EvoHarness abre o `tasks.md` da feature ativa. Ele segue a ordem das dependências, executa as tarefas pendentes e para na primeira tarefa bloqueada ou que falhar de vez.

Para ver as próximas tarefas antes de executar:

```powershell
evoharness run --speckit --batch-size 3 --plan-only
```

Retire `--plan-only` para executar o lote. Sem `--batch-size`, ele seleciona todas as tarefas pendentes. Para escolher outra feature, passe o caminho, como `--speckit "specs/001-feature/tasks.md"`.

Use `--speckit` quando quiser delegar a implementação das tarefas ao EvoHarness. Ele usa o agente e o modelo configurados em `agent_cmd`. Continue usando seu agente padrão para criar a especificação, o plano e a lista de tarefas, e para as etapas seguintes. Em projetos sem Spec Kit, use `--task` ou `--tasks-file`.

Na descoberta automática, o EvoHarness confere se o `tasks.md` fica na pasta da feature indicada pelo Spec Kit. Quando uma tarefa passa na validação, o EvoHarness troca seus checkboxes de `[ ]` para `[x]` e preserva o restante do arquivo. Tarefas reprovadas ou bloqueadas ficam pendentes. Na próxima execução, aprovações já registradas em `.harness/speckit-progress.json` são refletidas no checklist se os documentos ainda forem da mesma revisão. A prévia com `--plan-only` só lê os arquivos.

As pastas `specs/`, `.specs/` e `.specify/` ficam fora dos commits automáticos e do rollback do EvoHarness. A marcação no `tasks.md` da feature fica disponível para o Spec Kit na pasta de trabalho.

### Rodar no OpenCode e interromper

Na conversa do OpenCode, digite `!evoharness run --speckit` para abrir o modo terminal e rodar o comando diretamente. A skill também pode pedir ao agente que rode o EvoHarness, mas a conversa pode continuar chamando ferramentas ou editando arquivos. Para acompanhar a saída e ter controle sobre a interrupção, rode o comando diretamente no terminal.

No PowerShell, pressione `Ctrl+C` no terminal em que o EvoHarness está rodando para interromper a execução. Se o OpenCode iniciou um processo em segundo plano, encerrar a conversa pode deixar esse processo ativo. Confira se ele terminou antes de recomeçar.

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

Um teste de **aceite** verifica o resultado pedido por uma tarefa. Uma **suíte de regressão** verifica se o que já funcionava continua funcionando. Os dois podem ser usados na mesma execução.

Se o agente atingir o limite de tempo, o EvoHarness pode testar o trabalho que ele deixou e aprovar a tarefa se o aceite e as demais verificações passarem.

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

A descoberta automática reconhece cenários do Node.js com nomes como `T001-C01: sala lotada` em `tests/*.test.js` e arquivos Python como `tests/test_t001.py`. Você também pode usar `--verify` ou colocar um pequeno programa em `tests/acceptance/T001.py` para chamar o comando de teste que seu projeto usa.

Para o aceite, o código de saída `0` indica sucesso, `1` indica uma expectativa que falhou e os demais códigos deixam o resultado inconclusivo. Um teste que não conseguiu rodar, por exemplo por falta de uma dependência, precisa ser corrigido antes de servir de prova.

Quando o teste gera um relatório no formato TAP, o EvoHarness pode ler esse relatório para identificar o resultado. O mesmo leitor pode ser usado com ferramentas de teste diferentes.

## Configurar tempos e limites

Edite `.harness/config.yaml` dentro do projeto. Estas são as opções mais usadas:

| Opção | O que controla |
|---|---|
| `timeout_sec` | Segundos por chamada ao agente ou por comando de validação. |
| `max_retries` | Tentativas por rodada, contando a primeira. |
| `max_restarts` | Rodadas extras depois de um rollback. Use `0` para evitar recomeços. |
| `max_context_chars` | Tamanho do contexto que vai para o agente. |
| `max_log_lines` | Quantas linhas da saída de cada erro são mantidas. |
| `fast_check` | Uma checagem rápida, como compilação ou lint. |
| `verify_suite` | A suíte geral de testes do projeto. |
| `auto_commit` | Se o EvoHarness cria um commit ao aprovar uma tarefa. |
| `rollback_on_fail` | Se restaura os arquivos graváveis ao esgotar as tentativas. |
| `keep_runs` | Quantas rodadas antigas guarda. O padrão é 20. |

`verify_suite: ""` é válido. Com Spec Kit ou TDD, o EvoHarness tenta encontrar uma suíte se o campo estiver vazio. Para definir uma na criação da configuração, use `init --verify-suite "npm test"`, por exemplo.

Use opções na linha de comando para mudar os limites de uma única execução:

```powershell
evoharness run --speckit --batch-size 1 --timeout 600 `
  --max-retries 3 --max-restarts 0 --no-commit --no-rollback
```

Nesse exemplo, o EvoHarness seleciona uma tarefa, tenta até três vezes por rodada e deixa as alterações na pasta para você revisar. O rollback automático usa o último commit como referência para os arquivos graváveis, por isso pode desfazer alterações locais que você ainda não salvou no Git.

Veja todas as opções em `evoharness run --help` ou consulte o [exemplo de configuração](core/assets/config.example.yaml).

## Ver logs e melhorar as próximas rodadas

`.harness/run_log.json` guarda a rodada mais recente. O histórico fica em `.harness/runs/`. Use `keep_runs: 0` se quiser guardar só o último log. O progresso do Spec Kit fica em outro arquivo e continua disponível para retomar as tarefas.

Para analisar o que falhou e gerar `.harness/improvements.md`:

```powershell
evoharness audit
evoharness audit --run-log ".harness/runs/NOME-DO-LOG.json"
```

A auditoria padrão usa o próprio log. Use `audit --use-llm` se quiser que o agente configurado também analise os resultados.

Para revisar problemas que se repetiram em pelo menos duas rodadas:

```powershell
evoharness learn
evoharness learn --approve test-first-scope
evoharness learn --revoke test-first-scope
```

Use o ID mostrado por `learn` para aprovar ou desativar uma orientação. Só as orientações aprovadas entram nos prompts. Quando houver resultados comparáveis para a mesma tarefa, modelo e testes, o comando mostra as aprovações, as chamadas ao agente e o tempo antes e depois.

## Limpar a pasta .harness

```powershell
evoharness clean
evoharness clean --apply
evoharness clean --keep-runs 0 --apply
```

O primeiro comando mostra a prévia. O segundo remove rodadas que passaram do limite e arquivos temporários do EvoHarness com pelo menos 24 horas. O terceiro remove todo o histórico arquivado e preserva o último log. A limpeza também preserva a configuração, o progresso e seus arquivos pessoais.

O EvoHarness registra sua versão em `.harness/version.json`. Ao executar tarefas, ele pode atualizar os guias que instalou e que continuam iguais aos originais. Guias editados manualmente são preservados.

## Para quem desenvolve o EvoHarness

- `harness.py` recebe os comandos do terminal.
- `core/` monta os prompts, executa o ciclo das tarefas e registra resultados.
- `adapters/` conecta fontes de tarefas, agentes e ferramentas de teste.
- `tests/` guarda os testes do próprio EvoHarness.

Para rodar os testes do EvoHarness, entre na pasta dele:

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q
```

## Comandos práticos

Rode os comandos na pasta do projeto onde quer trabalhar. Para usar outra pasta, acrescente `--repo "C:\caminho\do\projeto"` aos comandos do EvoHarness.

| Comando | O que ele faz |
|---|---|
| `python -m pip install --upgrade "C:\estudo\ia\EvoHarness"` | Instala ou atualiza o EvoHarness a partir da pasta indicada. |
| `evoharness init` | Prepara o projeto, cria a configuração se faltar e instala o guia do agente. |
| `evoharness run --speckit --batch-size 3 --plan-only` | Mostra até três tarefas pendentes e a ordem em que serão executadas. |
| `evoharness run --speckit` | Executa as tarefas pendentes do Spec Kit e para se uma falhar de vez ou ficar bloqueada. |
| `evoharness run --speckit --batch-size 1 --no-commit --no-rollback` | Executa só uma tarefa e deixa as alterações na pasta para revisão, mesmo se ela falhar. |
| `evoharness run --task "Corrigir a soma" --verify "pytest tests/test_soma.py -q"` | Executa uma tarefa avulsa e roda o teste indicado para confirmar o resultado. |
| `evoharness run --tasks-file backlog.yaml` | Executa as tarefas descritas no arquivo YAML. |
| `evoharness audit` | Lê o último log e grava um relatório em `.harness/improvements.md`. |
| `evoharness learn` | Mostra sugestões baseadas em problemas que se repetiram no histórico. |
| `evoharness clean` | Mostra quais arquivos antigos do EvoHarness podem ser removidos. |
| `evoharness clean --apply` | Remove os arquivos listados pela limpeza, como logs antigos e temporários. |
| `evoharness run --help` | Mostra todas as opções para executar tarefas. |
