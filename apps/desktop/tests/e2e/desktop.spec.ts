import { $, $$, browser, expect } from '@wdio/globals';
import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { mkdtemp, mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';

// Use native value setters and DOM events so the fixture works across WebViews.
async function inputValue(selector: string, value: string, index = 0) {
  const assigned = await browser.execute((selector, index, value) => {
    const element = document.querySelectorAll<HTMLInputElement | HTMLSelectElement>(selector)[index];
    if (!element) return false;
    if (element instanceof HTMLSelectElement) {
      element.value = value;
      element.dispatchEvent(new Event('change', { bubbles: true }));
    } else {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(element, value);
      element.dispatchEvent(new Event('input', { bubbles: true }));
    }
    return true;
  }, selector, index, value);
  assert.ok(assigned, 'Could not set the selected control');
}

describe('Cadastro e perfis locais', () => {
  it('cadastra por Skill, preserva repositório, alterna perfis e confirma remoção', async function () {
    this.timeout(90_000);
    const scratch = await mkdtemp(join(tmpdir(), 'evo-desktop-journey-'));
    const repository = join(scratch, 'project');
    const moved = join(scratch, 'moved');
    execFileSync('git', ['init', '-q', repository]);
    try {
      await expect($('#project-name')).toBeDisplayed();
      await inputValue('#project-name', 'Projeto nativo');
      await inputValue('#project-path', repository);
      await inputValue('#project-mode', 'skill');
      await $('#register-project').click();
      await browser.waitUntil(async () => await $('h2=Projeto nativo').isExisting() || await $('[role="alert"]').isExisting());
      const alert = $('[role="alert"]');
      if (await alert.isExisting()) throw new Error(await alert.getText());
      await expect($('h2=Projeto nativo')).toBeDisplayed();

      await $('button=Perfil efetivo').click();
      await inputValue('select', 'local');
      await expect($('select')).toHaveValue('local');
      await $('#profile-field').waitForExist();
      await inputValue('#profile-field', 'token');
      await $('#profile-secret').click();
      await expect($('#profile-value')).toHaveAttribute('type', 'password');
      await inputValue('#profile-value', 'native-secret-sentinel');
      await $('#save-profile').click();
      await expect($('span=Segredo armazenado')).toBeDisplayed();
      assert.ok(!(await $('body').getText()).includes('native-secret-sentinel'));

      await $('#profile-secret').click();
      await inputValue('#profile-field', 'max_retries');
      await inputValue('#profile-value', '3');
      await $('#save-profile').click();
      await expect($('strong=max_retries')).toBeDisplayed();

      const exportFile = join(scratch, 'export.yaml');
      await inputValue('#transfer-path', exportFile);
      await $('button=Revisar exportação').click();
      await $('button=Confirmar').click();
      await expect($('p=Transferência concluída.')).toBeDisplayed();
      assert.doesNotMatch(await readFile(exportFile, 'utf8'), /native-secret-sentinel/);
      await $('#transfer-include-secrets').click();
      await $('button=Revisar exportação').click();
      await expect($('button=Confirmar exportação com segredos')).toBeDisplayed();
      await $('button=Cancelar').click();
      assert.doesNotMatch(await readFile(exportFile, 'utf8'), /native-secret-sentinel/);

      await inputValue('select', 'global');
      await expect($('select')).toHaveValue('global');
      await browser.refresh();
      await expect($('h2=Projeto nativo')).toBeDisplayed();
      await $('button=Perfil efetivo').click();
      await inputValue('select', 'local');
      await expect($('span=Segredo armazenado')).toBeDisplayed();
      const transfer = $('//section[.//input[@id="transfer-path"]]');
      await expect(transfer.$('select')).toHaveValue('project');

      const retries = $('//li[.//strong[text()="max_retries"]]//code');
      await expect(retries).toHaveText('3');

      const exportedProfile = await readFile(exportFile, 'utf8');
      assert.match(exportedProfile, /value: 3\b/);
      const validFile = join(scratch, 'import.yaml');
      await writeFile(validFile, exportedProfile.replace(/value: 3\b/, 'value: 5'), 'utf8');
      await inputValue('#transfer-path', validFile);
      await expect($('#transfer-path')).toHaveValue(validFile);
      await $('button=Revisar importação').click();
      await expect($('p=Opções alteradas: max_retries')).toBeDisplayed();
      await expect(retries).toHaveText('3');
      await $('button=Confirmar').click();
      await expect($('p=Transferência concluída.')).toBeDisplayed();
      await expect(retries).toHaveText('5');

      await browser.restartDesktop();
      await expect($('h2=Projeto nativo')).toBeDisplayed();
      await $('button=Perfil efetivo').click();
      await expect($('select')).toHaveValue('local');
      const reopenedRetries = $('//li[.//strong[text()="max_retries"]]//code');
      await expect(reopenedRetries).toHaveText('5');

      const invalidFile = join(scratch, 'invalid.yaml');
      await writeFile(invalidFile, 'invalid: [', 'utf8');
      await inputValue('#transfer-path', invalidFile);
      await $('button=Revisar importação').click();
      await expect($('p=O documento não atende ao esquema esperado.')).toBeDisplayed();
      await expect(reopenedRetries).toHaveText('5');

      for (let attempt = 0; ; attempt++) {
        try {
          await rename(repository, moved);
          break;
        } catch (error) {
          const code = (error as NodeJS.ErrnoException).code;
          if ((code !== 'EBUSY' && code !== 'EPERM') || attempt >= 20) throw error;
          await delay(100);
        }
      }
      await $('button=Projetos').click();
      await expect($('span=Repositório inacessível ou identidade indisponível')).toBeDisplayed();
      await $('button=Abrir').click();
      await inputValue('input', moved);
      await $('button=Atualizar caminho').click();
      await expect($('p=Repositório acessível')).toBeDisplayed();

      await $('button=Revisar remoção').click();
      await $('button=Cancelar').click();
      await expect($('h2=Projeto nativo')).toBeDisplayed();
      await $('button=Revisar remoção').click();
      await $('button=Confirmar remoção').click();
      await expect($('#project-name')).toBeDisplayed();
      assert.match(await readFile(join(moved, '.git', 'HEAD'), 'utf8'), /ref:/);
      assert.doesNotMatch(await readFile(exportFile, 'utf8'), /native-secret-sentinel/);
      await assert.rejects(readFile(join(moved, '.harness', 'config.yaml'), 'utf8'), { code: 'ENOENT' });

      await $('button=Preferências').click();
      await inputValue('select', 'en');
      await $('button=Salvar').click();
      await expect($('h2=Local preferences')).toBeDisplayed();
      await browser.refresh();
      await expect($('h2=Register a project')).toBeDisplayed();
    } finally {
      await rm(scratch, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
    }
  });

  it('restaura configuração corrompida somente após escolher um backup válido', async function () {
    this.timeout(60_000);
    const root = process.env.EVOHARNESS_DESKTOP_E2E_ROOT;
    if (!root) throw new Error('A raiz isolada não foi propagada ao runner');
    const storage = join(root, 'EvoHarness', 'Desktop');
    const backupDir = join(storage, 'backups', 'global', 'settings');
    await mkdir(backupDir, { recursive: true });
    await writeFile(join(backupDir, '1000000000-fixture.yaml'), [
      'kind: settings', 'schema_version: 1', 'data:', '  language: en', '  retention:',
      '    backup_limit: 10', '    history_days: 90', '  cli_path: null', '',
    ].join('\n'), 'utf8');
    const settings = join(storage, 'settings.yaml');
    await writeFile(settings, 'invalid: [', 'utf8');
    await browser.refresh();
    await expect($('h2=Recuperar dados locais')).toBeDisplayed();
    const issue = await $('select option:nth-child(2)').getAttribute('value');
    assert.ok(issue);
    await inputValue('select', issue);
    await browser.waitUntil(async () => (await $$('select').length) === 2);
    await $('select:nth-of-type(1)').waitForExist();
    const options = await $$('select');
    const selectedBackup = await options[1].$('option:nth-child(2)').getAttribute('value');
    assert.ok(selectedBackup);
    await inputValue('select', selectedBackup, 1);
    await $('button=Revisar restauração').click();
    assert.equal(await readFile(settings, 'utf8'), 'invalid: [');
    await $('button=Confirmar').click();
    await expect($('button=Preferences')).toBeDisplayed();
    assert.match(await readFile(settings, 'utf8'), /language: en/);
  });
  it('corrige CLI ausente e cadastra somente após inicialização verificada', async function () {
    this.timeout(60_000);
    const executable = process.env.EVOHARNESS_DESKTOP_TEST_CLI;
    if (!executable) this.skip();
    assert.ok(executable);
    const scratch = await mkdtemp(join(tmpdir(), 'evo-desktop-cli-'));
    const repository = join(scratch, 'project');
    execFileSync('git', ['init', '-q', repository]);
    try {
      await $('button=Projects').click();
      if (!(await $('#project-name').isExisting())) await $('button=Register another project').click();
      await $('#project-name').waitForExist();
      await inputValue('#project-name', 'CLI native project');
      await inputValue('#project-path', join(scratch, 'missing-project'));
      await $('#register-project').click();
      await $('[role="alert"]').waitForExist();

      await inputValue('#project-path', repository);
      await inputValue('#cli-path', join(scratch, process.platform === 'win32' ? 'missing.exe' : 'missing'));
      await $('#register-project').click();
      await expect($('p=The CLI was not found at the specified path or on the application PATH.')).toBeDisplayed();
      assert.ok(!(await $('h2=CLI native project').isExisting()));
      await assert.rejects(readFile(join(repository, '.harness', 'config.yaml')), { code: 'ENOENT' });

      await inputValue('#cli-path', executable);
      await $('#register-project').click();
      await expect($('h2=CLI native project')).toBeDisplayed();
      assert.match(await readFile(join(repository, '.harness', 'version.json'), 'utf8'), /"version": "0\.4\.0"/);
      assert.match(await readFile(join(repository, '.gitignore'), 'utf8'), /\.harness\//);

      const additional = join(scratch, 'additional');
      execFileSync('git', ['init', '-q', additional]);
      await $('button=Projects').click();
      await $('button=Register another project').click();
      await inputValue('#project-name', 'Another native project');
      await inputValue('#project-path', additional);
      await inputValue('#project-mode', 'skill');
      await $('#register-project').click();
      await expect($('h2=Another native project')).toBeDisplayed();
      await $('button=Projects').click();
      await expect($('strong=CLI native project')).toBeDisplayed();
      await expect($('strong=Another native project')).toBeDisplayed();
    } finally {
      await rm(scratch, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
    }
  });

});
