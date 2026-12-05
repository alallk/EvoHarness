import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type ExportPreview, type ImportPreview, type ProfileScope } from '../../ipc/client';

type Pending = { kind: 'import'; preview: ImportPreview } | { kind: 'export'; preview: ExportPreview };

export function Transfer({ scope, projectId, refresh }: { scope: ProfileScope; projectId?: string; refresh: () => void }) {
  const { t } = useTranslation();
  const [target, setTarget] = useState<ProfileScope>(scope);
  const [path, setPath] = useState('');
  const [includeSecrets, setIncludeSecrets] = useState(false);
  const [pending, setPending] = useState<Pending>();
  const [feedback, setFeedback] = useState('');
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);

  async function act(callback: () => Promise<void>) {
    setBusy(true);
    setFeedback('');
    try { await callback(); }
    catch (error) { setError(true); setFeedback(errorKey(error)); }
    finally { setBusy(false); }
  }

  const previewImport = () => act(async () => setPending({ kind: 'import', preview: await desktop.previewProfileImport(path.trim(), target) }));
  const previewExport = () => act(async () => setPending({ kind: 'export', preview: await desktop.previewProfileExport(path.trim(), target, includeSecrets) }));

  return (
    <section className="panel">
      <h3>{t('transfer.title')}</h3>
      <fieldset disabled={busy || !!pending}>
        {projectId && <label>{t('transfer.target')}<select value={target.kind} onChange={(event) => setTarget(event.target.value === 'project' ? { kind: 'project', projectId } : { kind: 'global' })}>
          <option value="global">{t('profile.global')}</option>
          <option value="project">{t('profile.local')}</option>
        </select></label>}
        <label>{t('transfer.path')}<input id="transfer-path" value={path} onChange={(event) => setPath(event.target.value)} /></label>
        <label className="check"><input id="transfer-include-secrets" type="checkbox" checked={includeSecrets} onChange={(event) => setIncludeSecrets(event.target.checked)} />{t('transfer.includeSecrets')}</label>
        <div className="row">
          <button className="secondary" disabled={!path.trim()} onClick={previewImport}>{t('transfer.import')}</button>
          <button className="secondary" disabled={!path.trim()} onClick={previewExport}>{t('transfer.export')}</button>
        </div>
      </fieldset>
      {pending && (
        <div className="notice" role="group" aria-label={t('transfer.review')}>
          <h4>{t('transfer.review')}</h4>
          <p>{t(target.kind === 'global' ? 'profile.global' : 'profile.local')} · {pending.kind === 'export' ? pending.preview.destination : path}</p>
          {pending.kind === 'import' ? <>
            <p>{t(pending.preview.replacesProfile ? 'transfer.replaceProfile' : 'transfer.createProfile')}</p>
            <p>{t('transfer.changedOptions', { keys: pending.preview.changedOptions.join(', ') || 'â€”' })}</p>
            <p>{t('transfer.changedSecrets', { keys: pending.preview.changedSecrets.join(', ') || 'â€”' })}</p>
            <p>{t('transfer.inactiveOptions', { keys: pending.preview.inactiveOptions.join(', ') || 'â€”' })}</p>
          </> : <>
            <p>{t('transfer.version', { version: pending.preview.version })}</p>
            {pending.preview.replacesFile && <p>{t('transfer.replaceFile')}</p>}
            {pending.preview.includesSecrets && <p className="error">{t('transfer.secretWarning')}</p>}
          </>}
          <div className="row">
            <button disabled={busy} onClick={() => void act(async () => {
              setPending(undefined);
              await desktop.confirmOperation(pending.preview.proposalId);
              setError(false);
              setFeedback('transfer.complete');
              refresh();
            })}>{t(pending.kind === 'export' && pending.preview.includesSecrets ? 'transfer.confirmSecrets' : 'action.confirm')}</button>
            <button className="secondary" disabled={busy} onClick={() => void act(async () => {
              setPending(undefined);
              await desktop.cancelOperation(pending.preview.proposalId);
            })}>{t('action.cancel')}</button>
          </div>
        </div>
      )}
      {feedback && <p role={error ? 'alert' : 'status'} className={error ? 'error' : ''}>{t(feedback)}</p>}
    </section>
  );
}
