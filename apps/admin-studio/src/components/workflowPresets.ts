import { DEFAULT_ROUTE, type AgentDef, type WorkflowDef, type WorkflowNodeDef } from '../types';
export const presets = ['Single Agent', 'Router', 'Multi-step Pipeline'] as const;
export function preset(name: typeof presets[number], workflow: WorkflowDef, agents: AgentDef[]): WorkflowDef {
  const agent = (id: string, index: number): WorkflowNodeDef => ({id, type:'agent', agentId: agents[index % agents.length].id});
  const first = agent('first', 0), second = agent('second', 1);
  const entry = {source:'START', target:'first'};
  if (name === 'Single Agent') return {...workflow, nodes:[first], edges:[entry]};
  if (name === 'Multi-step Pipeline') return {...workflow, nodes:[first,second], edges:[entry,{source:'first',target:'second'}]};
  return {...workflow, nodes:[first,{id:'decision',type:'router',defaultRoute:DEFAULT_ROUTE,rules:[{source:'last_output',operator:'eq',value:'review',route:'review'}]}, second,agent('fallback',2)], edges:[entry,{source:'first',target:'decision'},{source:'decision',target:'second',route:'review'},{source:'decision',target:'fallback',route:DEFAULT_ROUTE}]};
}
