import { useEffect, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type CliInspection, type ExecutionOverrides, type ExecutionPreparation, type ProjectSummary, type TaskSource } from '../../ipc/client';

const numericOptions = [
  { name: 'timeout_sec', key: 'timeout', flag: '--timeout' },
  { name: 'extend_timeout_sec', key: 'extendTimeout', flag: '--extend-timeout' },
  { name: 'task_delay_sec', key: 'taskDelay', flag: '--task-delay' },
] as const;

export function Preparation({ project, blocked, onExecutionChanged }: {
  project: ProjectSummary;
  blocked: boolean;
  onExecutionChanged: () => void;
}) {
  const { t } = useTranslation();
  const [cli, setCli] = useState<CliInspection>();
  const [source, setSource] = useState<TaskSource>({ kind: 'speckit' });
  const [values, setValues] = useState<Partial<Record<typeof numericOptions[number]['key'], string>>>({});
  const [calibration, setCalibration] = useState('');
  const [result, setResult] = useState<ExecutionPreparation>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [runId, setRunId] = useState('');

  useEffect(() => {
    let active = true;
    void desktop.inspectCli().then((inspection) => {
      if (active) setCli(inspection);
    }).catch(() => {});
    return () => { active = false; };
  }, []);

  function invalidate() {
    setResult(undefined);
    setError('');
  }

  const capabilities = cli?.kind === 'usable' ? cli.detail.capabilities : undefined;
  function compatible(capability: string, option: string) {
    return capabilities?.includes(capability) ?? Boolean(result?.summary.some((entry) =>
      entry.name === option && (entry.active || entry.inactiveReason === 'calibration_suspended')));
  }
  const hasCalibration = compatible('auto-calibration:1', 'auto_calibration');
  const hasDelay = compatible('task-delay:1', 'task_delay_sec');

  async function review(event: FormEvent) {
    event.preventDefault();
    invalidate();
    const overrides: ExecutionOverrides = {};
    for (const { key } of numericOptions) {
      if (key === 'taskDelay' && !hasDelay) continue;
      const raw = values[key];
      if (!raw) continue;
      const value = Number(raw);
      if (!Number.isSafeInteger(value) || value < 0) {
        setError('error.invalid_parameter');
        return;
      }
      overrides[key] = value;
    }
    if (hasCalibration && calibration) overrides.autoCalibration = calibration === 'true';

    setBusy(true);
    try {
      const [prepared, inspection] = await Promise.all([
        desktop.prepareExecution(project.id, overrides, source),
        desktop.inspectCli().catch(() => undefined),
      ]);
      if (prepared.projectId !== project.id) throw new Error();
      setCli(inspection);
      setResult(prepared);
    } catch (error) { setError(errorKey(error)); }
    finally { setBusy(false); }
  }

  async function confirm() {
    if (busy || blocked || !result?.preview || result.blockReason) return;
    setBusy(true);
    invalidate();
    try {
      const started = await desktop.startExecution(project.id, result.preparationId);
      setRunId(started.runId);
    } catch (error) { setError(errorKey(error)); }
    finally { setBusy(false); onExecutionChanged(); }
  }

  const block = result?.blockReason;
  const cliUnavailable = cli && cli.kind !== 'usable';
  const canConfirm = result?.preview && !block && !cliUnavailable;

  return <section className="panel" aria-labelledby="execution-preparation">
    <h2 id="execution-preparation">{t('execution.title')}</h2>
    <p>{t('profile.scope')} · {t(`profile.${project.scope}`)}</p>
    <form onSubmit={review} noValidate>
      <fieldset disabled={busy}>
        <label>{t('execution.task_source')}
          <select value={source.kind} onChange={(event) => {
            const kind = event.target.value as TaskSource['kind'];
            setSource(kind === 'speckit' ? { kind } : { kind, value: '' });
            invalidate();
          }}>
            <option value="speckit">Spec Kit</option>
            <option value="tasks_file">{t('execution.tasks_file')}</option>
            <option value="task">{t('execution.task')}</option>
          </select>
        </label>
        {source.kind !== 'speckit' && <label>{t(`execution.${source.kind}`)}
          <input value={source.value} onChange={(event) => {
            setSource({ ...source, value: event.target.value });
            invalidate();
          }} />
        </label>}
        {(cli?.kind === 'usable' || (!cli && result && !block)) && <>
          <div className="columns">
            {numericOptions.filter(({ key }) => key !== 'taskDelay' || hasDelay).map(({ key, flag, name }) =>
              <label key={key}><code>{flag}</code>
                <input type="number" step="1" min="0" value={values[key] ?? ''}
                  placeholder={t('execution.use_configuration')} onChange={(event) => {
                    setValues({ ...values, [key]: event.target.value });
                    invalidate();
                  }} />
                <small>{t(`execution.${name}`)}</small>
              </label>)}
          </div>
          {hasCalibration && <label><code>--auto-calibration / --no-auto-calibration</code>
            <select value={calibration} onChange={(event) => { setCalibration(event.target.value); invalidate(); }}>
              <option value="">{t('execution.use_configuration')}</option>
              <option value="true">{t('execution.enable')}</option>
              <option value="false">{t('execution.disable')}</option>
            </select>
            <small>{t('execution.auto_calibration')}</small>
          </label>}
        </>}
        <button type="submit">{t('execution.review')}</button>
      </fieldset>
    </form>
    {busy && <p role="status">{t('status.loading')}</p>}
    {runId && <p role="status">{t('execution.started', { runId })}</p>}
    {error && <p role="alert" className="notice error">{t(error)}</p>}
    {(block || cliUnavailable) && <p role="alert" className="notice error">
      {t(block?.code === 'cli_unusable' || !block ? 'execution.cli_unusable' : block.messageKey)}
      {block?.field && <> · {t(`execution.${block.field}`, { defaultValue: block.field })}</>}
    </p>}
    {result && <>
      <h3>{t('execution.summary')}</h3>
      <ul className="items">
        {result.summary.map((option) => <li className="item" key={option.name}>
          <div><strong>{option.displayLabel}</strong> · <code>{option.effectiveValue}</code><br />
            {t('execution.origin')} · {t(`execution.origin.${option.origin}`)}</div>
          <span>{t(option.forwarded ? 'execution.forwarded' : 'execution.not_forwarded')}
            {option.inactiveReason === 'unsupported_option' && <> · {t('execution.unsupported_option')}</>}</span>
        </li>)}
      </ul>
      {result.forwardedSummary.length > 0 && <details>
        <summary>{t('execution.forwarded_summary')}</summary>
        <ul>{result.forwardedSummary.map(({ name, flag, value }) => <li key={name}><code>{flag}</code> · {value}</li>)}</ul>
      </details>}
      {result.warnings.map(({ code, messageKey }) => <p key={code} className="notice">{t(messageKey)}</p>)}
      {canConfirm && <>
        <h3>{t('execution.preview')}</h3>
        <p className="notice"><code>{result.preview}</code></p>
        <button disabled={busy || blocked} onClick={() => void confirm()}>{t('execution.confirm')}</button>
      </>}
    </>}
  </section>;
}
