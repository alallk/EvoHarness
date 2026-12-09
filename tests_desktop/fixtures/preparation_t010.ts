import { desktop, type ExecutionPreparation } from '../../apps/desktop/src/ipc/client';

type Expected = {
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
  blockReason: { code: string; messageKey: string; field?: string; retryable: boolean } | null;
};

declare const fromBackend: ExecutionPreparation;
const contract: Expected = fromBackend;
const clientDto: ExecutionPreparation = contract;

const withDefaults: Promise<ExecutionPreparation> = desktop.prepareExecution(clientDto.projectId);
const withOverrides: Promise<ExecutionPreparation> = desktop.prepareExecution(clientDto.projectId, {
  timeout: 90,
  extendTimeout: 180,
  autoCalibration: false,
  taskDelay: 0,
});

// @ts-expect-error Numeric timeouts cannot be sent as strings.
desktop.prepareExecution(clientDto.projectId, { timeout: '90' });
