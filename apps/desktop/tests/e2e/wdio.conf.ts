import { spawn, type ChildProcess } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { browser } from '@wdio/globals';

declare global {
  namespace WebdriverIO {
    interface Browser {
      restartDesktop(): Promise<void>;
      waitForDesktopExit(): Promise<void>;
    }
  }
}

const hostname = '127.0.0.1';
const port = Number(process.env.TAURI_WEBDRIVER_PORT ?? 4445);
const status = `http://${hostname}:${port}/status`;
const executable = process.platform === 'win32'
  ? 'evoharness-desktop.exe'
  : 'evoharness-desktop';
const binary = fileURLToPath(new URL(
  `../../src-tauri/target/e2e/debug/${executable}`,
  import.meta.url,
));

let app: ChildProcess | undefined;
let dataRoot: string | undefined;

async function getStatus() {
  return fetch(status, { signal: AbortSignal.timeout(1000) }).catch(() => undefined);
}

async function stopDesktop() {
  if (app?.pid && app.exitCode === null && app.signalCode === null) {
    const closed = once(app, 'close');
    app.kill();
    await closed;
  }
  app = undefined;
}

async function startDesktop() {
  if (await getStatus()) throw new Error(`Porta WebDriver ocupada: ${port}`);
  const child = spawn(binary, [], {
    env: {
      ...process.env,
      EVOHARNESS_DESKTOP_E2E_ROOT: dataRoot,
      TAURI_WEBDRIVER_PORT: String(port),
    },
    stdio: 'inherit',
  });
  app = child;
  await once(child, 'spawn');

  const deadline = Date.now() + 30_000;
  while (Date.now() < deadline && child.exitCode === null && child.signalCode === null) {
    const response = await getStatus();
    if (response?.ok && (await response.json().catch(() => undefined))?.value?.ready === true) return;
    await delay(200);
  }
  throw new Error('O WebDriver do EvoHarness Desktop não iniciou');
}

async function cleanup() {
  await stopDesktop();
  if (dataRoot) {
    await rm(dataRoot, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
    dataRoot = undefined;
  }
}

export const config: WebdriverIO.Config = {
  runner: 'local',
  logLevel: 'warn',
  hostname,
  port,
  path: '/',
  specs: ['./*.spec.ts'],
  maxInstances: 1,
  capabilities: [{ browserName: 'tauri' }],
  framework: 'mocha',
  reporters: ['spec'],
  mochaOpts: { timeout: 30_000 },

  async beforeSession() {
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      throw new Error('TAURI_WEBDRIVER_PORT precisa ser uma porta TCP válida');
    }
    dataRoot = await mkdtemp(join(tmpdir(), 'evoharness-e2e-'));
    process.env.EVOHARNESS_DESKTOP_E2E_ROOT = dataRoot;
    try {
      await startDesktop();
    } catch (error) {
      await cleanup();
      throw error;
    }
  },

  before() {
    browser.addCommand('waitForDesktopExit', async () => {
      const child = app;
      if (!child) throw new Error('Processo do Desktop indisponível');
      await browser.waitUntil(() => child.exitCode !== null || child.signalCode !== null,
        { timeout: 10_000, timeoutMsg: 'O processo do Desktop não encerrou' });
      if (child.exitCode !== 0) throw new Error(`Saída inesperada do Desktop: ${child.exitCode}`);
    });
    browser.addCommand('restartDesktop', async () => {
      await stopDesktop();
      await startDesktop();
      await browser.reloadSession();
    });
  },

  async afterSession() {
    await cleanup();
  },
};
