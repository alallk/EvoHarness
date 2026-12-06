import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';

export type ResumeKind = 'recover' | 'checkpoint' | 'no_state' | 'corrupted' | 'ready_to_resume';

export interface ResumeRecover {
  kind: 'recover',
  project_id: string,
  run_id: string,
  cli_pid: number | null,
  cli_started_at: string | null,
  started_at: string,
}

export interface ResumeCheckpoint {
  kind: 'checkpoint',
  project_id: string,
  run_id: string,
  lock_pid: number,
  started_at: string,
}

export interface ResumeNoStateFound {
  kind: 'no_state',
}

export interface ResumeCorrupted {
  kind: 'corrupted',
  reason: string,
}

export type ResumeDetail = ResumeRecover | ResumeCheckpoint | ResumeNoStateFound | ResumeCorrupted;

export interface ResumeOptions {
  kind: ResumeKind,
  detail: ResumeDetail,
}

export interface ExecutionHistoryItem {
  run_id: string,
  status: 'active' | 'completed' | 'failed' | 'interrupted' | 'unknown',
  started_at: string | null,
  finished_at: string | null,
  exit_code: number | null,
}

export interface ExecutionHistory {
  items: ExecutionHistoryItem[],
}

export type ResumeAction = 'resume' | 'discard' | 'cancel';

export interface ResumeActionResult {
  success: boolean,
  message: string,
}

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
  | { kind: 'usable'; detail: { version: string } }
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

export const desktop = {
  prepareExecution: (projectId: string, overrides?: ExecutionOverrides, taskSource?: TaskSource) =>
    invoke<ExecutionPreparation>('prepare_execution', { projectId, overrides, taskSource }),
  getAppState: () => invoke<AppState>('get_app_state'),
  listExecutionHistory: (detail: ResumeDetail) => invoke<{ items: ExecutionHistoryItem[] }>('list_execution_history', { detail }),
  validateProjectPath: (path: string, projectId?: string) => invoke<PathValidation>('validate_project_path', {
    input: projectId ? { path, purpose: 'move', projectId } : { path, purpose: 'register' },
  }),
  inspectCli: (path?: string, searchPath = false) => invoke<CliInspection>('inspect_cli', { path, searchPath }),
  installCli: (methodId: string) => invoke<CliInspection>('install_cli', { methodId }),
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
  getReconcileState: (projectId: string) => invoke<{ state?: ResumeOptions }>('get_reconcile_state', { projectId }),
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
