import { expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import '../../locales';
import { AgentWizard, navigation } from './AgentWizard';

const form: import('../../ipc/client').AgentQuestion[] = [
  { id:'tool', title:'Tool',help:'',default:'keep',options:{},current:null,when:{} },
  { id:'model',title:'Model',help:'',default:'',options:{},current:null,when:{tool:'local'} }
];

it('removes hidden answers when going back and changing the tool',()=>{
  const selected = navigation(form,{tool:'local',model:'vendor/model'});
  expect(selected.steps).toHaveLength(2);
  expect(navigation(form,{...selected.answers,tool:'keep'}).answers).toEqual({tool:'keep'});
});

it('starts with defaults and no answers after closing the wizard',()=>{
  expect(navigation(form,{}).answers).toEqual({tool:'keep'});
  const html = renderToStaticMarkup(<AgentWizard projectId="test"/>);
  expect(html).toContain('Configurar agentes por etapa');
  expect(html).not.toContain('Aplicar alterações');
});

it('shows the changed files, old command and backup in the preview', async()=>{
  const { AgentPreview } = await import('./AgentWizard');
  const html = renderToStaticMarkup(<AgentPreview plan={{
    repo:'project',permissions:{test:'tests'},phases:{test:{command:'qa'}},backup:'backup/path',
    files:[{path:'config.yaml',action:'update',fields:{test_agent_cmd:{before:'old',after:'qa'}}}]
  }}/>);
  for (const label of ['config.yaml','old → qa','backup/path','tests']) expect(html).toContain(label);
});
