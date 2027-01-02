"use strict";
const $ = id => document.getElementById(id);
let en = localStorage.lang === "en", data, selected, tick, timer, submit, connected=false;
const t=(pt,eng)=> en?eng:pt;
const el=(tag,text,cls="")=>{
  const node=document.createElement(tag);
  if(text!==undefined)node.textContent=text;
  node.className=cls;
  return node;
};
const btn=(text,fn,cls="")=>{
  const b=el("button",text,cls);
  b.type="button";b.onclick=()=>act(fn);
  return b;
};
function translate(){
  document.documentElement.lang=t("pt-BR","en");
  $("language").textContent=t("EN","PT");
  document.querySelectorAll("[data-en]").forEach(n=>{
    n.dataset.pt??=n.textContent;n.textContent=t(n.dataset.pt,n.dataset.en);
  });
}
function message(msg){
  clearTimeout(timer);
  $("toast").hidden=false;$("toast").textContent=msg;
  timer=setTimeout(()=>$("toast").hidden=true,4500);
}
function signed(active){
  $("workspace").hidden=!active;$("signin").hidden=active;$("exit").hidden=!active;
  if(!active){
    clearTimeout(tick);data=null;selected=null;$("account").textContent="";
    filters.clear();$("project-select").replaceChildren();$("questions").replaceChildren();$("details").replaceChildren();$("list").replaceChildren();$("modal").close();
    $("content").replaceChildren();submit=null;
  }
}
async function api(route,body){
  const r=await fetch("/v1/"+route,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
  if(r.status===401)signed(false);
  if(r.status===409){
    const {error:reason,issue}=await r.json();
    if(issue){
      const hints={
        complete:t("Todas as tarefas estão concluídas. Escolha outra fonte ou adicione uma tarefa pendente.","All tasks are complete. Choose another source or add a pending task."),
        no_tasks:t("Nenhuma tarefa reconhecida. Confira a fonte e inclua uma linha como - [ ] T001 Descrição.","No tasks found. Check the source and add a line like - [ ] T001 Description."),
        duplicate_task:t("ID repetido. Atribua um ID único a cada tarefa.","Duplicate ID. Give each task a unique ID."),
        unknown_dependency:t("Dependência desconhecida. Corrija a referência ou inclua a tarefa ausente.","Unknown dependency. Fix the reference or add the missing task."),
        cycle:t("Dependências circulares ou bloqueadas. Revise as relações entre as tarefas pendentes.","Circular or blocked dependencies. Review the links between pending tasks."),
        orphan:t("Item sem tarefa associada. Mova o item para a seção da tarefa.","Unassigned item. Move it under a task heading."),
        duplicate_field:t("Critério ou campo repetido. Mantenha uma única definição por tarefa.","Duplicate criterion or field. Keep one definition per task."),
        checkbox_format:t("Marcação inválida. Use - [ ] para pendente ou - [x] para concluída.","Invalid checkbox. Use - [ ] for pending or - [x] for complete."),
        encoding:t("Salve o checklist em UTF-8.","Save the checklist as UTF-8.")
      };
      if(hints[issue.kind])throw new Error([issue.line?t("Linha ","Line ")+issue.line:"",issue.tasks?.join(", "),hints[issue.kind]].filter(Boolean).join(" · "));
    }
    const messages={
      machine_busy:t("Já existe uma execução na máquina. Aguarde o término e revise a prévia.","Another run is active on this machine. Wait for it to finish and review the preview."),
      dirty_worktree:t("Execução bloqueada. Use git status no projeto e revise as alterações. Faça um commit ou use uma cópia limpa.","Run blocked. Check git status, review and commit changes or use a clean checkout."),
      git_unavailable:t("Confira a raiz do projeto, a branch e o acesso ao Git no servidor.","Check the project root, branch and Git access on the server."),
      resume_unavailable:t("A CLI não admite retomar este estado. Preserve o trabalho e revise o diário local.","Recovery unavailable. Preserve changes and review the local journal."),
      invalid_tasks_yaml:t("Confira o YAML e a lista tasks. Para checklists Markdown, use Spec Kit.","Check the YAML and tasks list. For Markdown checklists, use Spec Kit."),
      source_missing:t("Arquivo de tarefas indisponível. Confira o caminho cadastrado.","Task file unavailable. Check the registered path."),
      plan_empty:t("Nenhuma tarefa pendente nesta fonte.","No pending tasks in this source."),
      plan_invalid:t("Confira os IDs, o formato e as dependências do checklist.","Check the task IDs, formatting and dependencies."),
      plan_changed:t("A seleção da CLI divergiu do plano. Atualize a página e revise o lote.","CLI selection differs from the plan. Refresh and review the batch.")
    };
    if(messages[reason])throw new Error(messages[reason]);
  }
  if(!r.ok)throw new Error(({
    401:t("Confira seu usuário e senha ou entre novamente.","Check your credentials or sign in again."),
    404:t("Nenhum registro disponível ou acesso revogado.","No record available or access revoked."),
    409:t("Operação indisponível. Verifique a CLI, o projeto e a prévia.","Unavailable. Check the CLI, project and preview."),
    429:t("Aguarde antes de tentar novamente.","Wait before trying again.")
  })[r.status]||t("Solicitação recusada.","Request rejected."));
  return r.json();
}
async function act(fn){
  try{await fn()}catch(e){message(e.message)}
}
function dialog(title,nodes,fn,label=t("Confirmar","Confirm")){
  $("title").textContent=title;$("content").replaceChildren(...nodes);
  $("content").scrollTop=0;
  $("cancel").textContent=fn?t("Cancelar","Cancel"):t("Voltar","Back");
  $("accept").textContent=label;$("accept").hidden=!fn;
  $("accept").disabled=false;submit=fn;if(!$("modal").open)$("modal").showModal();
}
function field(label,items,value){
  const wrap=el("label",label),s=el("select");
  for(const [key,text] of Object.entries(items))s.add(new Option(text,key));
  if(value!==undefined)s.value=value;
  wrap.append(s);return [wrap,s];
}
function confirmAction(p,title,text,route,values){
  dialog(title,[el("p",text)],async()=>{
    await api(route,{project:p.id,...values,confirm:true});
    $("modal").close();await refresh();
  });
}
async function skills(p){
  const {revision,questions}=await api("skills",{project:p.id});
  const controls=questions.map(q=>{
    const [label,select]=field(q.title,q.options,q.current);
    label.append(el("small",q.help+" · "+t("Atual","Current")+" "+q.current));
    return {label,select};
  });
  function review(){
    const changes=questions.map((q,i)=>[q,controls[i].select.value]).filter(([q,v])=>q.current!==v);
    const answers=Object.fromEntries(questions.map((q,i)=>[q.id,controls[i].select.value]));
    return api("skills",{project:p.id,revision,answers}).then(()=>{
      const lines=changes.map(([q,v])=>el("p",q.title+" · "+q.options[q.current]+" → "+q.options[v]));
      if(!lines.length)lines.push(el("p",t("Sem mudanças de seleção.","Selection unchanged.")));
      dialog(t("Revisar skills","Review skills"),[...lines,btn(t("Voltar à seleção","Back to selection"),show)],async()=>{
        await api("skills",{project:p.id,revision,answers,confirm:true});
        $("modal").close();await refresh();
      },t("Aplicar","Apply"));
    });
  }
  function show(){
    const items=controls.map(x=>x.label);
    if(items.length===2)items.push(el("p",t("Sem skills no projeto. Adicione uma pasta com SKILL.md em .agents/skills/","No project skills. Add a folder with SKILL.md under .agents/skills/")));
    dialog("Skills",items,review,t("Revisar","Review"));
  }
  show();
}
async function languages(p){
  const {revision,questions}=await api("languages",{project:p.id});
  const fields=questions.map(q=>field(q.title,q.options,q.current));
  dialog(t("Idiomas","Languages"),fields.map(f=>f[0]),async()=>{
    const answers=Object.fromEntries(questions.map((q,i)=>[q.id,fields[i][1].value]));
    await api("languages",{project:p.id,revision,answers});
    confirmAction(p,t("Aplicar idiomas","Apply languages"),questions.map(q=>q.id+" "+q.current+" → "+answers[q.id]).join(" · "),"languages",{revision,answers});
  },t("Revisar","Review"));
}
async function reviewProfile(p,values){
  const plan=await api("profile",{project:p.id,...values});
  confirmAction(p,t("Confirmar perfil","Confirm profile")+" · "+plan.scope,
    JSON.stringify(plan.before)+" → "+JSON.stringify(plan.after),"profile",values);
}
function settings(p){
  const [s,scope]=field(t("Perfil ativo","Active profile"),{global:"Global",local:"Local"},p.scope);
  const [a,mode]=field(t("Modo deste projeto","Project mode"),{cli:"CLI",skill:"Skill"},p.settings.mode);
  const [b,batch]=field(t("Tarefas por lote do Spec Kit","Spec Kit batch size"),Object.fromEntries(Array.from({length:20},(_,i)=>[i+1,i+1])),p.settings.batch);
  const [d,notify]=field(t("Avisos de conclusão","Completion alerts"),{yes:t("Ativos","On"),no:t("Inativos","Off")},p.settings.notifications===false?"no":"yes");
  const tools=el("div",undefined,"tools");
  const upload=el("input");upload.type="file";upload.accept=".json";upload.hidden=true;
  upload.onchange=()=>act(async()=>{
    const file=upload.files[0];if(!file||file.size>4096)throw Error(t("Arquivo inválido","Invalid file"));
    const profile=JSON.parse(await file.text());
    await reviewProfile(p,{portable:profile,scope:scope.value});
  });
  tools.append(btn(t("Exportar","Export"),()=>{
    const link=el("a");link.download="profile.json";
    const {mode:projectMode,...portable}=p.settings;
    link.href=URL.createObjectURL(new Blob([JSON.stringify({version:1,options:portable})],{type:"application/json"}));
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }),upload,btn(t("Importar","Import"),()=>upload.click()),btn(t("Restaurar","Restore"),()=>reviewProfile(p,{scope:"restore"})));
  if("Notification" in window)tools.append(btn(t("Permitir notificações","Allow notifications"),()=>Notification.requestPermission()));
  scope.onchange=()=>{mode.disabled=batch.disabled=notify.disabled=scope.value!==p.scope};
  const policy=data.retention;
  if(policy)tools.append(el("p",policy.invalid?t("Retenção inválida. Limpeza suspensa.","Invalid retention. Cleanup paused."):
    t("Cópias de perfil · ","Profile backups · ")+(policy.backups||t("Todas","All"))+
    t(" / Dias de histórico · "," / History days · ")+(policy.days||t("Sem limite","Unlimited"))));
  dialog(t("Perfil","Profile")+" · "+p.id,[s,a,b,d,el("p",t("Proteja os arquivos locais e backups. Eles podem conter segredos em texto simples.","Protect local files and backups. They may contain plaintext secrets.")),tools],()=>{
    const options={mode:mode.value,batch:Number(batch.value),notifications:notify.value==="yes"};
    return reviewProfile(p,{scope:scope.value,options:scope.value===p.scope?options:{}});
  },t("Revisar","Review"));
}
async function learn(p){
  const {rules}=await api("learn",{project:p.id});
  const nodes=[];
  if(!rules.length)nodes.push(el("p",t("Sem propostas com evidência suficiente.","No proposals with sufficient evidence.")));
  for(const r of rules){
    const decision=r.active?"revoke":"approve";
    const title=r.active?t("Desativar","Deactivate"):t("Aprovar","Approve");
    const text=t(r.instruction,r.english);
    nodes.push(el("p",text),el("p",(r.phase||t("Todas as etapas","All phases"))+" · "+r.count+" "+t("ocorrências","occurrences")),
      btn(title,()=>confirmAction(p,title,text,"learn",{rule:r.id,decision})));
  }
  dialog(t("Aprendizado","Learning"),nodes);
}
async function recovery(p){
  const info=await api("recovery",{project:p.id});
  const sections=[];
  const line=(label,value)=>sections.push(el("strong",label),el("p",value||"—"));
  line(t("Último diário","Latest journal"),info.execution);
  line(t("Tarefa e fase","Task and phase"),[info.task,info.phase,info.failure].filter(Boolean).join(" · "));
  line(t("Último critério aprovado","Last passed criterion"),info.criterion);
  line(t("Commits integrados","Integrated commits"),Object.entries(info.integrated).map(([k,v])=>k+" · "+v).join(", "));
  line(t("Alterações locais no checklist","Local checklist changes"),info.checked.map(id=>id+" [ ] → [x]").join(", "));
  line(t("Cópia preservada","Preserved worktree"),[info.worktree,...info.preserved].filter(Boolean).join(" · "));
  let advice=t("Confira o diário e preserve as alterações locais antes de iniciar um lote de uma tarefa.","Check the journal and preserve local changes before starting a single task.");
  if(info.reason==="verify_with_cli")advice=t("Não faça commit antes de verificar a retomada pela CLI. ","Verify resume with the CLI before committing. ")+(info.authorized?t("Revise a fonte de retomada autorizada.","Review the authorized resume source."):t("Solicite a autorização local da fonte --resume.","Request local approval of a --resume source."));
  if(info.reason==="base_changed")advice=t("A branch ou o commit base mudou. A retomada parcial exige a base original. ","Partial resume requires the original branch and base. ")+advice;
  if(info.reason==="interrupted")advice=t("O estado interrompido não permite --resume direto. ","Interrupted state does not allow direct --resume. ")+advice;
  if(info.review_checklist)advice+=t(" Revise e registre somente as marcações já aprovadas antes do próximo lote."," Review and commit only approved checkmarks before another batch.");
  line(info.reason,advice);
  dialog(t("Recuperação","Recovery"),sections);
}
function diagnostics(){
  dialog(t("Diagnóstico","Diagnostics"),[el("p","Web "+data.backend+" · API v"+data.api+" · CLI "+data.cli.version),
    el("p",data.cli.capabilities.join(" · ")),
    el("p",t("Verifique a autorização local, o caminho e o arquivo .harness/config.yaml. No modo Skill, use o agente no projeto.","Check local permissions, project path and .harness/config.yaml. In Skill mode use the agent inside the project."))]);
}
function sourceLabel(name,kind){
  const label={speckit:"Spec Kit","tasks-file":t("Arquivo de tarefas","Task file"),task:t("Tarefa individual","Single task"),resume:t("Retomada","Resume")}[kind];
  const normalize=s=>s.toLowerCase().replace(/[-_ ]/g,"");
  return normalize(name)===normalize(label)?label:name+" · "+label;
}
async function preview(p,source,options={}){
  const plan=await api("preview",{project:p.id,source,options});
  const card=el("section",undefined,"plan");
  card.append(el("strong",t("Projeto ","Project ")+p.id),el("p",t("Fonte ","Source ")+sourceLabel(plan.source,plan.kind)));
  const resume=plan.kind==="resume";
  const count=plan.tasks.length;
  card.append(el("h3",resume?t("Execução a retomar","Run to resume"):
    count===1?t("1 tarefa","1 task"):count+t(" tarefas em ordem de execução"," tasks in execution order")));
  const list=el("ol");
  const items=plan.items.length?plan.items:plan.tasks.map(id=>({id}));
  for(const item of items){
    const row=el("li");
    row.append(el("span",item.id,"badge"));
    if(item.title)row.append(el("strong",item.title));
    if(item.dependencies)row.append(el("p",item.dependencies.length?
      t("Depende de ","Depends on ")+item.dependencies.join(", "):t("Sem dependências no lote","No dependencies in this batch")));
    list.append(row);
  }
  card.append(list);
  if(plan.kind==="speckit")card.append(el("p",t("Parar na primeira falha","Stop on first failure")));
  const details=el("details");
  details.append(el("summary",t("Detalhes da CLI","CLI details")),
    el("code",plan.command.join(" ")),
    el("p",t("O cadastro define o projeto e a fonte. A Web fixa isolamento Git e execução sem terminal. Caminhos e integrações ficam ocultos.","Registration sets project and source. Git isolation and unattended mode are required. Paths and integrations are hidden.")));
  if(plan.command.includes("--questions"))details.append(el("p",t("O servidor habilita decisões pela Web. O programa de notificação, se houver, é definido localmente.","The server enables Web decisions. Notification hooks are configured locally.")));
  const changes={...options};
  const warning=el("p");
  warning.setAttribute("role","status");
  const revise=btn(t("Atualizar prévia","Update preview"),async()=>{
    try{await preview(p,source,changes)}catch(e){warning.textContent=e.message}
  });
  revise.hidden=true;
  const panel=el("div",undefined,"composer");
  const origins={explicit:t("Escolha nesta execução","This run"),profile:t("Perfil","Profile"),
    project:t("Projeto","Project"),default:t("Padrão","Default")};
  const labels={
    calibrate:[t("Calibrar tempo do agente","Calibrate agent timeout"),t("Desativado por padrão. Pode ampliar em até 10% com histórico suficiente. Tempo ou extensão explícitos suspendem o ajuste.","Off by default. May increase up to 10% with sufficient history. Explicit timeout or extension suspends it.")],
    delay:[t("Pausa entre tarefas (s)","Delay between tasks (s)"),t("Aguarde para reduzir requisições simultâneas. Padrão de 30 s. Zero desativa.","Wait to reduce concurrent requests. Default 30 s. Zero disables it.")],
    active:[t("Tempo ativo por tarefa (s)","Active seconds per task"),t("Opcional. Deixe vazio para não limitar. Ao esgotar, o Evo impede outra chamada.","Optional. Leave empty for unlimited. Exhaustion prevents another call.")],
    timeout:[t("Tempo do agente (s)","Agent timeout (s)"),t("Limite por chamada, antes da extensão.","Limit per call before extension.")],
    extend:[t("Extensão (s)","Extension (s)"),t("Soma segundos ao limite do agente. Zero remove o acréscimo.","Adds seconds to the agent limit. Zero removes the extension.")],
    validation:[t("Tempo de validação (s)","Validation timeout (s)"),t("Limite por comando de validação. Por padrão acompanha o total do agente.","Limit per check. Defaults to the total agent timeout.")],
    batch:[t("Tamanho do lote","Batch size"),t("Máximo de tarefas do Spec Kit, respeitando dependências.","Maximum Spec Kit tasks, respecting dependencies.")],
    progressive:[t("Recuperação progressiva","Progressive recovery"),t("Orienta novas abordagens após erros repetidos.","Suggest new approaches after repeated errors.")],
    slice:[t("Contexto por linhas","Context windows"),t("Prioriza as linhas citadas pela tarefa ou falha sem remover obrigações.","Prioritize referenced lines while retaining requirements.")],
    related:[t("Contexto relacionado","Related context"),t("Consulta pistas compatíveis do histórico local.","Check compatible local history.")],
    compact:[t("Prompt compacto","Compact prompt"),t("Reduz instruções fixas e conserva os critérios.","Shorten fixed instructions while retaining criteria.")]
  };
  function dirty(){
    $("accept").disabled=true;
    revise.hidden=false;
    details.hidden=true;
    const bad=Array.from(panel.querySelectorAll("input")).find(n=>!n.validity.valid);
    revise.disabled=!!bad;
    warning.textContent=bad?t("Informe segundos inteiros a partir de ","Enter whole seconds starting at ")+bad.min:
      t("Atualize a prévia para revisar o resultado antes de iniciar.","Update preview to review before starting.");
  }
  if(resume)card.append(el("p",t("A retomada preserva a configuração original.","Resume preserves the original configuration.")));
  for(const row of plan.options||[]){
    const {key,flag,value}=row;
    if(row.inactive){
      panel.append(el("small",flag+" · "+value+t(" · Inativa nesta fonte. Valor preservado."," · Inactive for this source. Value retained.")));
      continue;
    }
    const [title,help]=labels[key]||[flag,row.effect];
    const group=el("div",undefined,"setting");
    let wrap,input;
    if(row.minimum!=null && key!=="batch"){
      wrap=el("label",title);
      input=el("input");input.type="number";input.min=row.minimum;input.step=1;input.required=true;
      if(row.maximum!=null)input.max=row.maximum;
      if(key==="active"){
        input.required=false;input.max=row.maximum;input.placeholder=t("Sem limite","Unlimited");
      }
      input.value=value??"";wrap.append(input);
      input.oninput=()=>{
        if(!input.required&&!input.value)delete changes[key];else changes[key]=input.valueAsNumber;
        dirty();
      };
    }else{
      const values=key==="batch"?Object.fromEntries(Array.from({length:row.maximum},(_,i)=>[i+1,i+1])):
        {false:t("Não","No"),true:t("Sim","Yes")};
      [wrap,input]=field(title,values,value);
      input.onchange=()=>{changes[key]=key==="batch"?Number(input.value):input.value==="true";dirty()};
    }
    if(key==="delay"){
      const wait=row.planned_delay_sec;
      group.append(el("strong",wait?t("Espera total se todo o lote executar","Total wait if all tasks run")+" · "+wait+" s":
        value?t("Tarefa única. Sem espera.","Single task. No waiting."):t("Pausa desativada.","Delay disabled.")));
    }
    if(row.suspended)group.append(el("strong",t("Calibração suspensa pelo tempo definido nesta execução.","Calibration suspended by explicit timeout settings.")));
    input.name=key;
    group.append(wrap,el("small",help),el("strong",flag),
      el("small",t("Origem · ","Source · ")+origins[row.origin]+(row.sent?t(" · Enviada"," · Sent"):t(" · Omitida"," · Omitted"))));
    if(row.origin==="explicit")group.append(btn(t("Desfazer escolha","Undo choice"),async()=>{
      delete changes[key];await preview(p,source,changes);
    }));
    panel.append(group);
  }
  if(plan.advice){
    const a=plan.advice;
    const proposal=el("section",undefined,"proposal");
    proposal.append(el("strong",t("Recomendação para esta execução","Recommendation for this run")));
    if(a.reason==="timeout"){
      proposal.append(el("p",t("Na implementação de ","During implementation of ")+a.task+
        t(", as duas últimas execuções atingiram o limite de ",", the last two runs reached the limit of ")+a.limit+" s ("+a.runs.join(", ")+")."),
        el("p","--extend-timeout "+a.value+t(" aumenta o limite em "," increases the limit by ")+a.extra+
          t(" s (25% arredondados para cima). O agente poderá levar até "," s (25% rounded up). The agent may take up to ")+(a.limit+a.extra)+" s."+
          (a.inherited?t(" A validação herdará esse limite."," Validation inherits this limit."):"")),
        el("small",t("Manter o limite evita ampliar a espera em caso de travamento.","Keep the limit to avoid longer waits if the agent stalls.")),
        btn(t("Usar sugestão na prévia","Preview suggestion"),()=>preview(p,source,{...changes,extend:a.value})),
        btn(t("Manter configuração","Keep settings"),()=>proposal.remove()));
    }else{
      const reasons={mixed:t("As evidências divergem.","Evidence is inconsistent."),
        insufficient:t("Faltam duas execuções comparáveis.","Two comparable runs are required."),
        no_timeout:t("Não houve tempo excedido nas chamadas comparáveis.","Comparable calls did not time out.")};
      proposal.append(el("p",reasons[a.reason]+t(" Mantenha os valores atuais. Confira a origem de cada opção abaixo."," Keep current settings. Check the source of each option below.")));
    }
    panel.addEventListener("input",()=>proposal.remove());
    panel.addEventListener("change",()=>proposal.remove());
    card.append(proposal);
  }
  if(panel.childElementCount)card.append(el("h3",t("Opções desta execução","Run options")),panel);
  card.append(warning,revise);
  $("accept").disabled=false;
  card.append(details);
  dialog(resume?t("Retomar execução?","Resume run?"):t("Iniciar execução?","Start run?"),[card],async()=>{
    try{
      await api("start",{project:p.id,preview:plan.preview,confirm:true});
    }catch(e){
      dialog(t("Não foi possível confirmar o início","Could not confirm start"),[el("p",e.message)]);
      return;
    }
    $("modal").close();
    await refresh();
  },resume?t("Retomar","Resume"):t("Iniciar execução","Start run"));
}
function questionDetails(q,input){
  const detail=q.decision||{},nodes=[],buttons=[];
  const activity=data?.runs.find(r=>r.questions?.some(item=>item.id===q.id))?.activity;
  if(activity?.budget)nodes.push(el("p",activity.remaining+t(" s de tempo ativo restantes"," s active time remaining")));
  if(detail.objective)nodes.push(el("h4",t("Objetivo da tarefa","Task objective")),el("p",detail.objective));
  if(detail.criteria?.length){
    nodes.push(el("h4",t("Resultado após a revisão","Result after review")));
    const statuses={FAILED:t("Falhou","Failed"),PASSED:t("Passou","Passed"),INCONCLUSIVE:t("Inconclusivo","Inconclusive")};
    for(const criterion of detail.criteria){
      const box=el("section",undefined,"criterion");
      const state=statuses[criterion.status]||statuses.INCONCLUSIVE;
      box.append(el("strong",criterion.id+" · "+state,criterion.status==="PASSED"?"good":"run-warning"));
      if(criterion.previous_status)box.append(el("small",t("Antes · ","Before · ")+(statuses[criterion.previous_status]||criterion.previous_status)));
      if(criterion.description&&criterion.description!==detail.objective)box.append(el("p",criterion.description));
      if(criterion.cases.length){
        const list=el("ul");
        criterion.cases.forEach((name,index)=>{
          const item=el("li",name);
          const repeated=criterion.repeated?.[index];
          if(repeated!=null)item.append(el("span",repeated?
            t("Já falhava antes da revisão","Already failing before review"):
            t("Nome ausente da lista de falhas anterior","Name absent from previous failure list")));
          list.append(item);
        });
        box.append(list);
      }else if(criterion.status==="FAILED")box.append(el("p",t("O teste não identificou o caso que falhou.","The test did not identify the failing case.")));
      if(criterion.omitted)box.append(el("p",t("E mais ","And ")+criterion.omitted+t(" casos no diário."," more cases in the journal.")));
      nodes.push(box);
    }
    if(detail.previous_hypothesis)nodes.push(el("h4",t("Hipótese antes da revisão","Hypothesis before review")),
      el("p",detail.previous_hypothesis));
    nodes.push(el("p",t("A causa da falha atual ainda precisa ser confirmada.","The current cause still needs confirmation.")));
  }else if(q.context)nodes.push(el("h4",t("Contexto informado","Reported context")),el("p",q.context));
  if(detail.suggestions?.length){
    nodes.push(el("h4",t("Como orientar o agente","How to guide the agent")),
      el("p",t("Escolha um rascunho ou escreva sua resposta. O teste de aceite continua obrigatório.",
        "Choose a draft or write your own answer. The acceptance test is still required.")));
    for(const [index,text] of detail.suggestions.entries()){
      const box=el("section",undefined,"suggestion");
      const use=btn("",()=>{
        input.value=text;
        input.dispatchEvent(new Event("input"));
        input.focus();
      });
      buttons.push(use);
      const reason=detail.alternatives?.[index];
      if(reason){
        box.append(el("small",reason.criteria.join(", ")+" · "+reason.consequence));
      }
      box.append(el("p",text),use);
      nodes.push(box);
    }
  }
  input.oninput=()=>{
    $("accept").disabled=!input.value.trim();
    for(const button of buttons)button.textContent=input.value?
      t("Substituir rascunho","Replace draft"):t("Usar como rascunho","Use as draft");
  };
  return nodes;
}
function openQuestion(run,q){
  const active=data?.runs.find(r=>r.id===run.id&&r.project===run.project);
  if(!connected||!active?.questions?.some(item=>item.id===q.id))return;
  selected=run.project;
  render();
  const label=el("label",t("Sua decisão","Your decision"));
  const input=el("textarea");
  input.id="decision";input.required=true;input.maxLength=2000;input.rows=5;
  label.append(input);
  const error=el("p",undefined,"bad");
  error.setAttribute("role","alert");
  dialog(run.project+" · "+q.task,[
    el("small",phaseName(q.phase)+" · "+t("Tentativa ","Attempt ")+q.attempt+" · "+run.id.slice(0,8)),
    el("h3",q.question),...questionDetails(q,input),label,
    el("p",t("Envie uma única resposta, sem senhas ou tokens. A próxima chamada do agente receberá sua decisão.",
             "Send one answer without passwords or tokens. The next agent call will receive your decision.")),error
  ],async()=>{
    try{
      await api("answer",{project:run.project,run:run.id,task:q.task,question:q.id,answer:input.value.trim(),confirm:true});
      $("modal").close();
      await refresh();
    }catch(e){
      error.textContent=t("Confira a resposta ou atualize a página. Outra sessão pode ter respondido.",
                          "Check your answer or refresh. Another session may have answered.");
    }
  },t("Enviar decisão","Send decision"));
  input.oninput();
  $("content").tabIndex=-1;
  $("content").focus();
  $("content").scrollTop=0;
}
const filters=new Map();
function phaseName(key){
  return ({planning:t("Planejamento","Planning"),test_first:t("Criação do aceite","Test authoring"),
    implementation:t("Implementação","Implementation"),revalidation:t("Revalidação","Revalidation"),
    acceptance_investigation:t("Investigação do aceite","Acceptance investigation")})[key]||key;
}
function outcome(key){
  return ({weak_acceptance:t("Teste de aceite insuficiente","Insufficient acceptance test"),passed:t("Aprovada","Passed"),verify_suite:t("Falha na suíte de regressão","Regression suite failed"),
    acceptance:t("Falha no teste de aceite","Acceptance failed"),agent_timeout:t("Tempo do agente esgotado","Agent timed out"),
    validation_timeout:t("Tempo de validação esgotado","Validation timed out"),agent_scope:t("Alteração fora do escopo","Out of scope"),
    agent_format:t("Resposta inválida","Invalid response"),fast_check:t("Verificação rápida falhou","Fast check failed"),
    agent:t("Erro do agente","Agent error"),failed:t("Falhou","Failed")})[key]||key;
}
function duration(seconds){
  const n=Math.max(0,Math.round(seconds));
  return [n>=3600?Math.floor(n/3600)+" h":"",n>=60?Math.floor(n/60)%60+" min":"",n%60+" s"].filter(Boolean).join(" ");
}
function eventText(e){
  return [e.task,phaseName(e.phase),e.attempt?t("Tentativa ","Attempt ")+e.attempt+(e.limit?"/"+e.limit:""):null,
    e.seconds==null?null:duration(e.seconds),outcome(e.result),e.criteria?t("Aceites ","Acceptance checks ")+e.accepted+"/"+e.criteria:"",
    e.timeout&&e.result!=="agent_timeout"?t("Agente excedeu o tempo","Agent timed out"):""].filter(Boolean).join(" · ");
}
function eventAdvice(last){
  const advice={
      BASELINE_FAILURE:t("A mesma falha ocorreu na base Git. Confira o ambiente e execute a suíte na base.","The base also failed. Check the environment and run the suite on the base."),
      ENVIRONMENT_FAILURE:t("O executor indicou falha de ambiente. Verifique as dependências do servidor.","Environment failure reported. Check server dependencies."),
      SUITE_NO_PROGRESS:t("A mesma árvore falhou três vezes. Revise a candidata preservada.","The same tree failed three times. Review the preserved candidate."),
      CANDIDATE_ONLY:t("A base passou. Compare as alterações da candidata.","The base passed. Compare the candidate changes.")
    };
  return advice[last.origin]||(last.result==="verify_suite"?t("Confira os testes de regressão no servidor. O aceite da tarefa e a suíte têm resultados independentes.","Check regression tests on the server. Acceptance and suite results are independent."):"");
}
function showEvent(r,event){
  const nodes=[el("small",r.project+" · "+r.id.slice(0,8)),
    el("h3",eventText(event)),el("p",event.at?new Date(event.at).toLocaleString():t("Horário indisponível","Time unavailable"))];
  const hint=eventAdvice(event);
  if(hint)nodes.push(el("p",hint));
  if(event.result!=="passed"&&!hint){
    nodes.push(el("p",t("O evento informa o resultado. Consulte o diário desta execução para confirmar a causa.","Check the journal for this run to confirm the cause.")));
  }
  dialog(t("Evento da tentativa","Attempt event"),nodes);
  function returnToEvent(){
    // A queued close from the previous dialog can arrive after showModal().
    if($("modal").open)return;
    $("modal").removeEventListener("close",returnToEvent);
    const target=Array.from(document.querySelectorAll(".event-link")).find(b=>b.dataset.event===r.id);
    target?.focus({preventScroll:true});
  }
  $("modal").addEventListener("close",returnToEvent);
}
function runSummary(r){
  const panel=el("section",undefined,"run-summary"),a=r.activity||{},events=r.events||[],last=events.at(-1);
  const live=["running","stopping"].includes(r.status);
  const stages={running_agent:t("Agente em execução","Agent running"),recording_evidence:t("Registrando resultado","Recording result"),
    waiting_for_answer:t("Aguardando decisão","Waiting for decision"),validating:t("Validando","Validating"),
    validating_checkout:t("Validando arquivos da candidata","Checking candidate files"),committing:t("Criando commit","Committing"),
    integrating:t("Integrando","Integrating"),revalidating:t("Revalidando","Revalidating"),creating_worktree:t("Preparando cópia isolada","Preparing worktree")};
  const elapsed=duration((r.ended||Date.now()/1000)-r.started);
  panel.append(el("strong",[r.task,phaseName(r.phase),live?(stages[a.transition]||t("Aguardando atualização","Awaiting update")):""].filter(Boolean).join(" · ")||t("Execução","Run")));
  const metrics=el("div",undefined,"run-metrics");
  function metric(name,value){
    const cell=el("div");cell.append(el("span",name),el("b",String(value)));metrics.append(cell);
  }
  metric(t("Duração","Duration"),elapsed);
  metric(t("Tentativas concluídas","Completed attempts"),a.completed??(live?events.length:r.attempt??events.length));
  if(live&&a.transition==="running_agent"&&r.attempt)metric(t("Chamada atual","Current call"),r.attempt);
  if(a.timeout)metric(t("Limite por chamada","Per-call limit"),duration(a.timeout));
  panel.append(metrics);
  if(last?.at)panel.append(el("p",t("Último evento · ","Latest event · ")+new Date(last.at).toLocaleString()));
  else if(a.updated)panel.append(el("p",t("Última atualização do diário · ","Latest journal update · ")+new Date(a.updated*1000).toLocaleString()));
  if(last){
    panel.append(el("h4",t("Última tentativa concluída","Last completed attempt")),el("p",eventText(last),last.result==="passed"?"good":"run-warning"));
    const repeated=events.filter(e=>e.result===last.result&&e.task===last.task).length;
    if(last.result!=="passed"&&repeated>1)panel.append(el("p",repeated+t(" ocorrências desse resultado na tarefa entre os eventos exibidos."," occurrences of this result for the task in the displayed events.")));
    const hint=eventAdvice(last);
    if(hint&&r.status!=="failed")panel.append(el("p",hint));
    const link=btn(t("Ver evento da tentativa","View attempt event"),()=>showEvent(r,last),"event-link");
    link.dataset.event=r.id;
    panel.append(link);
    if(a.recovered)panel.append(el("small",t("Histórico reconstruído pelo horário, tarefa e número de tentativas.","History matched by time, task and attempt count.")));
  }else panel.append(el("p",live?t("A primeira tentativa ainda não tem resultado registrado.","No completed attempt recorded yet."):t("Sem eventos detalhados disponíveis para esta execução.","Detailed events unavailable for this run.")));
  return panel;
}
function timelineRows(events){
  const byId=new Map();
  for(const e of events){
    if(e.event==="state"||e.event==="skills")byId.set(e.id,{...e});
    if(e.event==="start")byId.set(e.id,{...e,status:"incomplete"});
    const row=byId.get(e.id);
    if(!row)continue;
    if(e.event==="output")row[e.stream]=(row[e.stream]||"")+e.text;
    if(e.event==="end")Object.assign(row,e,{at:row.at});
  }
  return [...byId.values()];
}
const eventFailed=row=>["error","rejected","timeout","blocked","cancelled"].includes(row.status);
function timelineMetrics(rows){
  const intervals={agent:[],validation:[],wait:[]},seen=new Set(),waiting=new Map();
  const info={total:0,calls:0,attempts:0,stalled:0,tokens:null,cost:null,context:null,remaining:null};
  let first=Infinity,last=-Infinity;
  for(const row of rows){
    if(row.id&&seen.has(row.id))continue;
    if(row.id)seen.add(row.id);
    const start=Date.parse(row.started||row.at),end=Date.parse(row.ended);
    if(Number.isFinite(start)){first=Math.min(first,start);last=Math.max(last,start)}
    if(Number.isFinite(end))last=Math.max(last,end);
    if(row.kind==="state"){
      if(waiting.has(row.task)&&row.command!=="waiting_for_answer"){
        intervals.wait.push([waiting.get(row.task),start]);waiting.delete(row.task);
      }
      if(row.command==="waiting_for_answer"&&!waiting.has(row.task))waiting.set(row.task,start);
      if(row.budget>0){
        info.budget=row.budget;info.spent=row.spent;
        info.remaining=Math.max(0,row.budget-row.spent);
        info.budgetTask=row.task;
      }
      if(Number.isFinite(row.context_chars))info.context=row.context_chars;
    }
    if(row.kind==="agent")info.calls++;
    if(row.kind==="agent"||row.kind==="validation")intervals[row.kind].push([start,end]);
    if(row.kind==="decision"){
      info.attempts++;
      if(["inconclusive_repeated","acceptance_regression","acceptance_repeated","SUITE_NO_PROGRESS"].includes(row.rule))info.stalled++;
      for(const key of ["cost","tokens"])if(Number.isFinite(row[key]))info[key]=(info[key]??0)+row[key];
    }
  }
  for(const start of waiting.values())intervals.wait.push([start,last]);
  for(const [key,values] of Object.entries(intervals)){
    let until=-Infinity,ms=0;
    for(const [start,end] of values.sort((a,b)=>a[0]-b[0])){
      if(!Number.isFinite(start))continue;
      const stop=Number.isFinite(end)?end:last;
      ms+=Math.max(0,stop-Math.max(start,until));until=Math.max(until,stop);
    }
    info[key]=ms/1000;
  }
  info.total=Math.max(0,last-first)/1000;
  return info;
}
function usageText(m){
  return [t("Total ","Total ")+duration(m.total), t("Agente ","Agent ")+duration(m.agent)+" ("+m.calls+")",
    t("Validação ","Validation ")+duration(m.validation),t("Espera ","Wait ")+duration(m.wait),
    t("Tentativas ","Attempts ")+m.attempts,t("Recorrências ","Recurrences ")+m.stalled,
    m.budget&&m.budgetTask+" · "+Math.round(m.spent/m.budget*100)+"% · "+duration(m.remaining)+t(" restantes"," remaining"),
    m.context!=null&&m.context+t(" caracteres no último contexto"," characters in last context"),
    m.tokens!=null&&m.tokens+" tokens",m.cost!=null&&t("Custo informado ","Reported cost ")+m.cost.toFixed(4)
  ].filter(Boolean).join(" · ");
}
function timelineGroups(rows){
  const groups=[];
  for(const row of rows){
    const group=groups.at(-1),last=group?.at(-1);
    if(last&&row.status==="ok"&&last.status==="ok"&&["validation","git","agent"].includes(row.kind)&&
       ["kind","task","phase","attempt","command","criterion","prompt_id","cwd"].every(key=>last[key]===row[key]))
      group.push(row);
    else groups.push([row]);
  }
  return groups;
}
async function openTimeline(run,initial=null){
  const box=el("section",undefined,"timeline"),list=el("div"),notice=el("small");
  const view=journal={id:run.id,project:run.project,box,timeline:true};
  const active=()=>journal===view&&box.isConnected&&$("modal").open;
  const events=[],opened=new Set();
  let cursor=0,all=false,gap="",busy=false;
  const [filter,task]=field(t("Tarefa","Task"),{"":t("Todas","All")});
  const [result,status]=field(t("Resultado","Result"),{"":t("Todos","All"),failed:t("Falhas","Failures")});
  const controls=el("div",undefined,"timeline-controls");
  const expand=btn(t("Expandir tudo","Expand all"),()=>{
    all=!all;opened.clear();expand.textContent=all?t("Recolher tudo","Collapse all"):t("Expandir tudo","Expand all");render();
  });
  controls.append(filter,result,expand,btn(t("Ir ao fim","Go to end"),()=>list.lastElementChild?.scrollIntoView()),
    btn(t("Atualizar","Refresh"),()=>loadPage()),btn(t("Detalhes e comparação","Details and comparison"),()=>openJournal(run)));
  const replay=el("div",undefined,"timeline-controls"),position=el("output"),slider=el("input");
  let point=initial;
  const index=()=>point??events.length;
  slider.type="range";slider.min="0";slider.setAttribute("aria-label",t("Posição no histórico","History position"));
  function pause(){
    clearInterval(view.play);view.play=null;play.textContent=t("Reproduzir","Play");
  }
  function seek(n){
    pause();point=Math.min(events.length,Math.max(0,n));render();
  }
  const play=btn(t("Reproduzir","Play"),()=>{
    if(view.play)return pause();
    if(index()===events.length)point=0;
    render();play.textContent=t("Pausar","Pause");
    view.play=setInterval(()=>{
      if(!active())return pause();
      point=Math.min(index()+1,events.length);
      if(point>=events.length)pause();
      render();
    },600);
  });
  slider.oninput=()=>seek(Number(slider.value));
  replay.append(slider,position,btn(t("Evento anterior","Previous event"),()=>seek(index()-1)),play,
    btn(t("Avançar","Step forward"),()=>seek(index()+1)),
    btn(t("Próxima falha","Next failure"),()=>{
      const n=events.findIndex((e,i)=>i>=index()&&eventFailed(e));
      if(n>=0)seek(n+1);else message(t("Nenhuma falha posterior.","No later failure."));
    }),
    btn(t("Voltar ao presente","Return to latest"),()=>{pause();point=null;render()}));
  const usage=el("p",undefined,"usage");
  const stages=el("details"),breakdown=el("div");
  stages.append(el("summary",t("Consumo por etapa","Usage by phase")),breakdown);
  box.append(controls,replay,notice,usage,stages,list);
  $("content").replaceChildren(box);
  const comparison=el("div");
  const others=data.runs.filter(r=>r.id!==run.id&&r.project===run.project);
  if(others.length){
    const [choose,other]=field(t("Outra execução","Other run"),Object.fromEntries(others.map(r=>[r.id,
      new Date(r.started*1000).toLocaleString()+" · "+r.id.slice(0,8)])));
    const diff=el("div",undefined,"run-diff");
    const compare=async()=>{
      const id=other.value,remote=[],target=others.find(r=>r.id===id);
      view.compare=id;diff.replaceChildren();
      try{
        let page,after=0;
        do{
          page=await api("commands",{project:run.project,run:id,after});
          if(!active()||view.compare!==id)return;
          remote.push(...page.events);after=page.cursor;
        }while(page.more);
        await api("commands",{project:run.project,run:run.id,after:cursor});
        if(!active()||view.compare!==id)return;
        const rows=[timelineRows(events),timelineRows(remote)];
        const bases=rows.map(items=>[...new Set(items.map(r=>r.base).filter(Boolean))].join(", "));
        const hint=!bases[0]||!bases[1]?t("Base indisponível","Base unavailable"):
            bases[0]!==bases[1]?t("Bases diferentes","Different revisions"):t("Mesma base","Same revision");
        const grid=el("div",undefined,"run-columns");
        diff.append(el("strong",hint),grid);
        rows.forEach((items,i)=>{
          const source=i?target:run,section=el("section");
          const settings=items.find(row=>row.settings)?.settings;
          section.append(el("h4",source.id.slice(0,8)),el("small",bases[i]||"—"),
            el("p",usageText(timelineMetrics(items))),
            el("pre",settings?JSON.stringify(settings,null,2):t("Configuração ausente","Settings unavailable")));
          if(i?page.gap:gap)section.append(el("p",t("Histórico limitado","Limited history")));
          for(const row of items.filter(x=>x.kind==="decision")){
            const entry=el("details"),key=row.sequence;
            entry.append(el("summary",[row.task,row.phase,"#"+row.attempt,row.model||t("Modelo ausente","Unknown model"),row.status].join(" · ")),
              el("pre",JSON.stringify(row.evidence||row.criteria||[],null,2)),
              btn(t("Ver evento ","View event ")+key,()=>openTimeline(source,key)));
            section.append(entry);
          }
          grid.append(section);
        });
      }catch(err){if(active()){$("modal").close();clearJournal()}throw err}
    };
    other.onchange=()=>{view.compare=null;diff.replaceChildren()};
    comparison.append(choose,btn(t("Comparar execuções","Compare runs"),compare),diff);
    box.append(comparison);
  }
  const time=at=>at?new Date(at).toLocaleTimeString():"—";
  function card(row){
    const d=el("details"),summary=el("summary");
    d.open=all||opened.has(row.id);
    d.ontoggle=()=>{if(d.isConnected&&!all)d.open?opened.add(row.id):opened.delete(row.id)};
    const label=row.status==="incomplete"?(run.ended&&point===null?t("Sem resultado","Incomplete"):t("Em andamento","In progress")):row.status;
    summary.append(el("strong",[time(row.at),row.task,phaseName(row.phase)||row.phase,"#"+row.attempt,label].filter(Boolean).join(" · ")),
      el("code",row.command));
    d.append(summary);
    d.className="timeline-entry"+(eventFailed(row)?" timeline-error":"");
    d.append(el("small",[row.kind,row.ended&&time(row.ended),row.seconds!=null?row.seconds+"s":null,
      row.exit!=null?"exit "+row.exit:null,row.legacy?t("Histórico anterior","Legacy"):null].filter(Boolean).join(" · ")));
    if(row.kind==="skills"){
      d.append(el("p",t("Incluídas no prompt","Included in prompt")+" · "+(row.selected.join(", ")||"—")),
        el("p",t("Carregamento nativo não confirmado","Native loading unconfirmed")+" · "+row.native_access),
        el("p",t("Tokens estimados","Estimated tokens")+" · "+row.estimated_tokens+" / "+row.budget),
        el("pre",JSON.stringify({available:row.available,excluded:row.excluded,reason:row.reason},null,2)));
      return d;
    }
    if(row.action){
      const actions={none:t("Concluída","Completed"),inspect:t("Revise a evidência e a candidata preservada.","Review evidence and preserved candidate."),
        answer:t("Responda à pergunta pendente.","Answer the pending question."),wait:t("Aguarde a próxima etapa.","Wait for the next step."),
        review_resume:t("Revise o diário antes de solicitar a retomada.","Review the journal before requesting recovery.")};
      d.append(el("p",actions[row.action]||row.action));
      if(row.reason)d.append(el("pre",row.reason));
    }
    for(const key of ["prompt","stdout","stderr","rule","evidence","tasks"]){
      const value=row[key];
      if(value==null&&!["stdout","stderr"].includes(key))continue;
      if(value==null&&["batch","decision","state"].includes(row.kind))continue;
      d.append(el("b",key),el("pre",value==null?t("Sem captura","Not captured"):value===""?t("Saída vazia","Empty output"):typeof value==="string"?value:JSON.stringify(value,null,2)));
    }
    return d;
  }
  function render(){
    comparison.hidden=point!==null;
    if(point!==null){comparison.querySelector(".run-diff")?.replaceChildren();view.compare=null}
    replay.hidden=!events.length;
    slider.max=String(events.length);slider.value=String(index());
    position.textContent=index()+" / "+events.length;
    const rows=timelineRows(events.slice(0,index()));
    if(point!=null){
      const selected=task.value;
      task.replaceChildren(new Option(t("Todas","All"),""));
      if(selected&&rows.some(row=>row.task===selected))task.add(new Option(selected,selected,true,true));
    }
    const measured=rows.filter(row=>!task.value||row.task===task.value);
    usage.textContent=usageText(timelineMetrics(measured));
    const phases=new Map();
    for(const row of measured){
      if(!row.phase)continue;
      if(!phases.has(row.phase))phases.set(row.phase,[]);
      phases.get(row.phase).push(row);
    }
    breakdown.replaceChildren(...[...phases].map(([phase,part])=>el("p",phaseName(phase)+" · "+usageText(timelineMetrics(part)))));
    const tasks=new Set(Array.from(task.options,o=>o.value));
    for(const row of rows)if(row.task&&!tasks.has(row.task)){task.add(new Option(row.task,row.task));tasks.add(row.task)}
    const visible=rows.filter(row=>(!task.value||row.task===task.value)&&(!status.value||eventFailed(row)));
    notice.textContent=visible.length+" / "+rows.length+" "+t("operações","operations")+(gap?" · "+t("Histórico limitado","History gap")+" ("+gap+")":"");
    const selected=new Set(visible),items=[];
    for(const group of timelineGroups(rows)){
      if(!selected.has(group[0]))continue;
      if(group.length===1||all){items.push(...group.map(card));continue}
      const first=group[0],wrap=el("details",undefined,"timeline-group");
      const key="group-"+first.id;
      wrap.open=opened.has(key);
      wrap.ontoggle=()=>{if(wrap.isConnected)wrap.open?opened.add(key):opened.delete(key)};
      wrap.append(el("summary",group.length+" × "+first.command+" · "+first.task+" #"+first.attempt),
        ...group.map(card));
      items.push(wrap);
    }
    list.replaceChildren(...items);
  }
  task.onchange=status.onchange=render;
  function retry(){
    clearTimeout(view.timer);
    view.timer=setTimeout(()=>{if(active())act(loadPage)},2500);
  }
  async function loadPage(){
    if(!active()||busy)return;
    busy=true;
    try{
      const start=cursor;
      let page;
      do{
        page=await api("commands",{project:run.project,run:run.id,after:cursor});
        if(!active())return;
        gap=page.gap||gap;
        events.push(...page.events);
        cursor=page.cursor;
      }while(page.more);
      if(gap==="expired"||gap==="unavailable"){
        pause();point=null;events.length=0;cursor=0;opened.clear();
      }
      if(start!==cursor||gap||!start||view.offline)render();
      view.offline=false;
      if(!run.ended)retry();
    }catch(error){
      if(active()&&error instanceof TypeError){
        view.offline=true;
        notice.textContent=t("Sem conexão. Reconectando…","Offline. Reconnecting…");
        retry();return;
      }
      if(active()){$("modal").close();clearJournal()}
      throw error;
    }finally{busy=false}
  }
  await loadPage();
}

let journal;
const journalTitle=()=>t("Comandos e resultados","Commands and results");
function clearJournal(){
  clearInterval(journal?.timer);
  clearInterval(journal?.play);
  if(journal && journal.box.isConnected)$("content").replaceChildren();
  journal=null;
}
$("modal").addEventListener("close",()=>{if(!$("modal").open)clearJournal()});

async function openJournal(run){
  const box=el("div",undefined,"journal");
  const view=journal={id:run.id,project:run.project,box};
  const active=()=>journal===view && box.isConnected && $("modal").open;
  const query=async options=>{
    try{return await api("commands",{project:run.project,run:run.id,...options})}
    catch(error){
      if(active()){$("modal").close();clearJournal()}
      throw error;
    }
  };
  dialog(journalTitle(),[box]);
  box.append(el("p",t("Lendo diário…","Reading journal…")));
  const {entries}=await query({});
  if(!active())return;
  box.replaceChildren(btn(t("Linha do tempo","Timeline"),()=>openTimeline(run),"primary"),
    btn(t("Atualizar","Refresh"),()=>openJournal(run)));
  if(!entries.length){
    box.append(el("p",t("Sem registros disponíveis para esta execução.","No records available for this run.")));
    return;
  }
  const kinds={batch:t("Lote","Batch"),agent:t("Agente","Agent"),validation:t("Validação","Validation"),decision:t("Decisão","Decision"),cli:"CLI",git:"Git"};
  const states={ok:"OK",error:t("Erro","Error"),incomplete:t("Sem resultado","Incomplete"),timeout:t("Tempo excedido","Timeout"),
    blocked:t("Bloqueado","Blocked"),cancelled:t("Cancelado","Cancelled"),passed:t("Aprovado","Passed"),rejected:t("Reprovado","Rejected")};
  const groups=new Map();
  for(const row of entries){
    const key=[row.task,phaseName(row.phase)||row.phase,"#"+row.attempt].filter(Boolean).join(" · ");
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(row);
  }
  const keys=[...groups.keys()].reverse();
  const [stageLabel,stage]=field(t("Tarefa · etapa · tentativa","Task · phase · attempt"),Object.fromEntries(keys.map(k=>[k,k])));
  const [itemLabel,item]=field(t("Registro","Entry"),{});
  const output=el("div");
  box.append(stageLabel,itemLabel,output);
  const labels={candidate:t("Árvore avaliada","Evaluated tree"),restore_target:t("Árvore para restauração","Restoration target"),
    comparison:t("Mudanças da candidata preservada para a atual","Changes from preserved to current candidate"),rule:t("Regra de decisão","Decision rule"),evidence:t("Critérios, resultados e casos","Criteria, results and cases"),tasks:t("Resultados das tarefas","Task outcomes"),role:t("Papel do agente","Agent role"),command:t("Comando ou decisão","Command or decision"),cwd:t("Diretório","Directory"),started:t("Início","Start"),
    seconds:t("Duração (s)","Duration (s)"),timeout:t("Limite (s)","Timeout (s)"),exit:t("Código de saída","Exit code"),
    prompt:t("Instrução","Prompt"),prompt_id:t("Identificador da instrução","Prompt ID"),stdout:t("Saída padrão","Standard output"),
    stderr:t("Saída de erro","Standard error"),criterion:t("Critério","Criterion"),criteria:t("Critérios","Criteria"),
    files:t("Arquivos","Files"),origin:t("Origem","Origin"),restored:t("Restaurado","Restored"),next:t("Próxima ação observada","Next action"),
    status:t("Resultado","Result")};
  const format=value=>value==null?t("Indisponível","Unavailable"):typeof value==="string"?value:JSON.stringify(value,null,2);
  let sequence=0;
  async function show(compare=false,copy=false){
    const turn=++sequence;
    const entry=groups.get(stage.value).find(e=>e.id===item.value);
    const result=await query(compare?{compare:entry.id}:{detail:entry.id});
    if(!active()||turn!==sequence)return;
    if(copy){
      const text=JSON.stringify(result,null,2);
      try{await navigator.clipboard.writeText(text);message(t("Copiado","Copied"))}
      catch{
        if(!active())return;
        const area=el("textarea");area.readOnly=true;area.value=text;
        output.prepend(area);area.select();message(t("Copie o texto selecionado.","Copy the selected text."));
      }
      return;
    }
    output.replaceChildren(btn(t("Copiar dados filtrados","Copy filtered data"),()=>show(compare,true)));
    if(entry.previous!=null)output.append(btn(compare?t("Ver detalhes","View details"):
      t("Comparar com a tentativa ","Compare with attempt ")+entry.previous,()=>show(!compare)));
    if(entry.limited||result.truncated)output.append(el("p",t("Registro limitado","Record truncated")));
    if(compare){
      if(!result.changes.length)output.append(el("p",t("Sem diferenças","No differences")));
      for(const change of result.changes){
        output.append(el("h3",kinds[change.kind]+" · "+change.position));
        for(const [key,values] of Object.entries(change.changes)){
          const pair=el("div",undefined,"pair");
          output.append(el("strong",labels[key]||key),pair);
          values.forEach((v,i)=>{
            const part=el("div");
            part.append(el("small","#"+(i?entry.attempt:entry.previous)),el("pre",format(v)));
            pair.append(part);
          });
        }
      }
    }else{
      const guidance={
        acceptance_regression:t("Três regressões iguais. O Evo tenta preservar a candidata que já atendia ao aceite e investigar o conflito.","Three identical regressions. Evo tries to preserve prior acceptance and diagnose the conflict."),
        acceptance_repeated:t("Mesma árvore e falha de aceite em três tentativas. Confira a investigação antes de editar.","Three identical acceptance failures on the same tree. Review the diagnosis before editing."),
        restore_progress:t("Uma alteração perdeu um critério aprovado. O Evo solicitou restaurar a candidata anterior.","A previously passing criterion regressed. Evo requested the earlier candidate."),
        SUITE_NO_PROGRESS:t("A suíte repetiu a mesma falha na mesma árvore.","The same suite failure recurred on the same tree.")
      };
      if(result.comparison){
        const prior=result.comparison;
        output.append(el("h3",t("Preservada · tentativa ","Preserved · attempt ")+prior.preserved_attempt),
          el("p",t("Verificação anterior · ","Prior check · ")+prior.previous_stage));
        for(const [name,values] of Object.entries(prior.criteria)){
          output.append(el("p",name+" · "+values.map(format).join(" → ")));
        }
      }
      if(guidance[result.rule])output.append(el("p",guidance[result.rule]));
      for(const [key,label] of Object.entries(labels)){
        if(key in result)output.append(el("strong",label),el("pre",format(result[key])));
      }
    }
  }
  function populate(){
    const rows=groups.get(stage.value);
    item.replaceChildren(...rows.map((r,i)=>new Option([i+1,kinds[r.kind],states[r.status]||r.status,
      r.seconds==null?"":r.seconds+" s"].filter(Boolean).join(" · "),r.id)));
    item.value=(rows.find(r=>r.kind==="agent")||rows.find(r=>r.kind!=="git")||rows[0]).id;
    return show();
  }
  stage.onchange=()=>act(populate);
  item.onchange=()=>act(()=>show());
  await populate();
}

function timeline(r){
  const panel=el("details"),list=el("ol");
  list.dataset.run=r.id;
  const events=r.events||[],chosen=filters.get(r.id);
  panel.open=chosen!==undefined;
  const elapsed=Math.max(0,Math.floor((r.ended||Date.now()/1000)-r.started));
  panel.append(el("summary",t("Eventos","Events")+" ("+events.length+") · "+duration(elapsed)+(r.ended?" · "+new Date(r.ended*1000).toLocaleString():"")));
  const phases=Object.fromEntries(events.map(e=>[e.phase,phaseName(e.phase)]));
  const [label,input]=field(t("Filtrar etapa","Filter phase"),{all:t("Todas","All"),...phases},chosen in phases?chosen:"all");
  function draw(){
    list.replaceChildren(...events.filter(e=>input.value==="all"||input.value===e.phase).reverse().map(e=>
      {
        const row=el("li");
        row.append(el("strong",eventText(e)),el("time",e.at?new Date(e.at).toLocaleString():""));
        const hint=eventAdvice(e);
        if(hint)row.append(el("p",hint));
        return row;
      }));
  }
  input.onchange=()=>{filters.set(r.id,input.value);draw()};
  panel.ontoggle=()=>{if(panel.isConnected){if(panel.open)filters.set(r.id,input.value);else filters.delete(r.id)}};
  draw();
  if(events.length)panel.append(label,list);
  else panel.append(el("p",t("Nenhuma tentativa registrada.","No attempts recorded.")));
  return panel;
}
function showRuns(p){
  const history=el("div",undefined,"panel"),current=el("section",undefined,"panel current");
  history.append(el("h2",t("Execuções","Runs")));
  const runs=data.runs.filter(r=>r.project===p.id);
  const primary=runs.find(r=>!r.ended)||runs[0];
  history.hidden=runs.length<2;
  if(!primary)current.append(el("h2",p.id),el("p",t("Nenhuma execução registrada. Escolha a fonte e revise a primeira execução.","No runs yet. Select a source and review your first run.")));
  const labels={partial:"Parcial",running:"Em andamento",stopping:"Parando",passed:"Aprovada",failed:"Falhou",interrupted:"Interrompida",unknown:"Indisponível",unverified:"Sem confirmação"};
  for(const r of runs){
    const line=el("div",undefined,"row"),bar=el("div",undefined,"bar");
    line.dataset.run=r.id;
    bar.append(el("strong",r.source+" · "+r.id.slice(0,8)),el("span",t(labels[r.status],r.status),"badge "+r.status));
    const prominent=r===primary;
    if(prominent){
      current.append(el("small",r.ended?t("ÚLTIMA EXECUÇÃO","LATEST RUN"):t("EXECUÇÃO ATUAL","CURRENT RUN")),
        el("h2",p.id,"run-heading"));
      current.dataset.status=r.status;
    }
    line.append(bar,el("p",[new Date(r.started*1000).toLocaleString(),prominent?"":r.task,prominent?"":phaseName(r.phase)].filter(Boolean).join(" · ")));
    if(prominent)line.append(runSummary(r));
    if(r.status==="running")line.append(btn(t("Parar","Stop"),()=>confirmAction(p,t("Solicitar parada?","Request stop?"),r.id,"stop",{run:r.id}),"danger"));
    if(r.status==="unknown")line.append(el("p",r.id));
    const hints={
      running:t("Nenhuma ação necessária. Acompanhe o andamento abaixo.","No action needed. Follow progress below."),
      passed:t("Execução concluída. Nenhuma ação necessária.","Run completed. No action needed."),
      partial:t("Revise o que foi preservado antes de continuar.","Review preserved changes before continuing."),
      weak_acceptance:t("Revise o teste de aceite antes de integrar.","Review the acceptance test before merging."),
      unknown:t("Confira o processo no servidor antes de reconciliar.","Check the server process before reconciling."),
      unverified:t("Confirme o resultado no diário do servidor.","Confirm the result in the server journal."),
      missing:t("A Web não registrou nenhuma etapa. Confira git status e a configuração do projeto antes de iniciar outra execução.","No phase recorded. Check git status and project settings before starting again."),
      waiting:t("Aguardando sua resposta. Abra a pergunta pendente.","Waiting for your answer. Open the pending question."),
      stopping:t("Parada solicitada. Aguarde a confirmação da CLI.","Stop requested. Wait for CLI confirmation."),
      interrupted:t("A CLI confirmou a interrupção. Confira o que foi integrado antes de reiniciar.","CLI confirmed interruption. Check integrated changes before restarting."),
      acceptance:t("Última tentativa registrada com falha no teste de aceite. Confira o critério e reproduza o teste no servidor.","Last recorded attempt failed acceptance. Check the criterion and rerun the test on the server."),
      agent_timeout:t("O agente excedeu o tempo na última tentativa registrada. Confira a disponibilidade do agente e o tamanho da tarefa.","Agent timed out on the last recorded attempt. Check availability and task size."),
      validation_timeout:t("A validação excedeu o tempo na última tentativa registrada. Verifique o comando de teste no servidor.","Validation timed out on the last recorded attempt. Check the test command on the server."),
      failed:t("A CLI indicou falha. Consulte o diário local para confirmar a causa.","CLI reported failure. Check the local journal for the cause.")
    };
    const last=r.events?.at(-1);
    const diagnosis=r.status==="failed"&&last&&last.result!=="passed"&&eventAdvice(last);
    const action=connected?(diagnosis||hints[r.guidance]||hints[r.status]||hints.unverified):
      t("Sem conexão. Estes dados podem estar desatualizados. Use Atualizar para tentar de novo.","Offline. Data may be stale. Use Refresh to retry.");
    if(prominent){
      const note=el("p",action,"next-action");
      note.setAttribute("role","status");
      bar.after(note);
    }else if(hints[r.guidance])line.append(el("p",hints[r.guidance]));
    if(r.activity?.budget){
      const a=r.activity;
      line.append(el("p",t("Tempo ativo · ","Active time · ")+a.spent+" / "+a.budget+" s · "+a.remaining+t(" s restantes"," s remaining")));
      if(a.paused)line.append(el("strong",t("Limite ativo atingido. Confira a candidata antes de retomar.","Active limit reached. Review the candidate before resuming.")));
    }
    if(r.guidance==="weak_acceptance"){
      const last=r.events.at(-1);
      line.append(el("strong",t("Teste de aceite insuficiente","Insufficient acceptance test")));
      if(last.suite_passed)line.append(el("p",t("A suíte de regressão passou.","The regression suite passed.")));
      for(const c of last.controls||[]){
        line.append(el("p",c.target+" · "+(c.kind==="missing"?t("O teste passou mesmo sem este elemento.","The test passed without this element."):t("O teste rejeitou uma estrutura equivalente.","The test rejected an equivalent structure."))));
      }
      if(r.activity.preserved)line.append(el("p",t("O diário registrou a implementação preservada.","The journal recorded a preserved implementation."),"good"));
      line.append(el("p",t("Revise o teste de aceite e valide novamente antes de integrar.","Review the acceptance test and revalidate before integrating.")));
    }
    if(["failed","interrupted","partial"].includes(r.status)){
      line.append(el("small",t("Compare o último diário do projeto com esta execução para conferir commits e cópias preservadas.","Compare the latest project journal with this run to verify commits and preserved copies.")),
        btn(t("Ver último diário","View latest journal"),()=>recovery(p),"quiet"));
    }
    if(r.ended&&!r.seen&&p.settings.notifications!==false)line.append(btn(t("Marcar como lida","Mark read"),async()=>{
      await api("seen",{project:p.id,run:r.id});await refresh();
    },"quiet"));
    line.append(timeline(r),btn(journalTitle(),()=>openJournal(r)));(prominent?current:history).append(line);
  }
  return [current,history];
}
function render(){
  if(journal?.compare&&!data.runs.some(r=>r.id===journal.compare&&r.project===journal.project)){
    $("modal").close();clearJournal();
  }
  if(journal && ((!connected&&!journal.timeline) || !data.runs.some(r=>r.id===journal.id && r.project===journal.project))){
    $("modal").close();
    clearJournal();
  }
  const projects=data.projects,active=data.runs.find(r=>!r.ended);
  const p=projects.find(x=>x.id===selected)||projects.find(x=>x.id===active?.project)||projects[0];
  const prior=$("source")?.value;
  const focus=document.activeElement;
  const focusKey=focus?.dataset.focus;
  const focusedRun=focus?.closest(".row")?.dataset.run;
  const navScroll=$("list").scrollLeft;
  $("account").textContent=data.user;
  $("connection").textContent=(connected?t("CONECTADO","CONNECTED"):t("SEM CONEXÃO","OFFLINE"))+" · CLI "+data.cli.version+" · "+data.time;
  $("count").textContent=projects.length;
  $("questions").replaceChildren(...data.runs.flatMap(run=>(run.questions||[]).map(q=>
    btn(run.project+" · "+q.task+t(" · Aguardando decisão →"," · Decision needed →"),()=>openQuestion(run,q),"question-alert"))));
  $("questions").inert=!connected;
  $("list").replaceChildren(...projects.map(item=>{
    const button=btn(item.id,()=>{selected=item.id;render()},item===p?"selected":"");
    button.dataset.focus="project-"+item.id;
    if(item===p)button.setAttribute("aria-current","true");
    return button;
  }));
  $("list").scrollLeft=navScroll;
  const picker=$("project-picker");
  picker.hidden=projects.length<3;
  $("list").classList.toggle("many",!picker.hidden);
  if(!picker.hidden){
    const select=$("project-select");
    select.replaceChildren(...projects.map(item=>new Option(item.id,item.id,false,item===p)));
    select.onchange=()=>{selected=select.value;render()};
  }else $("project-select").replaceChildren();
  const box=$("details");
  const positions=new Map(Array.from(box.querySelectorAll("ol[data-run]"),list=>[list.dataset.run,list.scrollTop]));
  box.replaceChildren();
  if(!p){
    box.append(el("h2",t("Nenhum projeto autorizado","No authorized project")),el("p",t("No servidor, autorize um projeto para esta conta com evoharness web grant.","On the server, authorize a project for this account with evoharness web grant.")));return;
  }
  selected=p.id;
  const card=el("div",undefined,"panel"),bar=el("div",undefined,"bar");
  bar.append(el("h2",t("Configurar projeto","Project settings")),el("span",(p.settings.mode||"cli").toUpperCase(),"badge"));card.append(bar);
  const [wrap,source]=field(t("Fonte de tarefas","Task source"),Object.fromEntries(Object.entries(p.sources).map(([k,v])=>[k,sourceLabel(k,v)])));
  source.id="source";if(Object.hasOwn(p.sources,prior))source.value=prior;
  const start=btn(t("Revisar execução →","Review run →"),async()=>{
    try{await preview(p,source.value)}
    catch(e){if(connected)dialog(t("Revise a fonte de tarefas","Review task source"),[el("strong",source.value),el("p",e.message)])}
  },"primary");
  start.disabled=!p.available||p.settings.mode==="skill"||data.runs.some(r=>!r.ended);
  if(p.settings.mode==="skill")card.append(el("p",t("Modo Skill · Estado atual indisponível. O histórico abaixo pertence à CLI.","Skill mode · Current status unavailable. History below belongs to the CLI.")));
  if(!p.available||p.settings.mode==="skill")card.append(el("p",t("Execução pela CLI indisponível.","CLI execution unavailable.")));
  card.append(wrap,start);
  const tools=el("div",undefined,"tools");
  tools.append(btn(t("Perfil","Profile"),()=>settings(p)),btn(t("Idiomas","Languages"),()=>languages(p)),btn("Skills",()=>skills(p)),
    btn(t("Recuperação","Recovery"),()=>recovery(p)),btn(t("Aprendizado","Learning"),()=>learn(p)),btn(t("Diagnóstico","Diagnostics"),diagnostics),btn(t("Inicializar","Initialize"),()=>confirmAction(p,t("Inicializar projeto?","Initialize project?"),p.id+" · evoharness init","init",{})),
    btn(t("Remover","Remove"),()=>confirmAction(p,t("Remover projeto?","Remove project?"),t("Serão excluídos cadastro, perfil local, cópias do perfil, prévias, histórico Web, avisos e perguntas. O repositório, os diários da CLI e as exportações serão preservados.","Deletes registration, local profile, profile backups, previews, Web history, alerts and questions. Repository, CLI journals and exports are preserved."),"remove",{}),"danger"));
  card.append(tools);
  const [current,history]=showRuns(p);
  box.append(current,card,history);
  if(active&&active.project!==p.id)box.prepend(btn(
    active.project+" · "+t("Acompanhar execução →","View active run →"),
    ()=>{selected=active.project;render()},"question-alert"));
  for(const list of box.querySelectorAll("ol[data-run]"))list.scrollTop=positions.get(list.dataset.run)||0;
  box.inert=!connected;
  for(const element of box.querySelectorAll("button,select,summary")){
    element.dataset.focus=element.id||element.tagName+"-"+(element.tagName==="SELECT"?"phase":
      element.tagName==="SUMMARY"?"events":element.textContent);
  }
  if(focusKey&&connected){
    const replacement=Array.from($("workspace").querySelectorAll("[data-focus]")).find(node=>
      node.dataset.focus===focusKey&&node.closest(".row")?.dataset.run===focusedRun);
    replacement?.focus({preventScroll:true});
  }
}
let generation=0;
async function refresh(){
  clearTimeout(tick);
  const turn=++generation;
  try{
    const latest=await api("state");
    if(turn!==generation)return;
    if(data&&data.user===latest.user){
      for(const row of latest.runs){
        for(const q of row.questions||[]){
          if(data.runs.some(r=>r.questions?.some(old=>old.id===q.id)))continue;
          if(latest.projects.find(p=>p.id===row.project)?.settings.notifications===false)continue;
          const text=row.project+" · "+q.task+t(" · Aguardando decisão"," · Decision needed");
          if("Notification" in window&&Notification.permission==="granted"){
            const notice=new Notification("EvoHarness",{body:text,tag:q.id});
            notice.onclick=()=>{window.focus();openQuestion(row,q)};
          }
        }
        if(row.ended&&data.runs.some(old=>old.id===row.id&&!old.ended)&&latest.projects.find(p=>p.id===row.project)?.settings.notifications!==false)
        {
          const text=row.project+" · "+row.status;
          message(text);
          if("Notification" in window&&Notification.permission==="granted")new Notification("EvoHarness",{body:text});
        }
      }
    }
    latest.time=new Date().toLocaleTimeString();
    if(data&&data.user!==latest.user){$("modal").close();clearJournal()}
    connected=true;data=latest;signed(true);render();
  }catch(e){
    if(turn!==generation)return;
    connected=false;if(!journal?.timeline||!(e instanceof TypeError))$("modal").close();
    if(data)render();else signed(false);
  }
  if(turn===generation&&data)tick=setTimeout(refresh,4000);
}
$("login").onsubmit=e=>{
  e.preventDefault();
  act(async()=>{
    const form=e.target,body=Object.fromEntries(new FormData(form));
    form.password.value="";
    await api("login",body);await refresh();
  });
};
$("sheet").onsubmit=e=>{
  e.preventDefault();
  if(!connected)return;
  act(async()=>{ $("accept").disabled=true;try{await submit()}finally{$("accept").disabled=false} });
};
$("cancel").onclick=()=>$("modal").close();
$("exit").onclick=()=>act(async()=>{generation++;await api("logout",{});signed(false)});
$("reload").onclick=refresh;
$("language").onclick=()=>{en=!en;localStorage.lang=en?"en":"pt";translate();if(data)render()};
// Keep dialog actions within the visual viewport when a soft keyboard opens.
function fitDialog(){
  const view=window.visualViewport;
  if(!view||view.scale!==1)return;
  $("modal").style.setProperty("--visible-height",view.height+"px");
  $("modal").style.top=view.offsetTop+"px";
  $("modal").style.bottom=Math.max(0,innerHeight-view.height-view.offsetTop)+"px";
}
window.visualViewport?.addEventListener("resize",fitDialog);
window.visualViewport?.addEventListener("scroll",fitDialog);
fitDialog();
translate();refresh();
