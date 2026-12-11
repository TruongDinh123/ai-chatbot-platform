// @vitest-environment jsdom
import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { App } from './App';
import { registerChatbotWidget } from '../../../packages/chat-widget/src/index';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const events = [{type:'meta'}, {type:'node_start', nodeId:'lookup'}, {type:'agent_transfer',targetAgent:'worker'}, {type:'tool_call',toolName:'search',args:{q:'sample'}}, {type:'tool_result',result:{answer:'internal result'}}, {type:'chunk',text:'Clean '}, {type:'chunk',text:'reply'}, {type:'done'}];
const stream = (items: object[]) => new Response(items.map(item => `data: ${JSON.stringify(item)}\n\n`).join(''));

test('Playground requests and displays an ordered trace with the response', async () => {
  const draft = {schemaVersion:2,agents: ['parent','delegate','worker'].map(id => ({id,name:id,model:'m',description:id,instruction:id,toolIds:[],skillIds:[],memoryMode:'none',afterAgentCallbacks:[]})), modelConfig:{model:'m',temperature:0.3,maxOutputTokens:1024,contextCacheTtlSeconds:7200},systemRules:'',guardrails:{bannedPatterns:[]},workflow:{id:'flow',name:'flow',nodes:[{id:'entry',type:'agent',agentId:'parent'}],edges:[{source:'START',target:'entry'}]},skills:[],mcpServers:[]};
  const workspace = {id:'alpha',name:'Alpha',corsOrigins:[],draft,published:draft};

  vi.stubGlobal('fetch', async (path:string, options?:RequestInit) => {
    if(path.includes('/chat?')) { expect(JSON.parse(String(options?.body)).includeTrace).toBe(true); return stream(events); }
    if(path === '/api/workspaces') return Response.json({workspaces:[workspace]});
    if(path === '/api/registries') return Response.json({models:['m'],tools:[],callbacks:[]});
    return Response.json({hasGeminiKey:true});
  });
  const user = userEvent.setup(); render(<App/>);
  await user.click(await screen.findByRole('button',{name:/Playground Chat/}));
  await user.type(screen.getByPlaceholderText(/test chatbot/), 'hello{Enter}');
  expect(await screen.findByText('Clean reply')).toBeTruthy();
  expect(screen.getAllByRole('listitem').map(el=>el.querySelector('code')?.textContent)).toEqual(['node_start','agent_transfer','tool_call','tool_result']);
  for(const label of ['lookup','worker','search','internal result']) expect(screen.getByLabelText('Execution trace').textContent).toContain(label);
});

test.each([['chunk','Clean reply'],['guardrail','Blocked'],['error','Unavailable']])('widget only renders public %s content', async (type,text) => {
  const fetch = vi.fn(async () => stream([...events.slice(0,5),{type,text,reason:text,message:text},{type:'done'}]));
  vi.stubGlobal('fetch',fetch); registerChatbotWidget();
  const widget = document.createElement('chatbot-widget'); document.body.append(widget);
  const root = widget.shadowRoot!;
  root.querySelector('input')!.value='hello'; fireEvent.submit(root.querySelector('form')!);
  await waitFor(()=>expect(root.querySelector('.bot')?.textContent).toContain(text));
  expect(root.querySelector('.log')?.textContent).not.toMatch(/lookup|worker|search|internal result/);
  widget.remove();
});