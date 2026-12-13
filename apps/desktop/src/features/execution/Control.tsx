import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type ExecutionStatus, type ProjectSummary } from '../../ipc/client';

export function hasExecutionEvidence(status: ExecutionStatus | null | undefined): status is ExecutionStatus {
  return Boolean(status?.runId && ['process', 'skill', 'execution_state', 'run_log', 'exit_code'].includes(status.evidenceSource)
    && status.state !== 'unavailable');
}

export function useExecutionQuery(query: () => Promise<ExecutionStatus | null>) {
  const [snapshot, setSnapshot] = useState<{ query: typeof query; status: ExecutionStatus | null }>();
  const sequence = useRef(0);
  const refresh = useCallback(() => {
    const request = ++sequence.current;
    return query().catch(() => null).then((status) => {
      if (request === sequence.current) setSnapshot({ query, status });
    });
  }, [query]);

  useEffect(() => {
    let disposed = false;
    let timer: number;
    let removeListener: (() => void) | undefined;
    let wasHidden = false;
    async function poll() {
      await refresh();
      if (!disposed) timer = window.setTimeout(() => void poll(), 2000);
    }
    void poll();
    void desktop.onTrayState(({ windowVisible }) => {
      if (disposed) return;
      if (windowVisible) {
        if (wasHidden) setSnapshot(undefined);
        void refresh();
      }
      wasHidden = !windowVisible;
    }).then((remove) => {
      if (disposed) remove();
      else removeListener = remove;
    }).catch(() => {});
    return () => {
      disposed = true;
      window.clearTimeout(timer);
      removeListener?.();
      ++sequence.current;
    };
  }, [refresh]);

  return [snapshot?.query === query ? snapshot.status : null, refresh] as const;
}

export function Control({ project, anotherActive, onExecutionChanged }: {
  project: ProjectSummary;
  anotherActive: boolean;
  onExecutionChanged: () => void;
}) {
  const { t } = useTranslation();
  const [resumeRun, setResumeRun] = useState<string | null>(null);
  const [busy, setBusy] = useState<'stop' | 'resume'>();
  const [feedback, setFeedback] = useState<{ key: string; details?: string | null; error?: string }>();
  const query = useCallback(async () => {
    const status = await desktop.getExecutionStatus(project.id);
    if (status?.projectId !== project.id || !hasExecutionEvidence(status)) return null;
    if (status.state === 'active') return status;
    const history = await desktop.listExecutionHistory(project.id).catch(() => []);
    const report = history.find((entry) => entry.projectId === status.projectId && entry.runId === status.runId
      && entry.state === status.state && hasExecutionEvidence(entry));
    return {
      ...status,
      currentTask: status.currentTask ?? report?.currentTask ?? null,
      currentPhase: status.currentPhase ?? report?.currentPhase ?? null,
      attempts: status.attempts ?? report?.attempts ?? null,
      results: status.results ?? report?.results ?? null,
    };
  }, [project.id]);
  const [status, refresh] = useExecutionQuery(query);
  const canStop = project.mode === 'cli' && status?.state === 'active' && status.evidenceSource === 'process';
  const canResume = project.mode === 'cli' && status?.state === 'interrupted' && !anotherActive;
  const confirmResume = Boolean(resumeRun && resumeRun === status?.runId);

  async function act(action: 'stop' | 'resume') {
    if (busy || (action === 'stop' ? !canStop : !canResume || !confirmResume)) return;
    setResumeRun(null);
    setBusy(action);
    setFeedback(undefined);
    try {
      if (action === 'stop') {
        const result = await desktop.stopExecution(project.id);
        const outcome = result.verified && result.outcome !== 'Unverified' ? result.outcome : 'Unverified';
        setFeedback({ key: `control.stop.${outcome}`, details: result.details });
      } else {
        const result = await desktop.resumeExecution(project.id);
        setFeedback({ key: result.verified ? 'control.resume.verified' : 'control.resume.unverified' });
      }
    } catch (error) {
      setFeedback({
        key: action === 'stop' ? 'control.stop.Unverified' : 'control.resume.unverified',
        error: errorKey(error),
      });
    } finally {
      setBusy(undefined);
      refresh();
      onExecutionChanged();
    }
  }

  const unavailable = t('control.unavailable');
  const task = status?.currentTask;
  return <section className="panel" aria-labelledby="execution-control">
    <h2 id="execution-control">{t('control.title')}</h2>
    <p>{t('control.state')} · {status ? t(`control.state.${status.state}`) : unavailable}</p>
    <dl>
      <dt>{t('control.task')}</dt>
      <dd>{task ? <>{task.taskId} · {task.taskTitle} · {t(`control.task.${task.state}`, { defaultValue: task.state })}</> : unavailable}</dd>
      <dt>{t('control.phase')}</dt>
      <dd>{status?.currentPhase ? t(`control.phase.${status.currentPhase}`, { defaultValue: status.currentPhase }) : unavailable}</dd>
      <dt>{t('control.attempts')}</dt>
      <dd>{status?.attempts?.length ? <ul>{status.attempts.map((attempt, index) =>
        <li key={index}>{attempt.attempt} · {t(attempt.passed ? 'control.attempt.passed' : 'control.attempt.failed')}
          {attempt.phase && <> · {t(`control.phase.${attempt.phase}`, { defaultValue: attempt.phase })}</>}
          {attempt.stageFailed && <> · {attempt.stageFailed}</>}</li>)}</ul> : unavailable}</dd>
      <dt>{t('control.results')}</dt>
      <dd>{status?.results?.length ? <ul>{status.results.map((result) =>
        <li key={result.taskId}>{result.taskId} · {result.status}</li>)}</ul> : unavailable}</dd>
    </dl>
    {canStop && <button disabled={Boolean(busy)} onClick={() => void act('stop')}>{t('control.stop')}</button>}
    {canResume && (confirmResume ? <div>
      <p>{t('control.resume.prompt')}</p>
      <button onClick={() => void act('resume')}>{t('control.resume.confirm')}</button>
      <button className="secondary" onClick={() => setResumeRun(null)}>{t('action.cancel')}</button>
    </div> : <button disabled={Boolean(busy)} onClick={() => setResumeRun(status.runId)}>{t('control.resume')}</button>)}
    {busy && <p role="status">{t(`control.wait.${busy}`)}</p>}
    {feedback && <p className="notice" role="status">{t(feedback.key)}
      {feedback.details && <> {feedback.details}</>}
      {feedback.error && <> {t(feedback.error)}</>}
    </p>}
  </section>;
}
