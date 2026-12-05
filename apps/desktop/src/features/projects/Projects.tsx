import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type CatalogEntry, type Mode, type ProjectSummary, type RemovalPreview } from '../../ipc/client';

export function Projects({ items, open, add, refresh, onRemovalPending }: {
  items: CatalogEntry[];
  open: (id: string) => void;
  add: () => void;
  refresh: () => void;
  onRemovalPending: (categories: string[]) => void;
}) {
  const { t } = useTranslation();
  const [feedback, setFeedback] = useState('');
  return <section className="panel">
    <div className="section-head"><h2>{t('projects.title')}</h2><button onClick={add}>{t('projects.add')}</button></div>
    <ul className="items">
      {items.map((item) => <li className="item" key={item.id}>
        {item.status === 'registered' ? <>
          <div><strong>{item.name}</strong><br/><span className="muted">{item.path}</span><br/>
            <span>{t(`mode.${item.mode}`)}</span> · <span>{t(item.accessible ? 'project.accessible' : 'project.inaccessible')}</span> Â· {t(`activity.${item.activity.kind}`)}</div>
          <button className="secondary" onClick={() => open(item.id)}>{t('action.open')}</button>
        </> : <>
          <div><strong>{t(`projects.${item.status}`)}</strong><br/><small>{item.id}</small></div>
          {item.status === 'removal_pending' && <button className="secondary" onClick={() => {
            setFeedback('');
            void desktop.resumeProjectRemoval(item.id).then((result) => {
              onRemovalPending(result.pending);
              refresh();
            }).catch((error) => setFeedback(errorKey(error)));
          }}>{t('project.resume')}</button>}
        </>}
      </li>)}
    </ul>
    {feedback && <p className="error" role="alert">{t(feedback)}</p>}
  </section>;
}

export function ProjectDetails({ project, refresh, onRemoved, onRemovalPending }: {
  project: ProjectSummary;
  refresh: () => void;
  onRemovalPending: (categories: string[]) => void;
  onRemoved: () => void;
}) {
  const { t } = useTranslation();
  const [path, setPath] = useState('');
  const [mode, setMode] = useState(project.mode);
  const [preview, setPreview] = useState<RemovalPreview>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);

  async function act(callback: () => Promise<void>) {
    setBusy(true);
    setError('');
    setSaved(false);
    try { await callback(); }
    catch (error) { setError(errorKey(error)); }
    finally { setBusy(false); }
  }

  return <section className="panel">
    <h2>{project.name}</h2>
    <p className="path">{project.path}</p>
    <p>{t(project.accessible ? 'project.accessible' : 'project.inaccessible')}</p>
    {project.mode === 'skill' && <aside className="notice"><p>{t('assistant.skillNotice')}</p><p>{t('assistant.skillSetup')}</p></aside>}
    <p>{t(`activity.${project.activity.kind}`)} {project.activity.kind === 'historical' && t(`runState.${project.activity.state}`)} {project.activity.kind !== 'unavailable' && <code>{project.activity.runId}</code>}</p>
    <fieldset disabled={busy || !!preview}>
      <label>{t('project.newPath')}<input value={path} onChange={(event) => setPath(event.target.value)} /></label>
      <button className="secondary" disabled={!path.trim()} onClick={() => void act(async () => {
        await desktop.validateProjectPath(path.trim(), project.id);
        await desktop.updateProject(project.id, { kind: 'path', path: path.trim() }, project.revision);
        setPath(''); setSaved(true); refresh();
      })}>{t('project.changePath')}</button>
      <label>{t('project.mode')}<select value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
        <option value="cli">{t('mode.cli')}</option><option value="skill">{t('mode.skill')}</option>
      </select></label>
      <button className="secondary" disabled={mode === project.mode} onClick={() => void act(async () => {
        await desktop.updateProject(project.id, { kind: 'mode', mode }, project.revision);
        setSaved(true); refresh();
      })}>{t('project.changeMode')}</button>
      <button className="danger" onClick={() => void act(async () => setPreview(await desktop.previewProjectRemoval(project.id)))}>{t('project.remove')}</button>
    </fieldset>
    {preview && <div className="notice">
      <p>{t('project.removeReview', { name: preview.name })}</p>
      <ul>{preview.categories.map((category) => <li key={category}>{t(`removal.${category}`)}</li>)}</ul>
      <div className="row">
        <button className="danger" disabled={busy} onClick={() => void act(async () => {
          setPreview(undefined);
          const result = await desktop.confirmOperation(preview.proposalId);
          if (result.kind !== 'removal') return;
          if (result.complete) onRemoved();
          else { onRemovalPending(result.pending); refresh(); }
        })}>{t('project.confirmRemove')}</button>
        <button className="secondary" disabled={busy} onClick={() => void act(async () => {
          setPreview(undefined);
          await desktop.cancelOperation(preview.proposalId);
        })}>{t('action.cancel')}</button>
      </div>
    </div>}
    {saved && <p role="status">{t('status.saved')}</p>}
    {error && <p role="alert" className="error">{t(error)}</p>}
  </section>;
}
