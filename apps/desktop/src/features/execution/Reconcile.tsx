import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, type ReconcileResult } from '../../ipc/client';
import { hasExecutionEvidence } from './Control';

export function Reconcile({ follow }: { follow: (projectId: string) => void }) {
  const { t } = useTranslation();
  const [result, setResult] = useState<ReconcileResult | null>();

  useEffect(() => {
    let disposed = false;
    let retry: number | undefined;

    async function check(onOpen: boolean) {
      const next = await desktop.checkExecutionOnReopen().catch(() => null);
      if (disposed) return;

      const status = next?.status;
      if (next?.classification === 'active_verifiable' && hasExecutionEvidence(status) && status.state === 'active') {
        setResult(next);
        if (onOpen) follow(status.projectId);
      } else if (next?.classification === 'terminal_verifiable' && hasExecutionEvidence(status)
        && ['completed', 'failed', 'interrupted'].includes(status.state)) {
        setResult(next);
      } else {
        setResult(null);
        retry = window.setTimeout(() => void check(false), 2000);
      }
    }

    void check(true);
    return () => {
      disposed = true;
      window.clearTimeout(retry);
    };
  }, [follow]);

  if (result === null) return <p className="notice" role="status">{t('reconcile.unavailable')}</p>;
  if (result?.classification !== 'terminal_verifiable' || !result.status) return null;

  const { status } = result;
  return <section className="panel" aria-labelledby="reconciled-history">
    <h2 id="reconciled-history">{t('reconcile.history')}</h2>
    <p>{status.runId} · {t(`control.state.${status.state}`)}</p>
    {status.results && status.results.length > 0 && <ul>{status.results.map((task) =>
      <li key={task.taskId}>{task.taskId} · {task.status}</li>)}</ul>}
  </section>;
}
