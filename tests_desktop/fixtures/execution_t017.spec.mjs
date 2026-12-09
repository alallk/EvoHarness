import { strict as assert } from 'node:assert';

const projects = ['Alfa', 'Beta'].map((name, index) => ({
  id: String(index + 1).repeat(32),
  revision: 'b'.repeat(32),
  name: `Projeto ${name}`,
  path: `/workspace/${name.toLowerCase()}`,
  mode: 'cli',
  scope: 'global',
  status: 'registered',
  accessible: true,
  activity: { kind: 'unavailable' },
}));
const [alpha, beta] = projects;
const active = {
  projectId: alpha.id,
  runId: '20261206T120000000000Z-0123456789abcdef0123456789abcdef',
  state: 'active',
  currentTask: { taskId: 'T702', taskTitle: 'Verificar inventário', state: 'running' },
  currentPhase: 'agent',
  attempts: [{ attempt: 37, passed: false, phase: 'validation', stageFailed: null }],
  results: [{ taskId: 'T701', status: 'PASSED' }],
  evidenceSource: 'process',
};
const unavailable = (projectId) => ({
  projectId, runId: null, state: 'unavailable', evidenceSource: 'none',
  currentTask: null, currentPhase: null, attempts: null, results: null,
});
const pendingTask = { ...active.currentTask, state: 'pending' };
const stopConfirmed = /parada(?: segura)? (?:concluída|confirmada|verificada)|lote interrompido/i;
const resumeConfirmed = /retomada (?:concluída|confirmada|verificada)|execução retomada/i;
const follow = /acompanhar|ver (?:a )?execução ativa/i;

async function openProject(project, status, current = status?.state === 'active' ? status : null) {
  await browser.url(process.env.T011_APP_URL);
  await $('button=Projetos').waitForDisplayed();
  await browser.execute((projects, status, current) => {
    // Exercise the real App with only its Tauri IPC boundary replaced.
    const control = window.executionControlTest = { status, current, calls: [], pending: {} };
    window.__TAURI_INTERNALS__ = {
      transformCallback: () => 1,
      invoke: async (command, args) => {
        control.calls.push({ command, args });
        switch (command) {
          case 'plugin:event|listen': return 1;
          case 'plugin:event|unlisten': return;
          case 'get_app_state': return {
            language: 'pt-BR', projectCount: projects.length, initialAction: 'projects',
          };
          case 'list_projects': return projects;
          case 'inspect_cli': return { kind: 'usable', detail: { capabilities: ['task-delay:1'] } };
          case 'get_active_execution': return control.current;
          case 'get_execution_status':
            return args.projectId === control.status.projectId ? control.status : {
              projectId: args.projectId, runId: null, state: 'unavailable', evidenceSource: 'none',
              currentTask: null, currentPhase: null, attempts: null, results: null,
            };
          case 'list_execution_history':
            return args.projectId === control.status.projectId && control.status.state === 'interrupted'
              ? [control.status] : [];
          case 'prepare_execution': return {
            projectId: args.projectId, preparationId: 'c'.repeat(32),
            preview: 'evoharness run --speckit', summary: [], forwardedSummary: [], warnings: [],
            blockReason: null,
          };
          case 'start_execution':
            throw { code: 'execution_active', messageKey: 'error.execution_active', retryable: true };
          case 'stop_execution':
          case 'resume_execution':
            return new Promise((resolve) => { control.pending[command] = resolve; });
          default: throw new Error(`IPC sem fixture: ${command}`);
        }
      },
    };
  }, projects, status, current);
  await $('button=Projetos').click();
  const row = await $(`//li[.//strong[normalize-space(.)="${project.name}"]]`);
  await row.$('button=Abrir').click();
  await $(`h2=${project.name}`).waitForDisplayed();
}

async function visibleButton(pattern) {
  for (const button of await $$('button')) {
    if (await button.isDisplayed() && pattern.test(await button.getText())) return button;
  }
}

async function clickButton(pattern, criterion) {
  let button;
  await browser.waitUntil(async () => {
    button = await visibleButton(pattern);
    return button && await button.isEnabled();
  }, { timeout: 4000, timeoutMsg: criterion });
  await button.click();
}

async function textMatches(pattern, criterion) {
  await browser.waitUntil(async () => pattern.test(await $('body').getText()), {
    timeout: 4000, timeoutMsg: criterion,
  });
}

function calls() {
  return browser.execute(() => window.executionControlTest.calls);
}

async function waitForCommand(command, criterion) {
  await browser.waitUntil(
    () => browser.execute((command) => Boolean(window.executionControlTest.pending[command]), command),
    { timeout: 4000, timeoutMsg: criterion },
  );
  const matching = (await calls()).filter((call) => call.command === command);
  assert.deepEqual(matching.map(({ args }) => args.projectId), [alpha.id], criterion);
}

function resolveCommand(command, result, status, current) {
  return browser.execute((command, result, status, current) => {
    const control = window.executionControlTest;
    control.status = status;
    control.current = current;
    control.pending[command](result);
    delete control.pending[command];
  }, command, result, status, current);
}

async function openMonitor() {
  const button = await visibleButton(follow);
  if (button && await button.isEnabled()) await button.click();
}

async function requestStop(criterion) {
  await openMonitor();
  await clickButton(/par(?:ar|ada segura)|solicitar parada/i, criterion);
  await waitForCommand('stop_execution', criterion);
  assert.doesNotMatch(await $('body').getText(), stopConfirmed, criterion);
}

describe('T017 controle da execução pela interface do Desktop', () => {
  it('B12 bloqueia um segundo início e abre o acompanhamento do projeto ativo', async () => {
    await openProject(beta, active);
    const review = await visibleButton(/revisar prévia/i);
    if (review && await review.isEnabled()) await review.click();
    await textMatches(/execução ativa|execução em andamento/i, 'B12: explicar o bloqueio global');
    const start = await visibleButton(/iniciar execução/i);
    assert.ok(!start || !await start.isEnabled(), 'B12: impedir o início em Beta');
    assert.ok(!(await calls()).some(({ command }) => command === 'start_execution'));
    await clickButton(follow, 'B12: oferecer acesso direto à execução de Alfa');
    await textMatches(/Verificar inventário|T702/, 'B12: abrir o acompanhamento da execução ativa');
  });

  it('B13 exibe tarefa, etapa, tentativa e resultado quando há evidência', async () => {
    await openProject(alpha, active);
    await openMonitor();
    await textMatches(/Verificar inventário|T702/, 'B13: mostrar tarefa atual');
    await textMatches(/\b(?:agente|agent)\b/i, 'B13: mostrar etapa atual');
    await textMatches(/\b37\b/, 'B13: mostrar a tentativa observada');
    await textMatches(/T701[\s\S]{0,100}(?:PASSED|aprovad[ao])/i, 'B13: mostrar resultado observado');
  });

  it('B13 sinaliza a ausência de evidência no acompanhamento', async () => {
    await openProject(alpha, unavailable(alpha.id));
    await openMonitor();
    for (const label of ['tarefa(?: atual)?', 'etapa|fase', 'tentativas?', 'resultados?']) {
      await textMatches(new RegExp(`(?:${label})[\\s:·–-]*indisponíve(?:l|is)`, 'i'),
        `B13: sinalizar indisponibilidade de ${label}`);
    }
    assert.doesNotMatch(await $('body').getText(), /T701|T702|\b37\b/);
    assert.ok((await calls()).some(({ command, args }) =>
      command === 'get_execution_status' && args.projectId === alpha.id));
  });

  it('B14 aguarda a confirmação da interrupção durante a chamada ativa', async () => {
    await openProject(alpha, active);
    await requestStop('B14: delegar a parada e aguardar evidência');
    const details = 'Lote interrompido. T701 aprovada. T702 INTERRUPTED e pendente.';
    await resolveCommand('stop_execution', { verified: true, outcome: 'TaskInterrupted', details }, {
      ...active, state: 'interrupted', currentPhase: null, currentTask: pendingTask,
      evidenceSource: 'run_log',
      results: [...active.results, { taskId: 'T702', status: 'INTERRUPTED' }],
    }, null);
    await textMatches(stopConfirmed, 'B14: confirmar o lote interrompido');
    await textMatches(/T701[\s\S]{0,100}(?:PASSED|aprovad[ao])/i, 'B14: preservar a aprovação anterior');
    await textMatches(/T702[\s\S]{0,100}(?:INTERRUPTED|interrompida)/i, 'B14: identificar a tarefa interrompida');
    await textMatches(/pendente/i, 'B14: mostrar que a tarefa permanece pendente');
  });

  it('B15 apresenta os detalhes de uma parada sem confirmação', async () => {
    await openProject(alpha, active);
    await requestStop('B15: aguardar resposta do EvoHarness');
    await resolveCommand('stop_execution', {
      verified: false, outcome: 'Unverified', details: 'Relatório terminal ausente',
    }, active, active);
    await textMatches(/não verificad[ao]|não foi possível verificar/i, 'B15: indicar falta de confirmação');
    await textMatches(/Relatório terminal ausente/i, 'B15: apresentar os detalhes disponíveis');
    assert.doesNotMatch(await $('body').getText(), stopConfirmed);
  });

  it('B16 confirma a interrupção da pausa sem iniciar outra tarefa', async () => {
    const paused = { ...active, currentTask: null, currentPhase: 'pause' };
    await openProject(alpha, paused);
    await requestStop('B16: delegar a parada durante a pausa');
    await resolveCommand('stop_execution', {
      verified: true, outcome: 'PauseInterrupted',
      details: 'Lote interrompido durante a pausa. Nenhuma nova tarefa iniciada.',
    }, { ...paused, state: 'interrupted', currentPhase: null, evidenceSource: 'run_log' }, null);
    await textMatches(stopConfirmed, 'B16: confirmar a interrupção do lote');
    await textMatches(/nenhuma (?:nova )?tarefa|sem iniciar/i, 'B16: informar que nenhuma tarefa iniciou');
    await textMatches(/T701[\s\S]{0,100}(?:PASSED|aprovad[ao])/i, 'B16: preservar a tarefa aprovada');
    assert.doesNotMatch(await $('body').getText(), /T702|\bINTERRUPTED\b/);
  });

  async function requestResume() {
    const interrupted = {
      ...active, state: 'interrupted', evidenceSource: 'run_log',
      currentTask: pendingTask, currentPhase: null,
    };
    await openProject(alpha, interrupted);
    await openMonitor();
    await clickButton(/retomar/i, 'B17: oferecer retomada de tarefas pendentes');
    const confirm = await visibleButton(/confirmar.*retom/i);
    if (confirm && await confirm.isEnabled()) await confirm.click();
    await waitForCommand('resume_execution', 'B17: delegar a retomada do projeto ao EvoHarness');
    assert.doesNotMatch(await $('body').getText(), resumeConfirmed);
    return interrupted;
  }

  it('B17 delega a retomada e aguarda confirmação verificável', async () => {
    await requestResume();
    const resumed = { ...active, runId: active.runId.replace(/f$/, 'a') };
    await resolveCommand('resume_execution', { verified: true }, resumed, resumed);
    await textMatches(resumeConfirmed, 'B17: relatar a retomada somente após a confirmação');
    assert.ok(!(await calls()).some(({ command }) => command === 'start_execution'));
  });

  it('B17 mantém a retomada sem confirmação quando falta evidência', async () => {
    const interrupted = await requestResume();
    await resolveCommand('resume_execution', { verified: false }, interrupted, null);
    await textMatches(/não verificad[ao]|não foi possível verificar/i,
      'B17: indicar que a retomada não foi verificada');
    assert.doesNotMatch(await $('body').getText(), resumeConfirmed);
  });
});
