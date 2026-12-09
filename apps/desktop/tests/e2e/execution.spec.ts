import { $, browser, expect } from '@wdio/globals';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { mkdir, readdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';

const prepare = () => $('[aria-labelledby="execution-preparation"]');
const control = () => $('[aria-labelledby="execution-control"]');
const dialog = () => $('dialog[open]');
const confirm = () => $('button=Confirmar e iniciar execução');
const preview = () => prepare().$('.notice code');
const tasks = '- [x] T001 Approved\n- [ ] T002 Pending\n- [ ] T003 Next\n';
const secret = 'execution-e2e-secret-sentinel';

let root: string;
let storage: string;
let full: string;
let legacy: string;
let primary: string;
const repositories = new Set<string>();

async function fill(selector: string, value: string) {
  await $(selector).waitForExist();
  const assigned = await browser.execute((selector, value) => {
    const element = document.querySelector(selector);
    if (element instanceof HTMLSelectElement) {
      if (![...element.options].some(option => option.value === value)) return false;
      element.value = value;
      element.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    }
    if (element instanceof HTMLInputElement) {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(element, value);
      element.dispatchEvent(new Event('input', { bubbles: true }));
      return element.value === value;
    }
    return false;
  }, selector, value);
  assert.ok(assigned, `Controle indisponível: ${selector}`);
}

async function read(path: string) {
  try {
    return await readFile(path, 'utf8');
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return undefined;
    throw error;
  }
}

async function waitForFile(path: string) {
  await browser.waitUntil(async () => (await read(path)) !== undefined,
    { timeout: 10_000, timeoutMsg: `Evidência ausente: ${path}` });
  return (await read(path))!;
}

async function atomicWrite(path: string, content: string) {
  const temporary = `${path}.${randomUUID()}.tmp`;
  await writeFile(temporary, content);
  await rename(temporary, path);
}

async function invoke<T>(command: string, args?: object): Promise<T> {
  const id = randomUUID();
  type Reply = { value: T } | { error: unknown };
  await browser.execute((id, command, args) => {
    const host = window as unknown as {
      __TAURI_INTERNALS__: { invoke(command: string, args?: object): Promise<unknown> };
      desktopTestReplies?: Record<string, unknown>;
    };
    const replies = host.desktopTestReplies ??= {};
    void host.__TAURI_INTERNALS__.invoke(command, args).then(
      value => { replies[id] = { value }; },
      error => { replies[id] = { error }; },
    );
  }, id, command, args ?? {});
  let reply: Reply | undefined;
  await browser.waitUntil(async () => {
    reply = await browser.execute((id) => {
      const host = window as unknown as { desktopTestReplies?: Record<string, Reply> };
      const received = host.desktopTestReplies?.[id];
      if (received) delete host.desktopTestReplies![id];
      return received ?? null;
    }, id) ?? undefined;
    return reply !== undefined;
  }, { timeout: 65_000, timeoutMsg: `Resposta IPC ausente: ${command}` });
  assert.ok(reply && !('error' in reply), `${command}: ${JSON.stringify(reply)}`);
  return reply.value;
}

async function register(name: string, mode = 'cli') {
  const repository = join(root, name);
  execFileSync('git', ['init', '-q', repository]);
  repositories.add(repository);
  await invoke('register_project', { input: { name, path: repository, mode } });
  await open(name);
  if (mode === 'cli') {
    const version = JSON.parse(await readFile(join(repository, '.harness', 'version.json'), 'utf8'));
    assert.equal(version.version, '0.5.0');
  }
  return repository;
}

async function open(name: string) {
  await $('button=Projetos').click();
  const entry = $(`//li[.//strong[text()="${name}"]]`);
  // Refresh verifies connectivity of every registered checkout before replacing the list.
  await entry.waitForDisplayed({ timeout: 30_000 });
  await entry.$('button=Abrir').click();
  await expect($(`h2=${name}`)).toBeDisplayed();
}

async function settings(path: string) {
  const saved = await invoke<{
    language: string; backupLimit: number | null; historyDays: number | null;
    settingsRevision: string | null;
  }>('get_app_state');
  await invoke('save_settings', {
    input: { language: saved.language, backupLimit: saved.backupLimit,
      historyDays: saved.historyDays, cliPath: path, revision: saved.settingsRevision },
  });
  await browser.restartDesktop();
}

async function profileFile(name: string, file: string) {
  for (const id of await readdir(join(storage, 'projects'))) {
    const path = join(storage, 'projects', id);
    if ((await read(join(path, 'project.yaml')))?.includes(`name: ${name}\n`)) {
      return join(path, file);
    }
  }
  throw new Error(`Projeto ausente dos dados locais: ${name}`);
}

function profile(scope: string, timeout: number, taskDelay: number | null = null) {
  return [
    'kind: profile', 'schema_version: 2', 'data:', `  scope: ${scope}`, '  values:',
    `    timeout_sec: ${timeout}`, `    task_delay_sec: ${taskDelay ?? 'null'}`,
    `    auto_calibration: ${taskDelay === null ? 'null' : 'true'}`,
    '  options: {}', '',
  ].join('\n');
}

async function setScope(scope: string) {
  await $('button=Perfil efetivo').click();
  await fill('section select', scope);
  await expect($('section select')).toHaveValue(scope);
}

async function review(source?: 'task' | 'tasks_file', value = '') {
  if (source) {
    await fill('[aria-labelledby="execution-preparation"] fieldset select', source);
    await fill('[aria-labelledby="execution-preparation"] input:not([type])', value);
  }
  await $('button=Revisar prévia').click();
}

async function option(label: string, value: string, origin: string, forwarding: string) {
  const row = prepare().$(`.//li[.//strong[text()="${label}"]]`);
  await expect(row.$('code')).toHaveText(value);
  await expect(row).toHaveText(expect.stringContaining(origin));
  await expect(row.$('span')).toHaveText(expect.stringContaining(forwarding));
}

async function start(repository: string, mode: string, delay?: number) {
  await writeFile(join(repository, 'mode'), mode);
  await writeFile(join(repository, 'tasks.md'), tasks);
  if (delay !== undefined) await number('--task-delay', String(delay));
  await review('tasks_file', 'tasks.md');
  await expect(preview()).toHaveText(expect.stringContaining('--tasks-file tasks.md'));
  assert.equal(await read(join(repository, 'invocation.txt')), undefined);
  await confirm().click();
  await waitForFile(join(repository, 'ready'));
  const notice = prepare().$('p*=Execução iniciada. ID ');
  await notice.waitForDisplayed();
  const started = await notice.getText();
  const runId = /ID ([\w-]+)\./.exec(started)?.[1];
  assert.ok(runId);
  await active();
  return runId;
}

function flagLabel(flag: string) {
  return $(`//section[@aria-labelledby="execution-preparation"]//label[code[text()="${flag}"]]`);
}

async function number(flag: string, value: string) {
  const index = ['--timeout', '--extend-timeout', '--task-delay'].indexOf(flag);
  await fill(`[aria-labelledby="execution-preparation"] .columns label:nth-child(${index + 1}) input`, value);
}

async function active() {
  await control().$('p=Estado · Execução em andamento').waitForDisplayed({ timeout: 30_000 });
}

async function stop() {
  await $('button=Solicitar parada segura').click();
}

function report(runId: string, status?: 'INTERRUPTED' | 'PASSED' | 'FAILED') {
  const now = new Date();
  const results = [{ task_id: 'T001', task_title: 'Approved', status: 'PASSED', attempts: [
    { attempt: 1, passed: true, phase: 'implementation' },
  ] }];
  if (status) results.push({ task_id: 'T002', task_title: 'Pending', status, attempts: [] });
  return JSON.stringify({
    schema_version: 1,
    run_id: `${now.toISOString().replace(/[-:.]/g, '').replace('Z', '000Z')}-${randomUUID().replace(/-/g, '')}`,
    desktop_run_id: runId,
    timestamp_utc: now.toISOString(),
    config: {},
    summary: {
      total_tasks: results.length, passed_tasks: status === 'PASSED' ? 2 : 1,
      interrupted_tasks: status === 'INTERRUPTED' ? 1 : 0, failed_tasks: status === 'FAILED' ? 1 : 0,
      total_attempts: 1,
    },
    results,
  });
}

async function tray(action: string) {
  const request = join(root, 'tray-action');
  await atomicWrite(request, action);
  await browser.waitUntil(async () => (await read(request)) === undefined, { timeout: 5000 });
}

async function visible(expected: boolean) {
  const path = join(root, 'window-visible');
  await browser.waitUntil(async () => {
    await rm(path, { force: true });
    await tray('visibility');
    return (await waitForFile(path)) === String(expected);
  }, { timeout: 10_000 });
}

async function leaveRunning() {
  await tray('tray-quit');
  await dialog().$('button=Deixar rodando').click();
  await browser.waitForDesktopExit();
}

async function release(repository: string) {
  await writeFile(join(repository, 'release'), '');
  const pid = Number(await read(join(repository, 'cli-pid')));
  if (!pid) return;
  await browser.waitUntil(async () => {
    try {
      process.kill(pid, 0);
      // An orphan may remain in /proc as a zombie until its new parent reaps it.
      return process.platform === 'linux'
        && /\) Z /.test(await read(`/proc/${pid}/stat`) ?? ') Z ');
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code === 'ESRCH') return true;
      throw error;
    }
  }, { timeout: 10_000, timeoutMsg: 'A CLI da fixture não encerrou' });
}

async function clearFixtureLock(runId: string) {
  // Use only after the fixture process exits and the scenario checks its outcome.
  const lockPath = join(storage, 'execution.lock');
  const lock = await read(lockPath);
  if (lock === undefined) return;
  assert.equal(/^run_id: (.+)$/m.exec(lock)?.[1].trim(), runId);
  await rm(lockPath);
}

describe('Jornadas nativas de execução', function () {
  this.timeout(180_000);

  before(async () => {
    assert.ok(process.env.EVOHARNESS_DESKTOP_E2E_ROOT);
    root = process.env.EVOHARNESS_DESKTOP_E2E_ROOT;
    storage = join(root, 'EvoHarness', 'Desktop');
    const source = resolve('../../tests_desktop/fixtures/execution_stop_cli.rs');
    const compile = async (variant: string) => {
      const directory = join(root, variant);
      await mkdir(directory);
      const executable = join(directory, process.platform === 'win32' ? 'evoharness.exe' : 'evoharness');
      execFileSync('rustc', ['--edition=2024', source, '-o', executable]);
      const capabilities = JSON.parse(execFileSync(executable, ['capabilities', '--json'], { encoding: 'utf8' }));
      console.log(`T027 | ${process.platform} | CLI fixture ${capabilities.version} | ${capabilities.capabilities.join(', ')}`);
      return executable;
    };
    full = await compile('full');
    legacy = await compile('legacy');
    await mkdir(storage, { recursive: true });
    await expect($('html')).toHaveAttribute('lang', 'pt-BR');
    await $('#project-name').waitForDisplayed();
    await settings(full);
    primary = await register('Principal');
  });

  after(async () => {
    for (const repository of repositories) await writeFile(join(repository, 'release'), '');
  });

  it('B01 copia os valores globais na primeira ativação local', async () => {
    await atomicWrite(join(storage, 'global-profile.yaml'), profile('global', 19));
    await expect(prepare().$('p=Escopo ativo · Perfil global')).toBeDisplayed();
    await review('task', 'Preparação');
    await option('Tempo limite', '19', 'Perfil global', 'Encaminhado');
    await setScope('local');
    const local = await profileFile('Principal', 'local-profile.yaml');
    await browser.waitUntil(async () => /timeout_sec: 19\b/.test(await read(local) ?? ''));
    await open('Principal');
    await expect(prepare().$('p=Escopo ativo · Perfil local')).toBeDisplayed();
  });

  it('B02 restaura a configuração local independente depois de reabrir', async () => {
    const local = await profileFile('Principal', 'local-profile.yaml');
    await atomicWrite(local, profile('local', 31));
    await setScope('global');
    await browser.restartDesktop();
    await expect(prepare().$('p=Escopo ativo · Perfil global')).toBeDisplayed();
    await review('task', 'Preparação');
    await expect(preview()).toHaveText(expect.stringContaining('--timeout 19'));
    await setScope('local');
    await open('Principal');
    await review('task', 'Preparação');
    await expect(preview()).toHaveText(expect.stringContaining('--timeout 31'));
  });

  it('B03 mostra precedência, origem e encaminhamento no resumo', async () => {
    await review('task', 'Preparação');
    await option('Tempo limite', '31', 'Perfil local', 'Encaminhado');
    await option('Estendimento do tempo limite', 'Padrão da CLI', 'Padrão da CLI', 'Não encaminhado');
    await number('--timeout', '0');
    await review();
    await option('Tempo limite', '0', 'Valor explícito', 'Encaminhado');
    await expect(preview()).toHaveText(expect.stringContaining('--timeout 0'));
  });

  it('B04 explica as quatro opções verificadas na CLI', async () => {
    for (const [flag, explanation] of [
      ['--timeout', 'Limite em segundos'], ['--extend-timeout', 'Segundos adicionais'],
      ['--task-delay', 'Segundos inteiros'], ['--auto-calibration / --no-auto-calibration', 'Controla a calibração'],
    ]) await expect(flagLabel(flag).$('small')).toHaveText(expect.stringContaining(explanation));
  });

  it('B05 bloqueia valores inválidos e fonte ausente sem iniciar a CLI', async () => {
    await number('--timeout', '-1');
    await review('task', 'Preparação');
    await expect(prepare().$('[role=alert]')).toHaveText(expect.stringContaining('Parâmetro inválido'));
    await expect(confirm()).not.toExist();
    await number('--timeout', '');
    await review('task');
    await expect(prepare().$('[role=alert]')).toHaveText(expect.stringContaining('A fonte das tarefas é inválida'));
    await review('task', '--plan-only');
    await expect(prepare().$('[role=alert]')).toHaveText(expect.stringContaining('A fonte das tarefas é inválida'));
    await expect(confirm()).not.toExist();
    assert.equal(await read(join(primary, 'invocation.txt')), undefined);

    const dependency = await register('RepositorioIndisponivel');
    const metadata = join(dependency, '.git');
    const moved = join(dependency, '.git-unavailable');
    await rename(metadata, moved);
    try {
      await review('task', 'Preparação');
      await expect(prepare().$('[role=alert]')).toHaveText(expect.stringContaining('O caminho ou vínculo Git não pôde ser verificado'));
      await expect(confirm()).not.toExist();
      assert.equal(await read(join(dependency, 'invocation.txt')), undefined);
    } finally {
      await rename(moved, metadata);
    }
  });

  it('B06 preserva a opção incompatível e a exclui dos parâmetros e da prévia', async () => {
    const local = await profileFile('Principal', 'local-profile.yaml');
    await atomicWrite(local, profile('local', 31, 6));
    await settings(legacy);
    await open('Principal');
    await review('task', 'Preparação');
    await option('Pausa entre tarefas', '6', 'Perfil local', 'Não encaminhado · Opção inativa');
    await expect(preview()).not.toHaveText(expect.stringContaining('--task-delay'));
    await prepare().$('details summary').click();
    await expect(prepare().$('details')).not.toHaveText(expect.stringContaining('--task-delay'));
    assert.match(await readFile(local, 'utf8'), /task_delay_sec: 6\b/);
  });

  it('B07 bloqueia uma CLI ausente e não encaminha opções não verificadas', async () => {
    await settings(join(root, 'missing-evoharness.exe'));
    try {
      await open('Principal');
      await review('task', 'Preparação');
      await expect(prepare().$('[role=alert]')).toHaveText(expect.stringContaining('A CLI está indisponível'));
      await expect(confirm()).not.toExist();
      await expect(prepare().$('details')).not.toExist();
      assert.equal(await read(join(primary, 'invocation.txt')), undefined);
    } finally {
      await settings(full);
    }
  });

  it('B08 protege o segredo na prévia e só inicia com confirmação explícita', async () => {
    const repository = await register('Confirmacao');
    await writeFile(join(repository, 'mode'), 'exit-continuity');
    await review('task', `Revisar API_TOKEN=${secret}`);
    await expect(preview()).toHaveText(expect.stringContaining('evoharness run --repo'));
    await expect(preview()).toHaveText(expect.stringContaining('--task'));
    await expect(preview()).toHaveText(expect.stringContaining('API_TOKEN='));
    assert.ok(!(await prepare().getText()).includes(secret));
    assert.equal(await read(join(repository, 'invocation.txt')), undefined);
    await confirm().click();
    const invocation = (await waitForFile(join(repository, 'invocation.txt'))).split('\n');
    assert.equal(invocation[0], 'run');
    assert.equal(invocation[1], '--repo');
    assert.ok(invocation.includes(`Revisar API_TOKEN=${secret}`));
    await active();
    assert.ok(!(await $('body').getText()).includes(secret));
    await release(repository);
  });

  it('B09 suspende a calibração com timeout ou extensão explícitos, inclusive zero', async () => {
    await open('Principal');
    await fill('[aria-labelledby="execution-preparation"] label:has(code) select', 'true');
    for (const flag of ['--timeout', '--extend-timeout']) {
      await number(flag, '0');
      await review('task', 'Preparação');
      await expect(prepare().$('p*=A calibração automática fica suspensa')).toBeDisplayed();
      await expect(preview()).not.toHaveText(expect.stringContaining('--auto-calibration'));
      await number(flag, '');
    }
    await settings(legacy);
    await open('Principal');
    await review('task', 'Preparação');
    await expect(flagLabel('--auto-calibration / --no-auto-calibration')).not.toExist();
    await option('Calibração automática', 'true', 'Perfil local', 'Não encaminhado · Opção inativa');
    await settings(full);
  });

  it('B10 valida a pausa e explica o efeito no lote e na tarefa única', async () => {
    await open('Principal');
    await writeFile(join(primary, 'tasks.md'), tasks);
    for (const invalid of ['-1', '1.5']) {
      await number('--task-delay', invalid);
      await review('tasks_file', 'tasks.md');
      await expect(prepare().$('[role=alert]')).toHaveText(expect.stringContaining('Parâmetro inválido'));
      await expect(confirm()).not.toExist();
    }
    await number('--task-delay', '0');
    await review();
    await expect(prepare().$('p=A pausa entre tarefas está desativada nesta rodada.')).toBeDisplayed();
    await number('--task-delay', '3');
    await review();
    await expect(prepare().$('p*=Não há pausa no fim do lote ou com --plan-only')).toBeDisplayed();
    await review('task', 'Preparação');
    await expect(prepare().$('p=A pausa não se aplica a uma tarefa única.')).toBeDisplayed();
    assert.equal(await read(join(primary, 'invocation.txt')), undefined);
  });

  it('B11 revalida a mudança de capacidades e exige nova confirmação', async () => {
    await open('Principal');
    const version = await profileFile('Principal', 'local-profile.yaml');
    await review('task', 'Preparação');
    await expect(preview()).toHaveText(expect.stringContaining('--task-delay 6'));
    await settings(legacy);
    await open('Principal');
    await expect(confirm()).not.toExist();
    await review('task', 'Preparação');
    await option('Pausa entre tarefas', '6', 'Perfil local', 'Não encaminhado · Opção inativa');
    await settings(full);
    await open('Principal');
    await expect(confirm()).not.toExist();
    await review('task', 'Preparação');
    assert.match(await readFile(version, 'utf8'), /task_delay_sec: 6\b/);
    assert.equal(await read(join(primary, 'invocation.txt')), undefined);
    await expect(confirm()).toBeEnabled();
  });

  it('B12 impede iniciar em outro projeto enquanto CLI ou Skill está ativa', async () => {
    const repository = await register('Ocupado');
    await start(repository, 'exit-continuity');
    await open('Principal');
    await expect($('p=Já existe uma execução ativa.')).toBeDisplayed();
    await review('task', 'Outra tarefa');
    await expect(confirm()).toBeDisabled();
    await $('button=Acompanhar execução ativa').click();
    await expect($('h2=Ocupado')).toBeDisplayed();
    await active();
    await release(repository);

    const skill = await register('Skill', 'skill');
    const metadata = await readFile(await profileFile('Skill', 'project.yaml'), 'utf8');
    const identity = /identity:\r?\n\s+volume: (\d+)\r?\n\s+file: (\d+)/.exec(metadata);
    assert.ok(identity);
    const harness = join(skill, '.harness');
    await mkdir(harness, { recursive: true });
    const source = join(harness, 'desktop-skill-state.json');
    await atomicWrite(source, JSON.stringify({
      contract_version: 1, source: 'evoharness-skill', run_id: 'skill-t027',
      state: 'running', observed_at: new Date().toISOString(),
      valid_until: new Date(Date.now() + 120_000).toISOString(),
    }).replace(/}$/, `,"repository":{"volume":${identity[1]},"file":${identity[2]}}}`));
    try {
      await open('Principal');
      await expect($('p=Já existe uma execução ativa.')).toBeDisplayed();
      await review('task', 'Outra tarefa');
      await expect(confirm()).toBeDisabled();
      await $('button=Acompanhar execução ativa').click();
      await expect($('h2=Skill')).toBeDisplayed();
      await active();
      await expect(prepare()).not.toExist();
    } finally {
      await rm(source, { force: true });
    }
  });

  it('B13 mostra progresso e resultados apenas quando sustentados pela rodada', async () => {
    const repository = await register('Monitoramento');
    const runId = await start(repository, 'resume');
    for (const label of ['Tarefa atual', 'Etapa', 'Tentativas', 'Resultados']) {
      await expect(control().$(`.//dt[text()="${label}"]/following-sibling::dd[1]`)).toHaveText('Indisponível');
    }
    await atomicWrite(join(repository, 'terminal-report.json'), report(runId, 'INTERRUPTED'));
    await stop();
    await expect(control().$('li=T001 · PASSED')).toBeDisplayed();
    await expect(control().$('li=T002 · INTERRUPTED')).toBeDisplayed();
    await expect(control().$('li=1 · Aprovada · Implementação')).toBeDisplayed();
  });

  it('B14 confirma a parada ativa com tarefa interrompida e aprovações preservadas', async () => {
    const repository = await register('ParadaAtiva');
    const runId = await start(repository, 'active');
    await atomicWrite(join(repository, 'terminal-report.json'), report(runId, 'INTERRUPTED'));
    await stop();
    await expect(control().$('p*=Parada segura confirmada.')).toBeDisplayed();
    await waitForFile(join(repository, 'descendant-interrupted'));
    const terminal = JSON.parse(await readFile(join(repository, '.harness', 'run_log.json'), 'utf8'));
    assert.deepEqual(terminal.results.map(({ status }: { status: string }) => status), ['PASSED', 'INTERRUPTED']);
    assert.equal(await readFile(join(repository, 'tasks.md'), 'utf8'), tasks);
    const state = await readFile(await profileFile('ParadaAtiva', 'execution-state.yaml'), 'utf8');
    assert.match(state, /exit_code: 130\b/);
  });

  it('B15 mantém a parada sem relatório como não verificada', async () => {
    const repository = await register('ParadaInconclusiva');
    const runId = await start(repository, 'missing-log');
    await stop();
    await expect(control().$('p*=Resultado da parada não verificado.')).toBeDisplayed();
    await waitForFile(join(repository, 'cli-interrupted'));
    assert.equal(await read(join(repository, '.harness', 'run_log.json')), undefined);
    await expect(control().$('p*=Parada segura confirmada.')).not.toExist();
    await release(repository);
    await clearFixtureLock(runId);
  });

  it('B16 para durante a pausa sem iniciar outra tarefa', async () => {
    const repository = await register('Pausa');
    const runId = await start(repository, 'pause', 60);
    assert.match(await readFile(join(repository, 'invocation.txt'), 'utf8'), /--task-delay\n60\b/);
    await atomicWrite(join(repository, 'terminal-report.json'), report(runId));
    await stop();
    await expect(control().$('p*=Lote interrompido durante a pausa.')).toBeDisplayed();
    const terminal = JSON.parse(await readFile(join(repository, '.harness', 'run_log.json'), 'utf8'));
    assert.equal(terminal.summary.interrupted_tasks, 0);
    assert.deepEqual(terminal.results.map(({ task_id }: { task_id: string }) => task_id), ['T001']);
    assert.equal(await readFile(join(repository, 'tasks.md'), 'utf8'), tasks);
  });

  it('B17 delega a retomada e espera a evidência do avanço', async () => {
    const repository = await register('Retomada');
    const runId = await start(repository, 'resume');
    await atomicWrite(join(repository, 'terminal-report.json'), report(runId, 'INTERRUPTED'));
    await stop();
    await expect(control().$('p*=Parada segura confirmada.')).toBeDisplayed();
    await $('button=Retomar tarefas pendentes').click();
    assert.equal(await read(join(repository, 'resume-pid')), undefined);
    await $('button=Confirmar retomada').click();
    await waitForFile(join(repository, 'resume-pid'));
    await expect(control().$('p=Aguardando o resultado da retomada.')).toBeDisplayed();
    const lock = await waitForFile(join(storage, 'execution.lock'));
    const resumedId = /^run_id: (.+)$/m.exec(lock)?.[1].trim();
    assert.ok(resumedId && resumedId !== runId);
    await atomicWrite(join(repository, 'continued-report.json'), report(resumedId, 'PASSED'));
    await expect(control().$('p=Retomada confirmada.')).toBeDisplayed();
    await release(repository);
  });

  it('B18 fecha a janela nativa e a reabre pelo callback da bandeja', async () => {
    const repository = await register('Bandeja');
    await start(repository, 'exit-continuity');
    const lock = await readFile(join(storage, 'execution.lock'), 'utf8');
    await tray('close');
    await visible(false);
    await writeFile(join(repository, 'probe-cli'), 'janela fechada');
    assert.equal(await waitForFile(join(repository, 'cli-response')), 'janela fechada');
    await tray('tray-open-window');
    await visible(true);
    await active();
    assert.equal(await readFile(join(storage, 'execution.lock'), 'utf8'), lock);
    await release(repository);
  });

  it('B19 apresenta as três escolhas e cancelar preserva a execução', async () => {
    const repository = await register('CancelarSaida');
    await start(repository, 'exit-continuity');
    await tray('tray-quit');
    for (const title of ['Deixar rodando', 'Parar e aguardar', 'Cancelar']) {
      await expect(dialog().$(`button=${title}`)).toBeEnabled();
    }
    await dialog().$('button=Cancelar').click();
    await expect(dialog()).not.toExist();
    await active();
    assert.equal(await read(join(repository, 'cli-interrupted')), undefined);
    await release(repository);
  });

  it('B20 encerra o Desktop e preserva a CLI e a reserva para outros projetos', async () => {
    const repository = await register('Continuidade');
    const runId = await start(repository, 'exit-continuity');
    const lock = await readFile(join(storage, 'execution.lock'), 'utf8');
    await leaveRunning();
    await writeFile(join(repository, 'probe-cli'), 'desktop encerrado');
    assert.equal(await waitForFile(join(repository, 'cli-response')), 'desktop encerrado');
    assert.equal(await readFile(join(storage, 'execution.lock'), 'utf8'), lock);
    await browser.restartDesktop();
    await active();
    await open('Principal');
    await expect($('p=Já existe uma execução ativa.')).toBeDisplayed();
    await review('task', 'Outra tarefa');
    await expect(confirm()).toBeDisabled();
    await release(repository);
    await clearFixtureLock(runId);
  });

  it('B21 volta às escolhas quando o processo excede o prazo de parada', async () => {
    const repository = await register('PrazoSaida');
    const runId = await start(repository, 'timeout');
    try {
      await atomicWrite(join(repository, 'terminal-report.json'), report(runId, 'INTERRUPTED'));
      await tray('tray-quit');
      await dialog().$('button=Parar e aguardar').click();
      await expect($('dialog[open] [role=status]')).toBeDisplayed();
      await waitForFile(join(repository, 'cli-interrupted'));
      const alert = $('dialog[open] [role=alert]');
      await alert.waitForDisplayed({ timeout: 45_000 });
      await expect(alert).toHaveText('Resultado da parada não verificado.');
      await expect(dialog().$('button=Deixar rodando')).toBeEnabled();
      await dialog().$('button=Cancelar').click();
      await expect(dialog()).not.toExist();
      await active();
    } finally {
      await release(repository);
      await clearFixtureLock(runId);
      await browser.restartDesktop();
    }
  });

  it('B22 reabre e acompanha uma execução ainda ativa e verificável', async () => {
    const repository = await register('ReabrirAtiva');
    const runId = await start(repository, 'exit-continuity');
    await leaveRunning();
    await browser.restartDesktop();
    await $('h2=ReabrirAtiva').waitForDisplayed({ timeout: 30_000 });
    await active();
    assert.match(await readFile(join(storage, 'execution.lock'), 'utf8'), new RegExp(runId));
    await release(repository);
    await clearFixtureLock(runId);
  });

  it('B23 vincula resultados terminais à rodada reaberta sem código de saída', async () => {
    for (const [status, label] of [
      ['PASSED', 'Concluída'], ['FAILED', 'Reprovada'], ['INTERRUPTED', 'Interrompida'],
    ] as const) {
      const name = `Terminal${status}`;
      const repository = await register(name);
      const runId = await start(repository, 'exit-continuity');
      await leaveRunning();
      await atomicWrite(join(repository, '.harness', 'run_log.json'), report(runId, status));
      await release(repository);
      const state = await readFile(await profileFile(name, 'execution-state.yaml'), 'utf8');
      assert.match(state, /exit_code: null/);
      await browser.restartDesktop();
      const history = $('[aria-labelledby="reconciled-history"]');
      await expect(history.$('p')).toHaveText(`${runId} · ${label}`);
      await expect(history.$(`li=T002 · ${status}`)).toBeDisplayed();
      await expect($('p=Já existe uma execução ativa.')).not.toExist();
      await clearFixtureLock(runId);
    }
  });

  it('B24 exibe indisponibilidade com lock órfão até chegar um relatório válido', async () => {
    const repository = await register('ReabrirInconclusiva');
    const runId = await start(repository, 'exit-continuity');
    await leaveRunning();
    await release(repository);
    assert.match(await readFile(join(storage, 'execution.lock'), 'utf8'), new RegExp(runId));
    await atomicWrite(join(repository, '.harness', 'run_log.json'), '{ relatório ilegível');
    await browser.restartDesktop();
    await expect($('p=Estado da execução indisponível')).toBeDisplayed();
    await expect($('[aria-labelledby="reconciled-history"]')).not.toExist();
    await atomicWrite(join(repository, '.harness', 'run_log.json'), report(runId, 'PASSED'));
    await expect($('[aria-labelledby="reconciled-history"] p')).toHaveText(`${runId} · Concluída`);
  });

  it('B25 registra a plataforma nativa e valida pt-BR e a opção de inglês', async () => {
    assert.ok(['win32', 'linux'].includes(process.platform));
    await expect($('html')).toHaveAttribute('lang', 'pt-BR');
    await $('button=Preferências').click();
    await fill('section form select', 'en');
    await $('button=Salvar').click();
    await browser.waitUntil(async () => /language: en\b/.test(
      await read(join(storage, 'settings.yaml')) ?? '',
    ), { timeout: 30_000, timeoutMsg: 'A preferência de idioma não foi salva' });
    await browser.restartDesktop();
    await expect($('html')).toHaveAttribute('lang', 'en', { wait: 30_000 });
  });
});
