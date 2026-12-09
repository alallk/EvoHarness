import { strict as assert } from 'node:assert';
import type { ExecutionPreparation, ProjectSummary, AppState } from '../../apps/desktop/src/ipc/client';

const project: ProjectSummary = {
  id: 'a'.repeat(32), revision: 'b'.repeat(32), name: 'Projeto T011', path: '/workspace/t011',
  mode: 'cli', scope: 'global', status: 'registered', accessible: true,
  activity: { kind: 'unavailable' },
};
const app: AppState = {
  language: 'pt-BR', backupLimit: null, historyDays: null, projectCount: 1,
  retentionWarning: false, futureSchema: false, cliPath: null,
  settingsRevision: null, initialAction: 'projects',
};
const preview = 'evoharness run --tasks-file backlog.yaml --timeout 0 --task-delay 9 --agent-cmd [OCULTO]';
const preparation: ExecutionPreparation = {
  preparationId: 'c'.repeat(32),
  projectId: project.id,
  summary: [
    { name: 'timeout_sec', displayLabel: 'Tempo limite', effectiveValue: '0',
      origin: 'explicit', active: true, forwarded: true, inactiveReason: null },
    { name: 'extend_timeout_sec', displayLabel: 'Estendimento do tempo limite',
      effectiveValue: 'Padrão da CLI', origin: 'default', active: false,
      forwarded: false, inactiveReason: 'cli_default' },
    { name: 'task_delay_sec', displayLabel: 'Pausa entre tarefas', effectiveValue: '9',
      origin: 'global_profile', active: true, forwarded: true, inactiveReason: null },
    { name: 'auto_calibration', displayLabel: 'Calibração automática', effectiveValue: 'true',
      origin: 'global_profile', active: false, forwarded: false, inactiveReason: 'calibration_suspended' },
  ],
  forwardedSummary: [
    { name: 'timeout_sec', flag: '--timeout', value: '0' },
    { name: 'task_delay_sec', flag: '--task-delay', value: '9' },
  ],
  preview,
  warnings: [
    { code: 'calibration_suspended', messageKey: 'execution.calibration_suspended', detail: null },
    { code: 'task_delay_between_tasks', messageKey: 'execution.task_delay_between_tasks', detail: null },
  ],
  blockReason: null,
};

// Simula apenas a fronteira IPC. O fluxo começa no projeto aberto pelo App.
async function openProject(result: ExecutionPreparation, current = project) {
  assert.ok(process.env.T011_APP_URL);
  await browser.url(process.env.T011_APP_URL);
  await $('button=Projetos').waitForDisplayed();
  await browser.execute((app, current, result) => {
    const host = window as unknown as {
      __TAURI_INTERNALS__: {
        invoke: (command: string, args?: Record<string, unknown>) => Promise<unknown>;
      };
      preparationCalls: Array<{ command: string; args?: Record<string, unknown> }>;
    };
    host.preparationCalls = [];
    host.__TAURI_INTERNALS__ = { invoke: async (command, args) => {
      host.preparationCalls.push({ command, args });
      switch (command) {
        case 'get_app_state': return app;
        case 'list_projects': return [current];
        case 'get_profile': return {
          scope: current.scope, revision: current.revision, secrets: { agent_cmd: true },
          options: Object.fromEntries(result.summary
            .filter(({ origin }) => origin === 'global_profile' || origin === 'local_profile')
            .map(({ name, effectiveValue, active }) => [
              name, { value: JSON.parse(effectiveValue), active },
            ])),
        };
        case 'inspect_cli': return {
          kind: result.blockReason?.code === 'cli_unusable' ? 'absent' : 'usable',
          detail: { version: '0.4.0' },
          installation: { platform: 'windows', manualCommand: '', automaticMethods: [] },
        };
        case 'prepare_execution': return result;
        case 'start_execution': throw new Error('A fixture não inicia processos');
        default: throw new Error(`IPC sem fixture: ${command}`);
      }
    } };
  }, app, current, result);
  await $('button=Projetos').click();
  await $('button=Abrir').click();
  await $('h2=Projeto T011').waitForDisplayed();
}

async function buttonMatching(label: RegExp) {
  for (const button of await $$('button')) {
    if (await button.isDisplayed() && label.test(await button.getText())) return button;
  }
  return undefined;
}

async function review() {
  const prepare = /preparar(?: a)? execução|revisar(?: a)? execução/i;
  const previewButton = /(?:gerar|revisar|visualizar)(?: a)? prévia|visualizar comando/i;
  const open = await buttonMatching(prepare);
  if (open) await open.click();
  const generate = await buttonMatching(previewButton);
  if (generate) await generate.click();
  await browser.waitUntil(
    async () => (await calls()).some(({ command, args }) =>
      command === 'prepare_execution' && args?.projectId === project.id),
    { timeout: 5000, timeoutMsg: 'O projeto CLI deve permitir revisar a preparação via prepare_execution' },
  );
}

async function calls() {
  return browser.execute(() => (window as unknown as {
    preparationCalls: Array<{ command: string; args?: Record<string, unknown> }>;
  }).preparationCalls);
}

async function pageContains(pattern: RegExp, criterion: string) {
  await browser.waitUntil(async () => pattern.test(await $('body').getText()), {
    timeout: 5000, timeoutMsg: criterion,
  });
}

async function assertNoStart() {
  assert.ok(!(await calls()).some(({ command }) => command === 'start_execution'));
}

describe('T011 e a preparação da execução', () => {
  it('B01/B03/B04/B08/B09/B10 apresenta a preparação, explica efeitos e pede confirmação', async () => {
    await openProject(preparation);
    await review();
    await pageContains(/perfil global/i, 'B01: identificar o escopo global');
    await pageContains(/origem/i, 'B03: mostrar a origem do valor');
    await pageContains(/explícit/i, 'B03: identificar a origem explícita');
    await pageContains(/padrão da CLI/i, 'B03: identificar o padrão da CLI');
    await pageContains(/--extend-timeout/, 'B04: explicar a flag de estendimento');
    await pageContains(/calibração automática[\s\S]*suspens|suspens[\s\S]*calibração automática/i,
      'B09: timeout explícito de zero suspende a calibração');
    await pageContains(/(?:antes da próxima|entre tarefas concluídas)/i, 'B10: explicar quando o lote pausa');
    await pageContains(/--plan-only/, 'B10: indicar o efeito de plan-only na pausa');
    await pageContains(/evoharness run --tasks-file backlog\.yaml --timeout 0 --task-delay 9 --agent-cmd \[OCULTO\]/,
      'B08: apresentar a prévia integral já mascarada');
    await assertNoStart();

    let confirm = await buttonMatching(/confirmar.*(?:execução|início|prévia)/i);
    if (!confirm) {
      const start = await buttonMatching(/iniciar execução/i);
      if (start && await start.isEnabled()) await start.click();
      confirm = await buttonMatching(/confirmar/i);
    }
    assert.ok(confirm, 'B08: a prévia exige uma decisão explícita antes do início');
    await assertNoStart();
  });

  it('B02/B06/B11 mostra o local preservado e mantém opções inativas fora da prévia', async () => {
    const inactive = {
      ...preparation.summary[2], effectiveValue: '17', origin: 'local_profile' as const,
      active: false, forwarded: false, inactiveReason: 'unsupported_option',
    };
    const result = {
      ...preparation, summary: [preparation.summary[0], inactive],
      forwardedSummary: preparation.forwardedSummary.slice(0, 1),
      preview: 'evoharness run --tasks-file backlog.yaml --timeout 0',
      warnings: [],
    };
    await openProject(result, { ...project, scope: 'local' });
    await review();
    await pageContains(/perfil local/i, 'B02: identificar o escopo do perfil local');
    await pageContains(/\b17\b/, 'B06: mostrar o valor local que permanece armazenado');
    await pageContains(/não encaminhad/i, 'B06/B11: identificar a opção inativa como não encaminhada');
    const command = await $('//*[normalize-space(.)="evoharness run --tasks-file backlog.yaml --timeout 0" and not(*[normalize-space(.)="evoharness run --tasks-file backlog.yaml --timeout 0"])]');
    await command.waitForDisplayed();
    assert.doesNotMatch(await command.getText(), /--task-delay/);
    await assertNoStart();
  });

  for (const [criterion, code, explanation] of [
    ['B05', 'invalid_parameter', /inválid/i],
    ['B07', 'cli_unusable', /cli[\s\S]*(?:indisponível|incompatível|verific|utilizável)/i],
  ] as const) {
    it(`${criterion} explica o bloqueio e impede início`, async () => {
      await openProject({
        ...preparation, preview: '', forwardedSummary: [], warnings: [],
        summary: preparation.summary.map((option) => ({ ...option, forwarded: false })),
        blockReason: { code, messageKey: `error.${code}`, retryable: true },
      });
      await review();
      await pageContains(explanation, `${criterion}: explicar o motivo do bloqueio`);
      const action = await buttonMatching(/iniciar execução|confirmar.*(?:início|execução)/i);
      assert.ok(!action || !await action.isEnabled(), `${criterion}: início deve ficar bloqueado`);
      await assertNoStart();
    });
  }
});
