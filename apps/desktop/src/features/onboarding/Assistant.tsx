import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type AppState, type CliInspection, type Mode, type Project } from '../../ipc/client';

export function Assistant({ settings, onRegistered, onCancel }: {
  settings: AppState;
  onRegistered: (project: Project) => void;
  onCancel?: () => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState('');
  const [path, setPath] = useState('');
  const [mode, setMode] = useState<Mode>('cli');
  const [cliPath, setCliPath] = useState(settings.cliPath ?? '');
  const [inspection, setInspection] = useState<CliInspection>();
  const [validated, setValidated] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function act(operation: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await operation(); }
    catch (error) { setError(errorKey(error)); }
    finally { setBusy(false); }
  }

  async function checkCli() {
    const result = await desktop.inspectCli(cliPath.trim() || undefined, !cliPath.trim());
    setInspection(result);
    return result;
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void act(async () => {
      const result = await desktop.validateProjectPath(path.trim());
      setValidated(result.path);
      if (mode === 'cli') {
        const cli = await checkCli();
        if (cli.kind !== 'usable') return;
        if ((cliPath.trim() || null) !== settings.cliPath) {
          await desktop.saveSettings({
            language: settings.language, backupLimit: settings.backupLimit, historyDays: settings.historyDays,
            cliPath: cliPath.trim() || null, revision: settings.settingsRevision,
          });
        }
      }
      onRegistered(await desktop.registerProject({ name: name.trim(), path: result.path, mode }));
    });
  }

  return (
    <section className="panel">
      <h2>{t('assistant.title')}</h2>
      <p>{t('assistant.intro')}</p>
      <form onSubmit={submit}>
        <fieldset disabled={busy}>
          <label>{t('project.name')}<input id="project-name" required value={name} onChange={(event) => setName(event.target.value)} /></label>
          <label>{t('project.path')}<input id="project-path" required value={path} onChange={(event) => { setPath(event.target.value); setValidated(''); }} /></label>
          <div className="row">
            <button type="button" className="secondary" disabled={!path.trim()} onClick={() => void act(async () => setValidated((await desktop.validateProjectPath(path.trim())).path))}>{t('assistant.validate')}</button>
            {validated && <span role="status">{t('assistant.validPath')}</span>}
          </div>
          <label>{t('project.mode')}
            <select id="project-mode" value={mode} onChange={(event) => { setMode(event.target.value as Mode); setError(''); }}>
              <option value="cli">{t('mode.cli')}</option>
              <option value="skill">{t('mode.skill')}</option>
            </select>
          </label>
          {mode === 'skill' ? <aside className="notice"><p>{t('assistant.skillNotice')}</p><p>{t('assistant.skillSetup')}</p></aside> : (
            <>
              <label>{t('assistant.cliPath')}<input id="cli-path" value={cliPath} onChange={(event) => { setCliPath(event.target.value); setInspection(undefined); }} /></label>
              <button type="button" className="secondary" onClick={() => void act(async () => { await checkCli(); })}>{t('assistant.inspect')}</button>
              {inspection && <p role="status">{t(`cli.${inspection.kind}`, { version: inspection.kind === 'usable' ? inspection.detail.version : undefined })}</p>}
              {inspection?.kind === 'invocation_error' && <p>{t(`invocation.${inspection.detail}`)}</p>}
              {inspection && inspection.kind !== 'usable' && (
                <aside className="notice">
                  <p>{t('assistant.install')}</p>
                  <code>{inspection.installation.manualCommand}</code>
                </aside>
              )}
            </>
          )}
          {error && <p className="error" role="alert">{t(error)}</p>}
          <div className="row">
            <button id="register-project" type="submit">{t('assistant.register')}</button>
            {onCancel && <button type="button" className="secondary" onClick={onCancel}>{t('action.cancel')}</button>}
          </div>
        </fieldset>
      </form>
    </section>
  );
}
