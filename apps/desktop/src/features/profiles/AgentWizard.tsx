import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { desktop, errorKey, type AgentForm, type AgentOptions, type AgentQuestion } from '../../ipc/client';

export function navigation(questions: AgentQuestion[], values: Record<string,string>) {
  const answers: Record<string,string> = {};
  const steps = questions.filter(q => {
    if (!Object.entries(q.when).every(([key,value]) => answers[key] === value)) return false;
    answers[q.id] = values[q.id] ?? q.default;
    return true;
  });
  return { steps, answers };
}

export function AgentWizard({projectId}: {projectId:string}) {
  const { t, i18n } = useTranslation();
  const [form,setForm] = useState<AgentForm>();
  const [result,setResult] = useState<AgentForm>();
  const [values,setValues] = useState<Record<string,string>>({});
  const [index,setIndex] = useState(0);
  const [saved,setSaved] = useState(false);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState('');
  const {steps,answers} = navigation(form?.questions ?? [],values);
  const q = steps[index];
  function cancel() {
    setSaved(false); setValues({}); setIndex(0); setForm(undefined); setResult(undefined); setError('');
  }
  async function request(options:AgentOptions = {}) {
    setBusy(true); setError('');
    try {
      const data = await desktop.configureAgents(projectId,i18n.language,options);
      if (data.contract_version !== 1) { setError('agents.upgrade'); return; }
      if (options.apply) setSaved(true);
      if (options.answers || options.check) setResult(data);
      else setForm(data);
    } catch(e) {
      const key = errorKey(e);
      setError(key === 'error.cli_unusable' ? 'agents.upgrade' : key === 'error.proposal_invalid' ? 'agents.retry' : key);
    } finally { setBusy(false); }
  }
  return <section>
    {error && <p role="alert">{t(error)}</p>}
    <fieldset data-testid="agent-wizard" disabled={busy}>
      <legend>{t('agents.start')}</legend>
      {!form && !result && <button onClick={() => void request()}>{t('agents.start')}</button>}
      {form && q && !result && <>
        <p>{index+1} / {steps.length}</p>
        <label>{q.title}
          {Object.keys(q.options).length
            ? <select value={answers[q.id]} onChange={e=>setValues({...values,[q.id]:e.target.value})}>
                {Object.entries(q.options).map(([k,v])=><option key={k} value={k}>{v}</option>)}
              </select>
            : <input value={answers[q.id]} onChange={e=>setValues({...values,[q.id]:e.target.value})}/>}
        </label>
        <p>{q.help}</p>
        <p>{t('agents.current')} — {q.current || '—'} · {t('agents.default')} — {q.options[q.default] ?? q.default}</p>
        <button disabled={!index} onClick={()=>setIndex(index-1)}>{t('agents.back')}</button>
        {index+1 < steps.length
          ? <button onClick={()=>setIndex(index+1)}>{t('agents.next')}</button>
          : <button onClick={()=>void request({answers,revision:form.revision})}>{t('agents.preview')}</button>}
      </>}
      {result?.plan && <AgentPreview plan={result.plan}/>}
      {result?.plan && !saved && form && <>
        <button onClick={()=>setResult(undefined)}>{t('agents.back')}</button>
        {!!result.plan.files.length && <button onClick={()=>void request({answers,revision:result.revision,apply:true})}>{t('agents.apply')}</button>}
      </>}
      {saved && <p role="status">{t('agents.done')}</p>}
      {(!form || saved) && !result?.phases && <button className="secondary" onClick={()=>void request({check:true})}>{t('agents.check')}</button>}
      {result?.last_refusals?.map((event,i)=>
        <div className="agent-plan" key={i}>
          <strong>{event.task} · {event.phase} #{event.attempt} · {event.profile || '—'}</strong>
          <p>{event.count || 1} × {event.action} {event.path || '?'}</p>
          {event.rule && <code>{event.rule.action} {event.rule.resource} — {event.rule.effect}</code>}
          <p>{event.guidance}</p>
        </div>)}
      {result?.phases && Object.entries(result.phases).map(([role,row])=>
        <details key={role} open={!!row.issues.length}>
          <summary>{role} — {row.profile || '—'} {row.path}</summary>
          {row.issues.map(issue=><p key={issue}>{issue}</p>)}
          {row.rules?.map((rule,i)=><p key={i}><code>{rule.action} {rule.resource} — {rule.effect}</code> {rule.guidance}</p>)}
        </details>)}
      {(form || result) && <button className="secondary" onClick={cancel}>{t(saved || result?.phases ? 'agents.close' : 'action.cancel')}</button>}
    </fieldset>
  </section>;
}

export function AgentPreview({plan}: {plan:NonNullable<AgentForm['plan']>}) {
  const { t } = useTranslation();
  return <div className="agent-plan">
    <p>{plan.repo}</p>
    {Object.entries(plan.phases).map(([phase,row])=>
      <p key={phase}><strong>{phase}</strong> — <code>{row.command}</code> {plan.permissions[phase]}</p>)}
    <p>{plan.verify_suite || plan.detected_suite || plan.warning}</p>
    {!plan.files.length && <p>{t('agents.empty')}</p>}
    {plan.files.map(file=><div key={file.path}>
      <strong>{file.action} — {file.path}</strong>
      {Object.entries(file.fields).map(([key,change])=>
        <p key={key}>{key} — {change.before || '—'} → {change.after}</p>)}
    </div>)}
    {plan.backup && <p>Backup — {plan.backup}</p>}
  </div>;
}
