import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type AppState, type CatalogEntry } from './ipc/client';
import { Assistant } from './features/onboarding/Assistant';
import { Projects, ProjectDetails } from './features/projects/Projects';
import { Preferences, Profiles } from './features/profiles/Profiles';
import { Recovery } from './features/recovery/Recovery';
import './locales';
import './styles.css';

type View = 'projects' | 'settings' | 'recovery' | 'assistant' | 'project' | 'profiles';

export function App() {
  const { t, i18n } = useTranslation();
  const [state, setState] = useState<AppState>();
  const [projects, setProjects] = useState<CatalogEntry[]>([]);
  const [view, setView] = useState<View>('projects');
  const [selected, setSelected] = useState<string>();
  const [error, setError] = useState('');
  const [dismissed, setDismissed] = useState(false);
  const [removalPending, setRemovalPending] = useState<string[]>([]);
  const firstLoad = useRef(true);
  const refreshSequence = useRef(0);

  const refresh = useCallback(async () => {
    const sequence = ++refreshSequence.current;
    try {
      const next = await desktop.getAppState();
      const entries = next.initialAction === 'recover' ? [] : await desktop.listProjects();
      if (sequence !== refreshSequence.current) return;
      setError('');
      setState(next);
      setProjects(entries);
      void i18n.changeLanguage(next.language);
      document.documentElement.lang = next.language;
      if (firstLoad.current) {
        firstLoad.current = false;
        const only = entries.length === 1 ? entries[0] : undefined;
        if (only?.status === 'registered' && only.accessible) {
          setSelected(only.id);
          setView('project');
        }
      }
    } catch (error) {
      if (sequence === refreshSequence.current) setError(errorKey(error));
    }
  }, [i18n]);

  useEffect(() => {
    void refresh();
    let disposed = false;
    let removeListener: (() => void) | undefined;
    void desktop.onStateChanged(() => void refresh()).then((remove) => {
      if (disposed) remove();
      else removeListener = remove;
    }).catch(() => {});
    return () => { disposed = true; removeListener?.(); };
  }, [refresh]);

  const project = projects.find((entry) => entry.status === 'registered' && entry.id === selected);
  const current = project?.status === 'registered' ? project : undefined;
  const forceRecovery = state?.initialAction === 'recover';
  const firstProject = state?.initialAction === 'onboarding' && !projects.length;
  const showAssistant = view === 'assistant' || (!dismissed && firstProject && view !== 'settings' && view !== 'profiles' && view !== 'recovery');
  const open = (id: string) => { setSelected(id); setView('project'); };

  return (
    <main className="shell">
      <header className="top">
        <h1>EvoHarness Desktop</h1>
        <nav aria-label={t('nav.label')}>
          <button className="nav" aria-current={view === 'projects' ? 'page' : undefined} onClick={() => { setView('projects'); void refresh(); }}>{t('nav.projects')}</button>
          <button className="nav" aria-current={view === 'settings' ? 'page' : undefined} onClick={() => setView('settings')}>{t('nav.settings')}</button>
          <button className="nav" aria-current={view === 'recovery' ? 'page' : undefined} onClick={() => setView('recovery')}>{t('nav.recovery')}</button>
        </nav>
      </header>
      <div className="content">
        {error && <div role="alert" className="notice error">{t(error)} <button className="secondary" onClick={() => void refresh()}>{t('action.retry')}</button></div>}
        {removalPending.length > 0 && <p className="notice" role="status">{t('project.pending', { categories: removalPending.map((category) => t(`removal.${category}`)).join(', ') })}</p>}
        {state?.retentionWarning && <p className="notice" role="status">{t('status.retentionWarning')}</p>}
        {!state && !error && <p role="status">{t('status.loading')}</p>}
        {state && (forceRecovery || view === 'recovery' ? <Recovery futureSchema={state.futureSchema} refresh={() => void refresh()} />
          : showAssistant ? <Assistant settings={state} onRegistered={(registered) => { open(registered.id); void refresh(); }}
              onCancel={() => { setDismissed(true); setView('projects'); }} />
          : view === 'settings' ? <>
            <Preferences state={state} onSaved={() => void refresh()} />
            <button className="secondary" onClick={() => { setSelected(undefined); setView('profiles'); }}>{t('profile.global')}</button>
          </>
          : view === 'profiles' ? <Profiles project={current} refresh={() => void refresh()} />
          : view === 'project' && current ? <>
            <ProjectDetails key={current.id} project={current} refresh={() => void refresh()} onRemovalPending={setRemovalPending} onRemoved={() => {
              setDismissed(false); setRemovalPending([]); setSelected(undefined); setView('projects'); void refresh();
            }} />
            <button className="secondary" onClick={() => setView('profiles')}>{t('profile.title')}</button>
          </>
          : <Projects items={projects} open={open} add={() => setView('assistant')} refresh={() => void refresh()} onRemovalPending={setRemovalPending} />)}
      </div>
    </main>
  );
}
