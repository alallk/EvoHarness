import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, type ExitChoice } from '../../ipc/client';

export function ExitDialog() {
  const { t } = useTranslation();
  const dialog = useRef<HTMLDialogElement>(null);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let disposed = false;
    let unlisten: (() => void) | undefined;
    void desktop.onExitChoice(() => {
      const element = dialog.current;
      if (element && !element.open) {
        setError('');
        element.showModal();
      }
    }).then((remove) => {
      if (disposed) remove();
      else unlisten = remove;
    }).catch(() => {});
    return () => { disposed = true; unlisten?.(); };
  }, []);

  async function choose(choice: ExitChoice) {
    if (waiting) return;
    setWaiting(true);
    setError('');
    let exiting = false;
    try {
      const decision = await desktop.confirmExit(choice);
      exiting = decision === 'exiting';
      if (decision === 'cancelled') dialog.current?.close();
      if (decision === 'unverified') setError('control.stop.Unverified');
      if (decision === 'leave_running_failed') setError('exit.leaveRunningFailed');
    } catch {
      setError(choice === 'stop_and_wait' ? 'control.stop.Unverified' : 'exit.requestFailed');
    } finally {
      if (!exiting) setWaiting(false);
    }
  }

  return (
    <dialog ref={dialog} className="exit-dialog" aria-labelledby="exit-title" onCancel={(event) => {
      event.preventDefault();
      void choose('cancel');
    }}>
      <h2 id="exit-title">{t('exit.title')}</h2>
      {waiting && <p role="status">{t('exit.waiting')}</p>}
      {error && <p role="alert">{t(error)}</p>}
      <div className="row">
        <button type="button" disabled={waiting} onClick={() => void choose('leave_running')}>{t('exit.leaveRunning')}</button>
        <button type="button" disabled={waiting} onClick={() => void choose('stop_and_wait')}>{t('exit.stopAndWait')}</button>
        <button type="button" className="secondary" disabled={waiting} onClick={() => void choose('cancel')}>{t('action.cancel')}</button>
      </div>
    </dialog>
  );
}
