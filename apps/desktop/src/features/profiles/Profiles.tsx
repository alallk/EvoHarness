import { useEffect, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type AppState, type Language, type OptionValue, type ProfileChanges, type ProfileScope, type ProfileView, type ProjectSummary, type Scope, type SecretChange } from '../../ipc/client';
import { Transfer } from './Transfer';

export function Preferences({ state, onSaved }: { state: AppState; onSaved: () => void }) {
  const { t } = useTranslation();
  const [language, setLanguage] = useState(state.language);
  const [backup, setBackup] = useState(state.backupLimit?.toString() ?? '');
  const [history, setHistory] = useState(state.historyDays?.toString() ?? '');
  const [cliPath, setCliPath] = useState(state.cliPath ?? '');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    setError('');
    setBusy(true);
    setSaved(false);
    try {
      await desktop.saveSettings({ language, backupLimit: backup ? Number(backup) : null,
        historyDays: history ? Number(history) : null, cliPath: cliPath.trim() || null, revision: state.settingsRevision });
      setSaved(true);
      onSaved();
    } catch (error) { setError(errorKey(error)); }
    finally { setBusy(false); }
  }

  return <section className="panel">
    <h2>{t('settings.title')}</h2>
    <form onSubmit={save}>
      <fieldset disabled={busy}>
        <label>{t('settings.language')}<select value={language} onChange={(event) => setLanguage(event.target.value as Language)}>
          <option value="pt-BR">Português (Brasil)</option><option value="en">English</option>
        </select></label>
        <div className="columns">
          <label>{t('settings.backup')}<input type="number" min="1" max="4294967295" value={backup} onChange={(event) => setBackup(event.target.value)} /></label>
          <label>{t('settings.history')}<input type="number" min="1" max="4294967295" value={history} onChange={(event) => setHistory(event.target.value)} /></label>
        </div>
        <p>{t('settings.retentionHint')}</p>
        <label>{t('assistant.cliPath')}<input value={cliPath} onChange={(event) => setCliPath(event.target.value)} /></label>
        {error && <p role="alert" className="error">{t(error)}</p>}
        {saved && <p role="status">{t('status.saved')}</p>}
        <button type="submit">{t('action.save')}</button>
      </fieldset>
    </form>
  </section>;
}

export function Profiles({ project, refresh }: { project?: ProjectSummary; refresh: () => void }) {
  const { t } = useTranslation();
  const [profile, setProfile] = useState<ProfileView>();
  const [feedback, setFeedback] = useState('');
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState('');
  const [raw, setRaw] = useState('');
  const [secret, setSecret] = useState(false);
  const scope: ProfileScope = project?.scope === 'local' ? { kind: 'project', projectId: project.id } : { kind: 'global' };
  const scopeId = scope.kind === 'project' ? scope.projectId : '';
  const { id: projectId, scope: scopeValue } = project ?? {};
  const scopeKey = scopeId || 'global';

  useEffect(() => {
    let active = true;
    setProfile(undefined);
    setFeedback('');
    void desktop.getProfile(scopeId ? { kind: 'project', projectId: scopeId } : { kind: 'global' })
      .then((value) => { if (active) setProfile(value); })
      .catch((error) => { if (active) setFeedback(errorKey(error)); });
    return () => { active = false; };
  }, [scopeId, projectId, scopeValue]);

  async function mutate(changes: ProfileChanges) {
    if (!profile) return;
    setBusy(true);
    setFeedback('');
    setSaved(false);
    try {
      setProfile(await desktop.saveProfile(scope, profile.revision, changes));
      setSaved(true);
      setRaw('');
      setName('');
    } catch (error) { setFeedback(errorKey(error)); }
    finally { setBusy(false); }
  }

  async function updateScope(value: Scope) {
    if (!project) return;
    setBusy(true);
    setFeedback('');
    try {
      const result = await desktop.setProfileScope(project.id, value, project.revision);
      setProfile(result.profile);
      refresh();
    } catch (error) { setFeedback(errorKey(error)); }
    finally { setBusy(false); }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    const field = name.trim();
    if (!field) return;
    if (secret) {
      const change: SecretChange = { action: 'replace', value: raw };
      void mutate({ secrets: { [field]: change } });
    } else {
      try {
        const value = JSON.parse(raw) as OptionValue;
        void mutate({ options: { [field]: { value, active: profile?.options[field]?.active ?? false } } });
      } catch { setFeedback('error.invalid_option'); }
    }
  }

  return <>
    <section className="panel">
      <h2>{t('profile.title')}</h2>
      {project && <label>{t('profile.scope')}<select disabled={busy} value={project.scope} onChange={(event) => void updateScope(event.target.value as Scope)}>
        <option value="global">{t('profile.global')}</option><option value="local">{t('profile.local')}</option>
      </select></label>}
      {!project && <p>{t('profile.global')}</p>}
      <p className="notice">{t('profile.plaintext')}</p>
      {profile && <>
        <p>{t('transfer.version', { version: 1 })}</p>
        <ul className="items">
          {Object.entries(profile.options).map(([key, option]) => <li key={key} className="item">
            <div><strong>{key}</strong><br/><code>{JSON.stringify(option.value)}</code>{!option.active && <span className="muted"> · {t('profile.inactive')}</span>}</div>
            <button disabled={busy} className="secondary" onClick={() => { setName(key); setRaw(JSON.stringify(option.value)); setSecret(false); }}>{t('action.edit')}</button>
          </li>)}
          {Object.keys(profile.secrets).map((key) => <li key={key} className="item">
            <div><strong>{key}</strong><br/><span className="muted">{t('profile.secretStored')}</span></div>
            <div className="row">
              <button disabled={busy} className="secondary" onClick={() => { setName(key); setRaw(''); setSecret(true); }}>{t('action.edit')}</button>
              <button disabled={busy} className="secondary" onClick={() => void mutate({ secrets: { [key]: { action: 'clear' } } })}>{t('profile.clearSecret')}</button>
            </div>
          </li>)}
        </ul>
        <form onSubmit={save}>
          <fieldset disabled={busy}>
            <label>{t('profile.field')}<input id="profile-field" value={name} onChange={(event) => setName(event.target.value)} required /></label>
            <label className="check"><input id="profile-secret" type="checkbox" checked={secret} onChange={(event) => { setSecret(event.target.checked); setRaw(''); }} />{t('profile.secret')}</label>
            <label>{t(secret ? 'profile.secretValue' : 'profile.jsonValue')}<input id="profile-value" type={secret ? 'password' : 'text'} autoComplete="off" value={raw} onChange={(event) => setRaw(event.target.value)} required /></label>
            <button id="save-profile" type="submit">{t('action.save')}</button>
          </fieldset>
        </form>
      </>}
      {feedback && <p role="alert" className="error">{t(feedback)}</p>}
      {saved && <p role="status">{t('status.saved')}</p>}
    </section>
    {profile && <Transfer key={scopeKey} scope={scope} projectId={project?.id} refresh={() => void desktop.getProfile(scope).then(setProfile).catch((error) => setFeedback(errorKey(error)))} />}
  </>;
}
