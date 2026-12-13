# Contrato Tauri IPC · Entrega 002

Reutilizar os padrões da entrega 001: comandos `invoke` assíncronos, eventos para
avisos de mudança, DTOs Rust com Serde, tipos TypeScript gerados, `camelCase` no
JSON IPC, `snake_case` no YAML. O frontend não recebe acesso genérico a shell ou
sistema de arquivos.

## Novos comandos

| Comando | Entrada | Saída |
| --- | --- | --- |
| `prepare_execution` | ID do projeto, parâmetros explícitos opcionais (timeout, extend_timeout, auto_calibration, task_delay) | `ExecutionPreparation` com resumo em camadas (ver abaixo) |
| `start_execution` | ID do projeto, ID da preparação confirmada | `ExecutionStarted` com run_id e PID |
| `stop_execution` | ID do projeto | `StopResult` (verificável ou não, com detalhes) |
| `resume_execution` | ID do projeto | `ResumeResult` (delegado ao EvoHarness) |
| `get_execution_status` | ID do projeto | `ExecutionStatus` com evidência verificável ou indisponível |
| `get_active_execution` | Sem entrada | Execução ativa global ou ausência |
| `list_execution_history` | ID do projeto, limite opcional | Lista de resultados terminais verificados |
| `tray_state` | Sem entrada | Estado da bandeja (janela visível, execução ativa) |
| `hide_to_tray` | Sem entrada | Janela oculta, app na bandeja |
| `request_exit` | Sem entrada | `ExitDecision` — se houver execução ativa, retorna escolha pendente |
| `confirm_exit` | Escolha: `leave_running` \| `stop_and_wait` \| `cancel` | Resultado da saída ou estado não verificado |
| `check_execution_on_reopen` | Sem entrada | `ReconcileResult` — classificação da execução anterior |

## DTOs de preparação

```rust
/// Saída de prepare_execution
struct ExecutionPreparation {
    preparation_id: String,        // ID opaco para confirmação
    project_id: String,
    summary: Vec<OptionSummary>,   // camada 1: todas as opções
    forwarded_summary: Vec<ForwardedOption>,  // camada 2: apenas ativas compatíveis
    preview: String,               // camada 3: comando completo com segredos ocultos
    warnings: Vec<Warning>,        // avisos (calibração suspensa, opções inativas, etc.)
    block_reason: Option<Error>,   // presente se o início está bloqueado
}

/// Opção no resumo completo
struct OptionSummary {
    name: String,
    display_label: String,         // rótulo traduzido
    effective_value: String,       // valor resolvido (segredos ocultos)
    origin: OptionOrigin,          // explicit | local_profile | global_profile | default
    forwarded: bool,               // será encaminhado à invocação?
    active: bool,                  // compatível e ativo?
    inactive_reason: Option<String>,  // motivo da inatividade, se aplicável
}

/// Opção no resumo encaminhado
struct ForwardedOption {
    name: String,
    flag: String,                  // flag da CLI (ex: --timeout)
    value: String,                 // valor (segredos ocultos)
}

/// Aviso na preparação
struct Warning {
    code: String,                  // ex: "calibration_suspended", "option_inactive"
    message_key: String,           // chave de tradução
    detail: Option<String>,
}
```

## DTOs de execução

```rust
/// Estado da execução (fonte: evidência verificável)
struct ExecutionStatus {
    project_id: String,
    run_id: Option<String>,
    state: ExecutionState,         // active | completed | failed | interrupted | unavailable
    current_task: Option<TaskEvidence>,   // indisponível se sem evidência
    current_phase: Option<String>,        // fase atual (ex: "agent", "validation", "pause")
    attempts: Option<Vec<AttemptEvidence>>,
    results: Option<Vec<ResultEvidence>>,
    evidence_source: String,       // ex: "process", "run_log", "exit_code"
}

enum ExecutionState {
    Active,
    Completed,
    Failed,
    Interrupted,
    Unavailable,  // sem evidência suficiente
}

struct TaskEvidence {
    task_id: String,
    task_title: String,
    state: String,                 // "pending", "running", "approved", "rejected", "INTERRUPTED"
}

/// Resultado da parada
struct StopResult {
    verified: bool,
    outcome: StopOutcome,
    details: Option<String>,       // informações disponíveis (sanitizadas)
}

enum StopOutcome {
    /// Chamada ativa: tarefa INTERRUPTED, código 130
    TaskInterrupted,
    /// Pausa entre tarefas: lote interrompido, sem nova tarefa
    PauseInterrupted,
    /// Não verificado
    Unverified,
}

/// Resultado da reconciliação
struct ReconcileResult {
    classification: ReconcileClassification,
    status: Option<ExecutionStatus>,
    details: Option<String>,
}

enum ReconcileClassification {
    ActiveVerifiable,    // B22
    TerminalVerifiable,  // B23
    Inconclusive,        // B24
}
```

## Eventos

| Evento | Payload | Disparo |
| --- | --- | --- |
| `desktop://execution-state` | `{ projectId, runId?, state }` | Mudança de estado detectada (polling do processo ou artefatos) |
| `desktop://execution-progress` | `{ projectId, runId, task?, phase? }` | Avanço de tarefa ou fase |
| `desktop://tray-state` | `{ windowVisible, activeExecution }` | Mudança de visibilidade da janela ou da execução |

## Regras

- `prepare_execution` é somente leitura: não grava nada no perfil nem no YAML.
- `start_execution` requer `preparation_id` válido e não expirado. O ID é vinculado
  ao projeto, aos parâmetros resolvidos e à revisão do perfil.
- `stop_execution` envia SIGINT à árvore de processos e aguarda o resultado.
  O tempo máximo de espera é configurável (padrão: 30s). Excedido o tempo, o
  resultado é `Unverified`.
- `confirm_exit` com `stop_and_wait` executa `stop_execution` internamente e só
  encerra após o resultado verificável. Se não verificado, retorna o estado não
  verificado e a escolha permanece aberta.
- Segredos nunca saem em DTOs de saída, eventos ou erros. A prévia usa marcador
  `<segredo>` no lugar do valor.
- Erros seguem o formato da entrega 001: `{ code, messageKey, field?, retryable }`.
