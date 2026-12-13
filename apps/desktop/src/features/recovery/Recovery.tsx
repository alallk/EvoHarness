import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type Backup, type Issue, type Proposal } from '../../ipc/client';

export function Recovery({ refresh, futureSchema }: { refresh: () => void; futureSchema: boolean }) {
  const { t } = useTranslation();
  const [issues, setIssues] = useState<Issue[]>([]);
  const [selected, setSelected] = useState('');
  const [backups, setBackups] = useState<Backup[]>([]);
  const [backup, setBackup] = useState('');
  const [preview, setPreview] = useState<Proposal>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [cycle, setCycle] = useState(0);

  useEffect(() => {
    void desktop.listRecoveryIssues().then(setIssues).catch((error) => setError(errorKey(error)));
  }, [cycle]);

  async function act(callback: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await callback(); }
    catch (error) { setError(errorKey(error)); }
    finally { setBusy(false); }
  }

  return <section className="panel">
    <h2>{t('recovery.title')}</h2>
    <p className="notice">{t('recovery.intro')}</p>
    {futureSchema && <p role="alert" className="error">{t('error.future_version')}</p>}
    {issues.length === 0 ? <p>{t('recovery.unavailable')}</p> : <fieldset disabled={busy || !!preview}>
      <label>{t('recovery.issue')}<select value={selected} onChange={(event) => {
        const id = event.target.value;
        setSelected(id); setBackup(''); setBackups([]);
        if (id) void act(async () => setBackups(await desktop.listRecoveryOptions(id)));
      }}>
        <option value="">{t('action.select')}</option>
        {issues.map((issue) => <option key={issue.id} value={issue.id}>{t(`document.${issue.kind}`)} {issue.projectId ?? ''}</option>)}
      </select></label>
      {selected && (backups.length ? <label>{t('recovery.backup')}<select value={backup} onChange={(event) => setBackup(event.target.value)}>
        <option value="">{t('action.select')}</option>
        {backups.map((item) => <option key={item.id} value={item.id}>{item.dateUtc}</option>)}
      </select></label> : <p>{t('recovery.noBackup')}</p>)}
      <button disabled={!backup} onClick={() => void act(async () => setPreview(await desktop.previewRestore(selected, backup)))}>{t('recovery.review')}</button>
    </fieldset>}
    {preview && <div className="notice">
      <p>{t('recovery.confirm')}</p>
      <div className="row">
        <button disabled={busy} onClick={() => void act(async () => {
          setPreview(undefined);
          await desktop.confirmOperation(preview.proposalId);
          setBackups([]); setSelected(''); setBackup(''); setCycle((value) => value + 1); refresh();
        })}>{t('action.confirm')}</button>
        <button className="secondary" disabled={busy} onClick={() => void act(async () => {
          setPreview(undefined); await desktop.cancelOperation(preview.proposalId);
        })}>{t('action.cancel')}</button>
      </div>
    </div>}
    {error && <p role="alert" className="error">{t(error)}</p>}
  </section>;
}
