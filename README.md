# EvoHarness

Orquestrador agnóstico, determinístico e auto-evolutivo para engenharia de software assistida por agentes CLI locais ou remotos (OpenCode, Claude Code, Codex, Ollama, etc.).

O mesmo loop atende tarefas avulsas, backlogs e Spec Kit. O comando do agente é configurável em `agent_cmd` ou `--agent-cmd`; as recomendações para abrir sessões novas pertencem à CLI escolhida.

O **EvoHarness** envolve qualquer agente de linha de comando em um ciclo fechado de execução atômica: monta contexto enxuto dentro de um orçamento fixo de caracteres, valida cada entrega com comandos reais de build/teste, injeta logs sanitizados de erro em caso de falha, cria checkpoints Git automáticos quando tudo passa e executa rollback limpo quando uma tarefa esgota suas tentativas.

---

## Arquitetura

```text
EvoHarness/
├── harness.py                  # Ponto de entrada CLI unificado (subcomandos: run, audit)
├── core/
│   ├── models.py               # Modelos canônicos: Task, RunConfig, AttemptRecord, TaskResult
│   ├── context.py              # ContextBuilder com orçamento de caracteres e injeção de regras/erros
│   ├── loop.py                 # OrchestratorLoop: ciclo atômico, retentativa, checkpoint e rollback
│   ├── telemetry.py            # TelemetryStore e classificação heurística de falhas
│   ├── assets/                 # Skill, configuração de referência e templates de prompt
│   └── auditor.py              # HarnessAuditor: diagnóstico offline e assistido por LLM
├── adapters/
│   ├── runner.py               # AgentRunner: execução headless via {prompt_file} ou {prompt}
│   ├── verifier.py             # Verifier: comandos de validação, sanitização de logs e Git ops
│   └── source.py               # Adaptadores de entrada: CLI (--task), YAML (--tasks-file) e Spec Kit (--speckit)
└── tests/                      # Suíte completa de testes unitários e de integração (pytest)
```

---

## Requisitos

- **Python 3.11+**
- **Git** inicializado no repositório alvo (com pelo menos um commit inicial)
- **PyYAML** (`pip install pyyaml`) e **pytest** (`pip install pytest`)

---

## Configuração do Repositório Alvo

`evoharness init` preenche `verify_suite` quando encontra um comando de validação para Node.js, .NET, Maven, Gradle, Rust, Go ou Python. Para Node.js, usa um script `verify` ou `test` do `package.json`. Se houver mais de um candidato ou se nenhum for encontrado, o instalador mostra um aviso e deixa o campo vazio.

Para definir o comando durante a criação do YAML, use `evoharness init --verify-suite "<comando>"`. Se o YAML já existir, edite-o diretamente para preservar suas outras configurações.

1. Crie `.harness/config.yaml` na raiz do repositório onde o agente irá atuar (use `core/assets/config.example.yaml` como base):

```yaml
agent_cmd: 'opencode run --standalone < "{prompt_file}"'
fast_check: "python -m py_compile src/*.py"
verify_suite: "pytest -q"
max_retries: 9
max_restarts: 3
max_context_chars: 14000
max_log_lines: 120
timeout_sec: 180
auto_commit: true
rollback_on_fail: true
rules_files:
  - "AGENTS.md"
  - "constitution.md"
```

`max_retries` inclui a primeira tentativa de cada rodada. Esgotadas as tentativas, o EvoHarness restaura o checkpoint Git e inicia uma nova rodada sem o erro anterior no prompt. `max_restarts` limita as rodadas adicionais e aceita zero. Na CLI, use `--max-retries` e `--max-restarts` para sobrescrever esses limites. `--no-rollback` desativa também os recomeços, que dependem do reset.

2. Adicione `.harness/` ao `.gitignore` do repositório alvo para manter o working tree limpo durante os checkpoints e rollbacks automáticos.

---

## Fontes de Tarefas (Quem Gera o Quê)

O EvoHarness **não gera arquivos de tarefas automaticamente** — ele consome uma das três fontes abaixo conforme o fluxo do projeto:

| Flag CLI | Arquivo / Entrada | Quem gera | Quando usar |
| :--- | :--- | :--- | :--- |
| `--speckit` | `specs/<feature>/tasks.md` | **GitHub Spec Kit** (`specify-cli`) | Projetos gerenciados com Spec Kit. O EvoHarness extrai automaticamente os itens pendentes (`- [ ]`) e anexa os documentos da spec. |
| `--task` | Texto direto na CLI | **Você** (linha de comando) | Correções pontuais ou tarefas únicas rápidas sem precisar criar nenhum arquivo de backlog. |
| `--tasks-file` | `backlog.yaml` | **Você** (manualmente ou via LLM planejador) | Lotes de tarefas customizadas em projetos **sem Spec Kit**, permitindo definir um `acceptance_cmd` específico por tarefa. |

---

## Uso via CLI

### 1. Executar tarefas do GitHub Spec Kit (`--speckit`)
Lê as tarefas pendentes (`- [ ]`) do `tasks.md` da feature ativa. O EvoHarness consulta o script de descoberta do Spec Kit em modo somente leitura e mostra o caminho e a contagem antes da execução.

```powershell
python C:\estudo\ia\EvoHarness\harness.py run `
  --repo C:\Speckit\meu-projeto `
  --speckit `
  --verify "pytest -q"
```

Para escolher outra feature, passe seu caminho explicitamente, por exemplo `--speckit specs\001-feature\tasks.md`.

O EvoHarness lê o checklist oficial e registra aprovações em `.harness/speckit-progress.json`. Ao repetir o comando, ele desconsidera os itens já aprovados para aquela versão do checklist, da especificação e do plano. As pastas `specs/`, `.specs/` e `.specify/` ficam fora dos checkpoints e do rollback. Alterações detectadas nessas pastas após uma chamada ao agente ou ao verificador são restauradas e a tentativa é rejeitada.

Para planejar um lote de até 10 tarefas da feature ativa:

```powershell
evoharness run --speckit --batch-size 10 --plan-only
```

Retire `--plan-only` para executar. O lote considera checkboxes concluídos e dependências declaradas como `T01, T02 → T03` ou `T01...T03 -> T04`. No formato com títulos de tarefa, cada seção `T-...` conta como uma tarefa e seus checkboxes pendentes fazem parte do mesmo objetivo. O lote para na primeira falha definitiva. Mantenha o checklist de origem atualizado para que o lote seguinte ignore tarefas já concluídas.

### 2. Executar uma tarefa única direta (`--task`)
Ideal para correções pontuais ou criação rápida de módulos sem criar arquivos auxiliares:

```powershell
python C:\estudo\ia\EvoHarness\harness.py run `
  --repo C:\Speckit\meu-projeto `
  --task "Criar endpoint GET /health retornando status 200" `
  --context "src/app.py,tests/test_app.py" `
  --verify "pytest tests/test_app.py -q"
```

### 3. Executar um backlog genérico em YAML (`--tasks-file`)
Crie manualmente um arquivo `backlog.yaml` no repositório alvo (ou peça a um agente planejador para gerá-lo) e execute:

```powershell
python C:\estudo\ia\EvoHarness\harness.py run `
  --repo C:\Speckit\meu-projeto `
  --tasks-file backlog.yaml
```

Formato esperado para `backlog.yaml`:

```yaml
tasks:
  - id: T01
    title: Implementar validador de CPF
    objective: Criar função validate_cpf(cpf: str) -> bool em src/validators.py
    context_files:
      - src/validators.py
    acceptance_cmd: pytest tests/test_validators.py -q
    constraints:
      - Não adicionar dependências externas
```

---

## Auditoria e Auto-Evolução (`audit`)

Quando uma tarefa tem aceite explícito (`--verify` ou `acceptance_cmd`), o EvoHarness verifica o código existente antes de chamar o agente. Se a aprovação falhar, a primeira tentativa recebe a saída da verificação. Após timeout do agente, o EvoHarness executa novamente as verificações sobre o trabalho produzido e pode aprovar a tarefa se todos os comandos passarem.

O EvoHarness é agnóstico de tecnologia. O loop executa comandos de aceite e avalia resultados. A descoberta de testes fica nos adaptadores, que reconhecem convenções como um cenário `T-002: ...` em Node.js ou o arquivo `tests/test_t_002.py` em Python. Qualquer tecnologia pode fornecer seu comando nativo via `--verify` ou por um adaptador fino em `tests/acceptance/T-002.py`. Esse adaptador retorna `0` quando o cenário passa, `1` quando a expectativa funcional falha e `2` quando o teste fica impedido de executar.

O leitor de TAP recebe o comando do runner, o prefixo do cenário e o código que o runner usa para uma asserção. A descoberta de Node.js fornece esses argumentos. Outros runners TAP podem usar o mesmo leitor.

Com `--speckit`, um teste existente que falha já serve de ponto de partida. Se o comportamento ainda não tiver cobertura, o agente recebe primeiro uma chamada só para escrever o teste em `tests/`. O EvoHarness verifica se a implementação ficou intacta e se o cenário reproduz a falha antes de pedir o reparo. Em cada tentativa seguinte ele roda o mesmo aceite e passa a falha ao agente em caso de erro. Uma falha de ambiente ou um teste novo que já passa não libera a fase de implementação. `--verify-suite` acrescenta uma suíte de regressão.

Use `--tdd` com `--task` ou `--tasks-file` para ativar a mesma descoberta de aceite e a fase de teste primeiro fora do Spec Kit.

### Contrato e evidência por critério

Um backlog criado para o EvoHarness pode declarar os critérios separadamente. Por exemplo:

```yaml
tasks:
  - id: T001
    objective: Rejeitar a entrada em uma sala lotada.
    preserve: [Permitir entrada em uma sala com vaga.]
    out_of_scope: [Alterar o limite de jogadores.]
    criteria:
      - id: C01
        description: Uma sala lotada responde HTTP 409.
        acceptance_cmd: node --test tests/sala-lotada.test.js
      - id: C02
        description: Uma sala com vaga aceita um novo jogador.
        acceptance_cmd: node --test tests/sala-com-vaga.test.js
```

Em um checklist Markdown do Spec Kit, um critério explícito pode aparecer sob a tarefa como `- Aceite [C01]: Uma sala lotada responde HTTP 409.`. O EvoHarness lê essa linha como descrição e procura um aceite associado a `T001-C01`, por exemplo um cenário Node com título `T001-C01: ...` ou um script `tests/acceptance/T001-C01.py`. Os documentos oficiais continuam sendo fontes de leitura.

Cada critério recebe um resultado no console e no log. O aceite retorna `0` quando o cenário passa, `1` quando a expectativa falha e outro código quando a execução fica inconclusiva. O log conserva a origem do critério, o comando, o código de saída, o tempo e a saída. Se faltar um aceite explícito, a tarefa fica bloqueada. Para uma tarefa sem critérios separados, `--verify` ou o aceite descoberto comprova o objetivo em conjunto. `fast_check` e `--verify-suite` complementam o aceite da tarefa.

O log separa os tempos da validação inicial, do agente e de cada etapa de validação. Uma tarefa aprovada na validação inicial registra zero tentativas do agente.

Cada rodada concluída atualiza `.harness/run_log.json`. O EvoHarness guarda por padrão até 20 rodadas em `.harness/runs/` e remove os arquivos de histórico mais antigos ao concluir uma nova rodada. Use `keep_runs` em `.harness/config.yaml` ou `run --keep-runs N` para ajustar o limite. Com `0`, fica apenas o log mais recente e o EvoHarness dispensa a criação de `runs/` em projetos novos. Para auditar uma rodada arquivada, use `audit --run-log .harness/runs/<run_id>.json`.

### Limpeza de `.harness/`

```powershell
evoharness clean
evoharness clean --apply
evoharness clean --keep-runs 0 --apply
```

O primeiro comando mostra a prévia. Com `--apply`, o EvoHarness remove o histórico que excede o limite e seus arquivos temporários órfãos com pelo menos 24 horas. A limpeza preserva a configuração, o progresso do Spec Kit, o último log, o relatório de auditoria e quaisquer arquivos ou pastas que não reconheça como seus. Use `--repo` para apontar para outro projeto.

### Versão do EvoHarness no projeto

`init` e `run` registram a versão em `.harness/version.json`. Antes de executar tarefas, o EvoHarness compara o conteúdo das skills instaladas com a versão distribuída. Atualiza uma skill se ela ainda corresponde ao conteúdo registrado na instalação anterior. Isso também funciona em builds locais que mantêm o mesmo número de versão. Skills editadas localmente ou antigas cuja origem não pôde ser confirmada são preservadas, assim como `config.yaml`, o progresso e os logs.

A telemetria classifica falhas em categorias determinísticas:
- `MISSING_CONTEXT_OR_DEPENDENCY`
- `SYNTAX_OR_BUILD_ERROR`
- `TIMEOUT_EXCEEDED`
- `TEST_ASSERTION_FAILURE`
- `RECOVERED_AFTER_RETRY`

Para gerar recomendações acionáveis em `<repo>/.harness/improvements.md`:

```powershell
# Modo offline heurístico (instantâneo, sem uso de tokens)
python C:\estudo\ia\EvoHarness\harness.py audit --repo C:\Speckit\meu-projeto

# Modo assistido por LLM (análise profunda dos diffs e logs)
python C:\estudo\ia\EvoHarness\harness.py audit `
  --repo C:\Speckit\meu-projeto `
  --agent-cmd 'opencode run --standalone < "{prompt_file}"'
```

---

## Executar a Suíte de Testes do EvoHarness

```powershell
pytest -v
```
