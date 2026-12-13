import { readFileSync } from 'node:fs';
import i18n from '../../apps/desktop/src/locales/index.ts';

const sources = [
  'App.tsx',
  'features/execution/Preparation.tsx',
  'features/execution/Control.tsx',
  'features/execution/ExitDialog.tsx',
  'features/execution/Reconcile.tsx',
];
const literalKeys = sources.flatMap((file) => {
  const source = readFileSync(new URL(`../../apps/desktop/src/${file}`, import.meta.url), 'utf8');
  return Array.from(source.matchAll(/\bt\(\s*['"]([\w.]+)['"]/g), ([, key]) => key);
});
// These keys are composed in the UI or supplied by execution IPC and run reports.
const dynamicKeys = {
  profile: ['global', 'local'],
  execution: [
    'timeout_sec', 'extend_timeout_sec', 'task_delay_sec',
    'forwarded', 'not_forwarded', 'calibration_suspended',
    'task_delay_between_tasks', 'task_delay_single_task', 'task_delay_disabled',
  ],
  'execution.origin': ['explicit', 'local_profile', 'global_profile', 'default'],
  error: [
    'invalid_parameter', 'missing_task_source', 'invalid_task_source', 'skill_mode',
    'execution_active', 'execution_unverified', 'execution_spawn',
  ],
  'control.state': ['active', 'completed', 'failed', 'interrupted'],
  'control.task': ['pending', 'running'],
  'control.phase': ['agent', 'validation', 'pause', 'implementation', 'test_first', 'diagnostic', 'internal_task'],
  'control.attempt': ['passed', 'failed'],
  'control.stop': ['TaskInterrupted', 'PauseInterrupted', 'Unverified'],
  'control.wait': ['stop', 'resume'],
  'control.resume': ['verified', 'unverified'],
  exit: ['leaveRunningFailed', 'requestFailed'],
};
const keys = [...new Set([
  ...literalKeys,
  ...Object.entries(dynamicKeys).flatMap(([prefix, suffixes]) =>
    suffixes.map((suffix) => `${prefix}.${suffix}`)),
])].sort();

test.each(['pt-BR', 'en'])('B25 resolves execution keys directly in %s', (language) => {
  const translate = i18n.getFixedT(language);
  const missing = keys.filter((key) => {
    const value = i18n.getResource(language, 'translation', key);
    return typeof value !== 'string' || !value.trim() || translate(key) === key;
  });
  expect(missing).toEqual([]);
});

test.each([
  ['pt-BR', [/pausa/i, /calibração/i, /parada segura/i, /histórico da execução/i]],
  ['en', [/pause/i, /calibration/i, /safe stop/i, /execution history/i]],
])('B25 localizes the new execution terms in %s', (language, terms) => {
  const translate = i18n.getFixedT(language);
  const termKeys = ['control.phase.pause', 'execution.auto_calibration', 'control.stop', 'reconcile.history'];
  termKeys.forEach((key, index) => expect(translate(key), key).toMatch(terms[index]));
});
