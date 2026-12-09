import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

const secret = 't016-private-token';
const runId = '20261206T120000000000Z-0123456789abcdef0123456789abcdef';

async function invoke(command, args = {}) {
  // Nest the IPC result so WebDriver does not interpret its `error` as a protocol error.
  const { response } = await browser.execute(async (command, args) => {
    try {
      const value = await window.__TAURI_INTERNALS__.invoke(command, args);
      return { response: { ok: true, value } };
    } catch (error) {
      return { response: { ok: false, error } };
    }
  }, command, args);
  assert.ok(!JSON.stringify(response).includes(secret), `${command} expôs um segredo`);
  return response;
}

async function query(command, args) {
  const response = await invoke(command, args);
  assert.equal(response.ok, true, `${command}: ${JSON.stringify(response.error)}`);
  return response.value;
}

function assertStatus(status, projectId, state, expectedRunId) {
  assert.equal(status.projectId, projectId);
  assert.equal(status.runId, expectedRunId);
  assert.equal(status.state, state);
  assert.equal(typeof status.evidenceSource, 'string');
  for (const field of ['project_id', 'run_id', 'current_task', 'current_phase', 'evidence_source']) {
    assert.ok(!Object.hasOwn(status, field), `Campo IPC fora do contrato: ${field}`);
  }
}

describe('T016 consulta execuções pelo IPC nativo', () => {
  it('distingue atividade, histórico terminal e ausência de evidência', async () => {
    const root = process.env.EVOHARNESS_DESKTOP_E2E_ROOT;
    assert.ok(root);
    const repo = join(root, 'project-t016');
    execFileSync('git', ['init', '--quiet', repo]);
    const { id: projectId } = await query('register_project', {
      input: { name: 'Projeto T016', path: repo, mode: 'skill' },
    });
    const project = { projectId };
    const limited = { projectId, limit: 1 };

    const unavailable = await query('get_execution_status', project);
    assertStatus(unavailable, projectId, 'unavailable', null);
    for (const field of ['currentTask', 'currentPhase', 'attempts', 'results']) {
      assert.equal(unavailable[field], null, `${field} sem evidência`);
    }
    assert.equal(await query('get_active_execution'), null);
    assert.deepEqual(await query('list_execution_history', project), []);

    const document = join(root, 'EvoHarness', 'Desktop', 'projects', projectId, 'project.yaml');
    const yaml = await readFile(document, 'utf8');
    const volume = yaml.match(/^\s+volume: (\d+)\s*$/m)?.[1];
    const file = yaml.match(/^\s+file: (\d+)\s*$/m)?.[1];
    assert.ok(volume && file, 'Identidade do repositório cadastrado');
    const harness = join(repo, '.harness');
    await mkdir(harness, { recursive: true });
    const now = Date.now();
    const observed = new Date(now - 1000).toISOString();
    // Preserve the full u64 repository identifiers when writing the evidence.
    async function publishSkillState(state) {
      const evidence = JSON.stringify({
        contract_version: 1,
        source: 'evoharness-skill',
        run_id: runId,
        state,
        observed_at: observed,
        valid_until: new Date(now + 60_000).toISOString(),
      });
      await writeFile(
        join(harness, 'desktop-skill-state.json'),
        `${evidence.slice(0, -1)},"repository":{"volume":${volume},"file":${file}}}`,
      );
    }

    await publishSkillState('running');
    assertStatus(await query('get_execution_status', project), projectId, 'active', runId);
    const active = await query('get_active_execution');
    assert.equal(active.projectId, projectId);
    assert.equal(active.runId, runId);
    assert.deepEqual(await query('list_execution_history', limited), []);

    const report = JSON.stringify({
      schema_version: 1,
      run_id: runId,
      timestamp_utc: observed,
      config: { agent_cmd: `agent --token ${secret}` },
      summary: { total_tasks: 1, passed_tasks: 1, total_attempts: 1 },
      results: [{
        task_id: 'T001',
        status: 'PASSED',
        attempts: [{ attempt: 1, passed: true, phase: 'implementation' }],
      }],
    });
    const runs = join(harness, 'runs');
    await mkdir(runs);
    await writeFile(join(runs, `${runId}.json`), report);
    await writeFile(join(harness, 'run_log.json'), report);
    await publishSkillState('completed');
    assert.equal(await query('get_active_execution'), null);
    assertStatus(await query('get_execution_status', project), projectId, 'completed', runId);
    const history = await query('list_execution_history', limited);
    assert.ok(Array.isArray(history));
    assert.equal(history.length, 1);
    assertStatus(history[0], projectId, 'completed', runId);
  });

  it('retorna erro público para consultas com ID de projeto inválido', async () => {
    for (const command of ['get_execution_status', 'list_execution_history']) {
      const response = await invoke(command, { projectId: secret });
      assert.equal(response.ok, false, `${command} aceitou o ID inválido`);
      const { code, messageKey, retryable, field, ...extra } = response.error;
      assert.match(code, /^[a-z]+(?:_[a-z]+)*$/);
      assert.equal(messageKey, `error.${code}`);
      assert.equal(typeof retryable, 'boolean');
      if (field !== undefined) assert.equal(typeof field, 'string');
      assert.deepEqual(extra, {});
    }
  });
});
