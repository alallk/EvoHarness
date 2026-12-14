import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';

export type Mode = 'cli' | 'skill';
export type Scope = 'global' | 'local';
export type Language = 'pt-BR' | 'en';

export interface AppState {
  language: Language;
  backupLimit: number | null;
  historyDays: number | null;
  projectCount: number;
  retentionWarning: boolean;
  futureSchema: boolean;
  cliPath: string | null;
  settingsRevision: string | null;
  initialAction: 'onboarding' | 'projects' | 'recover';
}

export interface Project {
  id: string;
  name: string;
  path: string;
  mode: Mode;
  scope: Scope;
}

export interface PathValidation {
  path: string;
  verifiedRepository: boolean;
}

type InvocationFailure = 'spawn' | 'process' | 'timeout' | 'output' | 'initialization_incomplete';

export type CliInspection = {
  installation: { platform: string; manualCommand: string; automaticMethods: string[] };
} & (
  | { kind: 'absent' | 'incompatible' }
  | { kind: 'invocation_error'; detail: InvocationFailure }
  | { kind: 'usable'; detail: { version: string; capabilities?: string[] } }
);

export type SkillActivity =
  | { kind: 'unavailable' }
  | { kind: 'active'; runId: string }
  | { kind: 'historical'; runId: string; state: 'completed' | 'failed' | 'interrupted' };

export interface PublicError {
  code: string;
  messageKey: string;
  field?: 'name' | 'path';
  retryable: boolean;
}

export interface ExecutionPreparation {
  preparationId: string;
  projectId: string;
  summary: {
    name: string;
    displayLabel: string;
    effectiveValue: string;
    origin: 'explicit' | 'local_profile' | 'global_profile' | 'default';
    forwarded: boolean;
    active: boolean;
    inactiveReason: string | null;
  }[];
  forwardedSummary: { name: string; flag: string; value: string }[];
  preview: string;
  warnings: { code: string; messageKey: string; detail: string | null }[];
  blockReason: (Omit<PublicError, 'field'> & { field?: string }) | null;
}

export interface ExecutionOverrides {
  timeout?: number;
  extendTimeout?: number;
  autoCalibration?: boolean;
  taskDelay?: number;
}

export type TaskSource =
  | { kind: 'task' | 'tasks_file'; value: string }
  | { kind: 'speckit' };

export function errorKey(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'messageKey' in error
      && typeof error.messageKey === 'string' && /^error\.[a-z_]+$/.test(error.messageKey)) {
    return error.messageKey;
  }
  return 'error.storage_unavailable';
}

const eventKinds = ['settings', 'project', 'profile', 'recovery', 'removal'] as const;

interface StateEvent {
  kind: typeof eventKinds[number];
  projectId?: string;
  revision: string;
}

function isStateEvent(value: unknown): value is StateEvent {
  if (typeof value !== 'object' || value === null) return false;
  const event = value as Record<string, unknown>;
  return Object.keys(event).every((key) => key === 'kind' || key === 'projectId' || key === 'revision')
    && eventKinds.some((kind) => kind === event.kind)
    && typeof event.revision === 'string' && /^[a-f0-9]{32}$/.test(event.revision)
    && (event.projectId === undefined
      || (typeof event.projectId === 'string' && /^[a-f0-9]{32}$/.test(event.projectId)));
}

export interface ExecutionStatus {
  projectId: string;
  runId: string | null;
  state: 'active' | 'completed' | 'failed' | 'interrupted' | 'unavailable';
  evidenceSource: string;
  currentTask: { taskId: string; taskTitle: string; state: string } | null;
  currentPhase: string | null;
  attempts: { attempt: number; passed: boolean; phase: string | null; stageFailed: string | null }[] | null;
  results: { taskId: string; status: string }[] | null;
}

export type ExitChoice = 'leave_running' | 'stop_and_wait' | 'cancel';
export interface ReconcileResult {
  classification: 'active_verifiable' | 'terminal_verifiable' | 'inconclusive';
  status: ExecutionStatus | null;
  details: string | null;
}

type ExitDecision = 'choice_pending' | 'exiting' | 'cancelled' | 'unverified' | 'leave_running_failed';

export const desktop = {
  checkExecutionOnReopen: () => invoke<ReconcileResult>('check_execution_on_reopen'),
  onExecutionReconciliation: (update: (result: ReconcileResult) => void) =>
    listen<ReconcileResult>('desktop://execution-reconciliation', ({ payload }) => update(payload)),
  requestExit: () => invoke<ExitDecision>('request_exit'),
  confirmExit: (choice: ExitChoice) => invoke<ExitDecision>('confirm_exit', { choice }),
  onExitChoice: (open: () => void) => listen('desktop://exit-choice', open),
  onTrayState: (update: (state: { windowVisible: boolean; activeExecution: boolean | null }) => void) =>
    listen<{ windowVisible: boolean; activeExecution: boolean | null }>('desktop://tray-state', ({ payload }) => update(payload)),
  getActiveExecution: () => invoke<ExecutionStatus | null>('get_active_execution'),
  getExecutionStatus: (projectId: string) => invoke<ExecutionStatus>('get_execution_status', { projectId }),
  listExecutionHistory: (projectId: string) => invoke<ExecutionStatus[]>('list_execution_history', { projectId }),
  stopExecution: (projectId: string) => invoke<{
    verified: boolean;
    outcome: 'TaskInterrupted' | 'PauseInterrupted' | 'Unverified';
    details: string | null;
  }>('stop_execution', { projectId }),
  resumeExecution: (projectId: string) => invoke<{ verified: boolean }>('resume_execution', { projectId }),
  prepareExecution: (projectId: string, overrides?: ExecutionOverrides, taskSource?: TaskSource) =>
    invoke<ExecutionPreparation>('prepare_execution', { projectId, overrides, taskSource }),
  startExecution: (projectId: string, preparationId: string) =>
    invoke<{ runId: string; pid: number }>('start_execution', { projectId, preparationId }),
  getAppState: () => invoke<AppState>('get_app_state'),
  validateProjectPath: (path: string, projectId?: string) => invoke<PathValidation>('validate_project_path', {
    input: projectId ? { path, purpose: 'move', projectId } : { path, purpose: 'register' },
  }),
  inspectCli: (path?: string, searchPath = false) => invoke<CliInspection>('inspect_cli', { path, searchPath }),
  installCli: (methodId: string) => invoke<CliInspection>('install_cli', { methodId }),
  configureAgents: (projectId: string, language: string, options: AgentOptions = {}) =>
    invoke<AgentForm>('configure_agents', { projectId, language, apply: false, check: false, ...options }),
  inspectSkill: (projectId: string) => invoke<{ guidePresent: boolean; activity: SkillActivity }>('inspect_skill', { projectId }),
  registerProject: (input: { name: string; path: string; mode: Mode }) => invoke<Project>('register_project', { input }),
  listProjects: () => invoke<CatalogEntry[]>('list_projects'),
  updateProject: (projectId: string, change: { kind: 'path'; path: string } | { kind: 'mode'; mode: Mode }, expectedRevision: string) =>
    invoke<ProjectSummary>('update_project', { projectId, change, expectedRevision }),
  getProfile: (scope: ProfileScope) => invoke<ProfileView>('get_profile', { scope }),
  saveProfile: (scope: ProfileScope, expectedRevision: string | null, changes: ProfileChanges) =>
    invoke<ProfileView>('save_profile', { scope, expectedRevision, changes }),
  setProfileScope: (projectId: string, scope: Scope, expectedRevision: string) =>
    invoke<{ scope: Scope; revision: string; profile: ProfileView }>('set_profile_scope', { projectId, scope, expectedRevision }),
  saveSettings: (input: SettingsInput) => invoke<SettingsInput>('save_settings', { input }),
  listRecoveryIssues: () => invoke<Issue[]>('list_recovery_issues'),
  listRecoveryOptions: (issueId: string) => invoke<Backup[]>('list_recovery_options', { issueId }),
  previewRestore: (issueId: string, backupId: string) => invoke<Proposal>('preview_restore', { issueId, backupId }),
  previewProjectRemoval: (projectId: string) => invoke<RemovalPreview>('preview_project_removal', { projectId }),
  resumeProjectRemoval: (projectId: string) => invoke<RemovalOutcome>('resume_project_removal', { projectId }),
  previewProfileImport: (path: string, scope: ProfileScope) => invoke<ImportPreview>('preview_profile_import', { path, scope }),
  previewProfileExport: (path: string, scope: ProfileScope, includeSecrets: boolean) =>
    invoke<ExportPreview>('preview_profile_export', { path, scope, includeSecrets }),
  confirmOperation: (proposalId: string) => invoke<OperationOutcome>('confirm_operation', { proposalId }),
  cancelOperation: (proposalId: string) => invoke<void>('cancel_operation', { proposalId }),
  onStateChanged: (refresh: () => void) => listen<unknown>('desktop://state-changed', ({ payload }) => {
    if (isStateEvent(payload)) refresh();
  }),
};
export interface SettingsInput {
  language: Language;
  backupLimit: number | null;
  historyDays: number | null;
  cliPath: string | null;
  revision: string | null;
}

export type ProfileScope = { kind: 'global' } | { kind: 'project'; projectId: string };
export type OptionValue = boolean | number | string | null | OptionValue[] | { [key: string]: OptionValue };
export interface ProfileOption { value: OptionValue; active: boolean }
export type SecretChange = { action: 'keep' | 'clear' } | { action: 'replace'; value: string };
export interface ProfileChanges {
  options?: Record<string, ProfileOption | null>;
  secrets?: Record<string, SecretChange>;
}
export interface ProfileView {
  scope: Scope;
  options: Record<string, ProfileOption>;
  secrets: Record<string, boolean>;
  revision: string | null;
}
export interface ProjectSummary extends Project {
  status: 'registered';
  revision: string;
  accessible: boolean;
  activity: SkillActivity;
}
export type CatalogEntry = ProjectSummary | { status: 'removal_pending' | 'unavailable'; id: string };

export interface Issue { id: string; kind: string; projectId: string | null }
export interface Backup { id: string; dateUtc: string; kind: string }
export interface Proposal { proposalId: string }
export interface ImportPreview extends Proposal {
  changedOptions: string[];
  changedSecrets: string[];
  inactiveOptions: string[];
  replacesProfile: boolean;
}
export interface ExportPreview extends Proposal {
  version: number;
  includesSecrets: boolean;
  replacesFile: boolean;
  destination: string;
}
export interface RemovalPreview extends Proposal { name: string; categories: string[] }
export interface RemovalOutcome { complete: boolean; pending: string[] }
export type OperationOutcome = { kind: 'import' | 'export' | 'restore' } | ({ kind: 'removal' } & RemovalOutcome);

export interface AgentOptions {
  answers?: Record<string,string>;
  revision?: string;
  apply?: boolean;
  check?: boolean;
}
export interface AgentQuestion {
  id: string; title: string; help: string; current: string | null; default: string;
  options: Record<string,string>; when: Record<string,string>;
}
export interface AgentForm {
  contract_version: number;
  revision: string;
  questions: AgentQuestion[];
  plan?: {
    repo: string; backup?: string; phases: Record<string,{command:string}>;
    files: {path:string; action:string; fields:Record<string,{before:string;after:string}>}[];
    permissions: Record<string,string>;
    verify_suite?: string; detected_suite?:string; warning?:string;
  };
  last_refusals?: {task:string;phase:string;attempt:number;profile:string|null;action:string;path:string|null;
    rule:{action:string;resource:string;effect:string}|null;guidance:string;count?:number}[];
  phases?: Record<string,{profile?:string;path?:string;issues:string[];rules?:{action:string;resource:string;effect:string;guidance:string}[]}>;
}
