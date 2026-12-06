import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { createPopupWindow, desktop, errorKey, type ResumeOptions, type ResumeAction, type ResumeActionResult } from '../../ipc/client';

interface ReconciliationProps {
  options: ResumeOptions | null;
  onClose: () => void;
}

export function Reconciliation({ options, onClose }: ReconciliationProps) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [history, setHistory] = useState([]);

  useEffect(() => {
    if (options?.kind === 'ready_to_resume') {
      void desktop.listExecutionHistory(options.detail).then(setHistory).catch((err) => {
        console.error(err);
        setError(errorKey(err));
      });
    }
  }, [options]);

  async function act(callback: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await callback(); }
    finally { setBusy(false); }
  }

  const handleAction = async (action: ResumeAction) => {
    if (!options) return;
    
    let result: ResumeActionResult;
    
    switch (action) {
      case 'resume':
        result = await act(async () => {
          if (options.kind === 'recover') {
            // Recupera processo CLI ativo
            const procId = Number(options.detail.cli_pid);
            await desktop.prepareExecution({ project_id: options.detail.project_id });
            await desktop.startExecution(procId, {
              task: { id: options.detail.run_id },
            });
          } else if (options.kind === 'checkpoint') {
            // Retoma do checkpoint
            const lock = Number(options.detail.lock_pid);
            await desktop.prepareExecution({ project_id: options.detail.project_id });
            await desktop.startExecution(lock, {
              task: { id: options.detail.run_id },
            });
          } else {
            throw new Error('Tipo de opção não suportado');
          }
        });
        break;
        
      case 'discard':
        result = await act(async () => {
          // Elimina estado guardado e permite nova execução limpa
          await desktop.resumeExecution({ project_id: options.detail.project_id });
        });
        break;
        
      case 'cancel':
        result = await act(async () => {
          onClose();
        });
        return;
    }
    
    if (result?.success) {
      onClose();
    } else {
      setError(result?.message || t('reconciliation.error_default'));
    }
  };

  const getOptions = () => {
    if (!options) return [];
    
    switch (options.kind) {
      case 'recover':
        return [
          { id: 'resume', label: t('reconciliation.recover_label'), description: t('reconciliation.recover_description') },
          { id: 'discard', label: t('reconciliation.discard_label'), description: t('reconciliation.discard_description') },
          { id: 'cancel', label: t('reconciliation.cancel_label'), description: t('reconciliation.cancel_description_short') },
        ];
        
      case 'checkpoint':
        return [
          { id: 'resume', label: t('reconciliation.checkpoint_resume_label'), description: t('reconciliation.checkpoint_resume_description') },
          { id: 'discard', label: t('reconciliation.discard_label'), description: t('reconciliation.discard_description') },
          { id: 'cancel', label: t('reconciliation.cancel_label'), description: t('reconciliation.cancel_description_short') },
        ];
        
      case 'corrupted':
        return [
          { id: 'discard', label: t('reconciliation.corrupted_discard_label'), description: options.detail.reason },
          { id: 'cancel', label: t('reconciliation.cancel_label'), description: t('reconciliation.cancel_description_short') },
        ];
        
      case 'no_state':
        return [
          { id: 'resume', label: t('reconciliation.no_state_resume_label'), description: t('reconciliation.no_state_resume_description') },
        ];
        
      case 'ready_to_resume':
        return [
          { id: 'resume', label: t('reconciliation.ready_resume_label'), description: t('reconciliation.ready_resume_description') },
          { id: 'discard', label: t('reconciliation.discard_label'), description: t('reconciliation.discard_description') },
          { id: 'cancel', label: t('reconciliation.cancel_label'), description: t('reconciliation.cancel_description_short') },
        ];
        
      default:
        return [];
    }
  };

  const optionsList = getOptions();

  return (
    <div className="dialog-overlay" onClick={onClose}>
      <div className="dialog-window" onClick={(e) => e.stopPropagation()}>
        <header>
          <h2>{t('reconciliation.title')}</h2>
          <button onClick={onClose} className="close-btn" aria-label={t('action.close')}>×</button>
        </header>

        <div className="content">
          {options && (
            <>
              <section className="info">
                <h3>{t('reconciliation.info')}</h3>
                <p className="detail">{t(`reconciliation.detail.${options.kind}`, 'detalhes_desconhecidos')}</p>
                
                {options.kind === 'ready_to_resume' && history.length > 0 && (
                  <section className="history">
                    <h4>{t('reconciliation.history_title')}</h4>
                    <ul>
                      {history.map((item) => (
                        <li key={item.run_id}>
                          <span className="status status-{'active' in item.status ? 'active' : item.status}">
                            {item.status}
                          </span>
                          <span className="id">{item.run_id}</span>
                          {item.started_at && <span className="date"> - {new Date(item.started_at).toLocaleString('pt-BR')}</span>}
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </section>

              <section className="actions">
                <fieldset disabled={busy}>
                  {optionsList.map((opt) => (
                    <button
                      key={opt.id}
                      onClick={() => handleAction(opt.id as ResumeAction)}
                      className={opt.id === 'cancel' ? 'secondary danger' : ''}
                    >
                      {busy && <span className="spinner"></span>}
                      <span className="label">{opt.label}</span>
                      <p className="description">{opt.description}</p>
                    </button>
                  ))}
                </fieldset>
              </section>
            </>
          )}

          {error && <div role="alert" className="error-message">
            <h4>{t('reconciliation.error_heading')}</h4>
            <p>{error}</p>
            <button onClick={onClose}>{t('action.close')}</button>
          </div>}
        </div>

        <footer>
          {options && options.kind !== 'ready_to_resume' && (
            <small>{t('reconciliation.footer')}</small>
          )}
        </footer>
      </div>
    </div>
  );
}
