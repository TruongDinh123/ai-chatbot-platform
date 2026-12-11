// @vitest-environment jsdom
import { expect, test, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { App } from './App';

test('saves both child relations and session key, then displays a cycle rejection', async () => {
  const draft = {schemaVersion:2,agents: ['parent','delegate','worker'].map(id => ({id,name:id,model:'m',description:id,instruction:id,toolIds:[],skillIds:[],memoryMode:'none',afterAgentCallbacks:[]})), modelConfig:{model:'m',temperature:0.3,maxOutputTokens:1024,contextCacheTtlSeconds:7200},systemRules:'',guardrails:{bannedPatterns:[]},workflow:{id:'flow',name:'flow',nodes:[{id:'entry',type:'agent',agentId:'parent'}],edges:[{source:'START',target:'entry'}]},skills:[],mcpServers:[]};
  const workspace = {id:'alpha',name:'Alpha',corsOrigins:[],draft,published:draft};
  const saved = vi.fn();
  vi.stubGlobal('fetch', async (path:string, options?:RequestInit) => {
    if (path.endsWith('/draft')) {
      const body = JSON.parse(String(options?.body));
      saved(body.agents[0]);
      if (body.agents[1].subAgentIds?.includes('parent')) return Response.json({detail:[{msg:'Agent composition cycle: parent -> delegate -> parent'}]}, {status:422});
      return Response.json({workspace:{...workspace,draft:body}});
    }
    if (path === '/api/workspaces') return Response.json({workspaces:[workspace]});
    if (path === '/api/registries') return Response.json({models:['m'],tools:[],callbacks:[]});
    return Response.json({hasGeminiKey:true});
  });
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole('button',{name:/Agents & Workflow/}));
  await user.selectOptions(screen.getByLabelText('Sub-agents: parent'),'delegate');
  await user.selectOptions(screen.getByLabelText('Agent tools: parent'),'worker');
  await user.type(screen.getByLabelText('Output key: parent'),'result');
  await user.click(screen.getByRole('button',{name:/Lưu Draft/i}));
  expect(saved).toHaveBeenCalledWith(expect.objectContaining({subAgentIds:['delegate'],agentToolIds:['worker'],outputKey:'result'}));
  await user.selectOptions(screen.getByLabelText('Sub-agents: delegate'),'parent');
  await user.click(screen.getByRole('button',{name:/Lưu Draft/i}));
  expect(await screen.findByText(/Agent composition cycle:/)).toBeTruthy();
  vi.unstubAllGlobals();
});
