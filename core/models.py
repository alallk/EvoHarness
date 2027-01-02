"""
<summary>
Modelos de dados canônicos do núcleo do EvoHarness.
Define estruturas imutáveis/mutáveis de tarefas, configuração de execução,
registros de tentativas e resultados consolidados para telemetria.
</summary>
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceReference:
    path: str
    location: str = ""
    line: int | None = None
    excerpt: str = ""


@dataclass(frozen=True)
class AcceptanceCriterion:
    id: str
    description: str
    acceptance_cmd: str = ""
    origin: SourceReference | None = None
    required: bool = True
    human_review: bool = False
    interface: str = ""
    observable: str = ""


@dataclass(frozen=True)
class CriterionEvidence:
    criterion_id: str
    status: str
    command: str = ""
    exit_code: int | None = None
    output: str = ""
    duration_sec: float = 0.0
    failed_cases: list[str] = field(default_factory=list)
    failure_sites: list[str] = field(default_factory=list)


@dataclass
class Task:
    """
    <summary>
    Representa uma unidade atômica de trabalho a ser executada pelo agente.
    Desacopla o motor de execução da fonte original (CLI, YAML ou Spec Kit).
    </summary>
    <param name="id">Identificador único da tarefa (ex: T01).</param>
    <param name="title">Título resumido da tarefa para logs e commits.</param>
    <param name="objective">Descrição detalhada do que deve ser implementado ou corrigido.</param>
    <param name="context_files">Caminhos relativos dos arquivos essenciais para o contexto inicial.</param>
    <param name="acceptance_cmd">Comando shell determinístico que valida a conclusão da tarefa.</param>
    <param name="constraints">Lista de restrições técnicas específicas desta tarefa.</param>
    """

    id: str
    title: str
    objective: str
    context_files: list[str] = field(default_factory=list)
    acceptance_cmd: str = ""
    constraints: list[str] = field(default_factory=list)
    auto_acceptance: bool = False
    protected_files: list[str] = field(default_factory=list)
    origin: SourceReference | None = None
    criteria: list[AcceptanceCriterion] = field(default_factory=list)
    preserve: list[str] = field(default_factory=list)
    out_of_scope: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    allowed_paths: list[str] = field(default_factory=list)
    source_format: str = ""
    original_text: str = ""
    document_references: list[str] = field(default_factory=list)

    def acceptance_criteria(self) -> list[AcceptanceCriterion]:
        if self.criteria and (any(criterion.required for criterion in self.criteria) or self.acceptance_cmd):
            return self.criteria
        return [AcceptanceCriterion("objetivo", self.objective, self.acceptance_cmd, self.origin), *self.criteria]


@dataclass
class RunConfig:
    """
    <summary>
    Configuração operacional da execução do orquestrador em um repositório alvo.
    </summary>
    <param name="agent_cmd">Template de comando CLI para invocar o agente (deve conter {prompt}).</param>
    <param name="fast_check">Comando rápido de verificação sintática/compilação após cada tentativa.</param>
    <param name="verify_suite">Suíte de testes padrão caso a tarefa não defina acceptance_cmd próprio.</param>
    <param name="rules_files">Arquivos de convenção/constituição injetados em todas as tarefas.</param>
    <param name="max_retries">Número máximo de tentativas por rodada, incluindo a inicial.</param>
    <param name="max_restarts">Número máximo de recomeços por tarefa após rollback.</param>
    <param name="max_log_lines">Limite de linhas mantidas ao sanitizar saídas de erro.</param>
    <param name="max_context_chars">Orçamento máximo de caracteres permitidos no prompt montado.</param>
    <param name="timeout_sec">Tempo limite em segundos para comandos shell e execução do agente.</param>
    <param name="validation_timeout_sec">Limite independente por verificação. Ausente, herda timeout_sec.</param>
    <param name="auto_commit">Indica se deve criar checkpoint Git automaticamente ao passar.</param>
    <param name="rollback_on_fail">Indica se deve reverter alterações não commitadas após falha total.</param>
    """

    agent_cmd: str = ""
    test_agent_cmd: str = ""
    planning_agent_cmd: str = ""
    fast_check: str = ""
    verify_suite: str = ""
    rules_files: list[str] = field(default_factory=list)
    max_retries: int = 9
    max_log_lines: int = 60
    max_context_chars: int = 32000
    timeout_sec: int = 180
    validation_timeout_sec: int | None = None
    auto_commit: bool = True
    rollback_on_fail: bool = True
    max_restarts: int = 3
    keep_runs: int = 20
    isolated: bool = False
    max_changed_files: int = 20
    max_changed_lines: int = 1000
    max_subdivisions: int = 2
    allowed_commands: list[str] = field(default_factory=list)
    execution_profile: str = "host"
    sandbox_launcher: str = ""
    agent_restart: bool = False
    max_agent_restarts: int = 1
    max_internal_tasks: int = 3
    max_envelope_text_chars: int = 500
    progressive_recovery: bool = False
    related_context: bool = False
    prompt_format: str = "standard"
    reuse_candidate: bool = True
    decompose: bool = False
    investigate_acceptance: bool = False
    agent_language: dict[str, str] = field(default_factory=dict)
    auto_calibration: bool = False
    explicit_timeout: bool = False
    calibration: dict = field(default_factory=dict)
    task_delay_sec: int = 0
    active_limit_sec: int | None = None
    slice_context: bool = False
    skill_policy: dict = field(default_factory=dict)


@dataclass
class AttemptRecord:
    """
    <summary>
    Registra o resultado individual de uma tentativa de execução de tarefa.
    </summary>
    <param name="attempt">Número sequencial da tentativa (base 1).</param>
    <param name="passed">Indica se a tentativa passou em todas as etapas de verificação.</param>
    <param name="stage_failed">Etapa onde ocorreu a falha (agent, fast_check, acceptance, verify_suite).</param>
    <param name="error_output">Saída de erro sanitizada capturada na falha.</param>
    <param name="duration_sec">Duração total da tentativa em segundos.</param>
    <param name="diff">Patch Git gerado durante a tentativa.</param>
    """

    attempt: int
    passed: bool
    stage_failed: str = ""
    error_output: str = ""
    duration_sec: float = 0.0
    diff: str = ""
    restart: int = 0
    agent_profile: str | None = None
    configured_model: str | None = None
    tokens: int | None = None
    cost: float | None = None
    reported_model: str = ""
    agent_duration_sec: float = 0.0
    context_chars: int | None = None
    context_mode: str | None = None
    validation_durations_sec: dict[str, float] = field(default_factory=dict)
    agent_exit_code: int | None = None
    phase: str = "implementation"
    criteria_results: list[CriterionEvidence] = field(default_factory=list)
    applied_rules: list[str] = field(default_factory=list)
    learning_signals: list[str] = field(default_factory=list)
    started_utc: str | None = None
    ended_utc: str | None = None
    elapsed_sec: float | None = None
    timestamp_utc: str = ""
    tree: str = ""
    agent_called: bool = True
    validated_without_envelope: bool = False
    existing_behavior: bool = False
    phase_attempt: int = 0
    phase_limit: int = 0
    failure_occurrence: int = 0
    suite_origin: str = ''
    weak_controls: list[dict[str, str]] = field(default_factory=list)
    acceptance_review: bool = False
    permission_denials: int = 0
    tool_activity: dict = field(default_factory=dict)
    permission_events: list[dict] = field(default_factory=list)
    task_id: str = ""
    internal_task: dict[str, str] | None = None
    decomposition: dict | None = None
    investigation: dict | None = None
    investigation_context: list[dict] | None = None
    acceptance_context: list[dict] | None = None
    diff_limit: dict[str, int] | None = None
    red_check_outcome: str | None = None
    planning_rejection: dict | None = None
    retry_memory: dict | None = None
    restored_tree: str = ""
    recovery_reason: str = ""
    reconciled_paths: list[str] = field(default_factory=list)


@dataclass
class TaskResult:
    """
    <summary>
    Consolida o histórico de tentativas e o diagnóstico final de uma tarefa.
    </summary>
    <param name="task_id">Identificador da tarefa executada.</param>
    <param name="title">Título da tarefa executada.</param>
    <param name="status">Estado final (PASSED, FAILED, BLOCKED, SKIPPED, PARTIAL, INTERRUPTED).</param>
    <param name="attempts">Lista ordenada das tentativas realizadas.</param>
    <param name="diagnosis">Classificação automática da causa de atrito ou falha.</param>
    """

    task_id: str
    title: str
    status: str
    attempts: list[AttemptRecord] = field(default_factory=list)
    diagnosis: str = ""
    restarts: int = 0
    reused_from: str = ""
    preflight_durations_sec: dict[str, float] = field(default_factory=dict)
    acceptance_cmd: str = ""
    contract: Task | None = None
    preflight_criteria_results: list[CriterionEvidence] = field(default_factory=list)
    criteria_results: list[CriterionEvidence] = field(default_factory=list)
