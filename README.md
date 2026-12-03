# EvoHarness

Orquestrador agnóstico, determinístico e auto-evolutivo para engenharia de software assistida por agentes CLI locais ou remotos (OpenCode, Claude Code, Codex, Ollama, etc.).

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

O log separa os tempos da validação inicial, do agente e de cada etapa de validação. Uma tarefa aprovada na validação inicial registra zero tentativas do agente.

Cada execução grava telemetria detalhada em `<repo>/.harness/run_log.json`, classificando falhas em categorias determinísticas:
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
