// @vitest-environment jsdom
import { expect, test, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { App } from './App';

test('switches workflow presets and saves exact v2 payload', async () => {
  const draft = {schemaVersion:2,agents: ['parent','delegate','worker'].map(id => ({id,name:id,model:'m',description:id,instruction:id,toolIds:[],skillIds:[],memoryMode:'none',afterAgentCallbacks:[]})), modelConfig:{model:'m',temperature:0.3,maxOutputTokens:1024,contextCacheTtlSeconds:7200},systemRules:'',guardrails:{bannedPatterns:[]},workflow:{id:'flow',name:'flow',nodes:[{id:'entry',type:'agent',agentId:'parent'}],edges:[{source:'START',target:'entry'}]},skills:[],mcpServers:[]};
  const workspace = {id:'alpha',name:'Alpha',corsOrigins:[],draft,published:draft};
  const saved = vi.fn();
  vi.stubGlobal('fetch', async (path:string, options?:RequestInit) => {
    if (path.endsWith('/publish')) return Response.json({detail:[{msg:'All workflow nodes must be reachable from START'}]}, {status:422});
    if (path.endsWith('/draft')) {
      const body = JSON.parse(String(options?.body));
      saved(body);
      if (body.agents[1].subAgentIds?.includes('parent')) return Response.json({detail:[{msg:'Agent composition cycle: parent -> delegate -> parent'}]}, {status:422});
      return Response.json({workspace:{...workspace,draft:body}});
    }
    if (path === '/api/workspaces') return Response.json({workspaces:[workspace]});
    if (path === '/api/registries') return Response.json({models:['m'],tools:[],callbacks:[]});
    return Response.json({hasGeminiKey:true});
  });
  vi.stubGlobal("ResizeObserver", class { observe(){} unobserve(){} disconnect(){} });
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole('button',{name:/Agents & Workflow/}));
  for (const name of ['Router','Multi-step Pipeline','Single Agent']) {
    await user.click(screen.getByRole('button',{name}));
    await user.click(screen.getByRole('button',{name:/Lưu Draft/i}));
  }
  expect(saved.mock.calls[0][0].workflow.nodes.map((n:{type:string})=>n.type)).toContain('router');
  expect(saved.mock.calls[1][0].workflow.edges).toEqual([{source:'START',target:'first'},{source:'first',target:'second'}]);
  expect(saved.mock.calls[2][0]).toEqual({...draft, workflow:{...draft.workflow,nodes:[{id:'first',type:'agent',agentId:'parent'}],edges:[{source:'START',target:'first'}]}});
  await user.click(screen.getByRole('button',{name:'Add router'}));
  await user.click(screen.getByRole('button',{name:'Add rule'}));
  await user.selectOptions(screen.getByLabelText('Source'), 'state');
  await user.type(screen.getByLabelText('Path'), 'answer');
  await user.type(screen.getByLabelText('maxIterations'), '4');
  await user.type(screen.getByLabelText('exitRoute'), '__DEFAULT__');
  await user.type(screen.getByLabelText('maxAttempts'), '3');
  await user.click(screen.getByRole('button',{name:/Lưu Draft/i}));
  expect(saved.mock.lastCall?.[0].workflow.nodes[1]).toEqual({id:'router1',type:'router',defaultRoute:'__DEFAULT__',maxIterations:4,exitRoute:'__DEFAULT__',retryConfig:{maxAttempts:3},rules:[{source:'state',path:'answer',operator:'exists',route:'match'}]});
  await user.click(screen.getByRole('button',{name:'Delete node'}));
  await user.click(screen.getByRole('button',{name:/Lưu Draft/i}));
  expect(saved.mock.lastCall?.[0].workflow.nodes).toHaveLength(1);
  await user.click(screen.getByRole('button',{name:'Router'}));
  await user.click(screen.getByText('Connect nodes by ID'));
  await user.selectOptions(screen.getByLabelText('From'),'decision');
  await user.selectOptions(screen.getByLabelText('To'),'first');
  await user.click(screen.getByRole('button',{name:'Connect'}));
  await user.type(screen.getByLabelText('Edge route'),'loop');
  await user.click(screen.getByRole('button',{name:/Lưu Draft/i}));
  expect(saved.mock.lastCall?.[0].workflow.edges.at(-1)).toEqual({source:'decision',target:'first',route:'loop'});
  await user.click(screen.getByRole('button',{name:'Delete edge'}));
  await user.click(screen.getByRole('button',{name:'Add join'}));
  await user.click(screen.getByRole('button',{name:/Publish lên Runtime/i}));
  expect(await screen.findByText('All workflow nodes must be reachable from START')).toBeTruthy();
  expect(saved.mock.lastCall?.[0].workflow.edges).toHaveLength(4);
  vi.unstubAllGlobals();
});
