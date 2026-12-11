import {useState} from 'react';
import {ReactFlow, Background, Controls, MarkerType, Position, type XYPosition} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import './workflowCanvas.css';
import { preset, presets } from './workflowPresets';
import {WorkflowInspector} from './WorkflowInspector';
import {DEFAULT_ROUTE,type AgentDef,type RegistriesPayload,type WorkflowDef,type WorkflowNodeDef} from '../types';
export type EditorProps = {workflow: WorkflowDef; agents: AgentDef[]; tools: RegistriesPayload['tools']; onChange:(value:WorkflowDef)=>void};
export function WorkflowCanvasEditor({workflow,agents,tools,onChange}:EditorProps) {
  const [positions,setPositions]=useState<Record<string,XYPosition>>({});
  const [selected,setSelected]=useState<string>('');
  const [from,setFrom]=useState('START'), [to,setTo]=useState('');
  const node=workflow.nodes.find(n=>'node:'+n.id===selected);
  const index=selected.startsWith('edge:')?Number(selected.slice(5)):-1;
  const edge=workflow.edges[index];
  const isRouter=(id:string)=>workflow.nodes.some(n=>n.id===id && n.type==='router');
  function connect(source:string,target:string) {
    if(!target || target==='START') return;
    const route=isRouter(source)?DEFAULT_ROUTE:undefined;
    onChange({...workflow,edges:[...workflow.edges,{source,target,route}]}); setSelected('edge:'+workflow.edges.length);
  }
  function remove(ids:Set<string>,indices:Set<number>) {
    onChange({...workflow,nodes:workflow.nodes.filter(n=>!ids.has(n.id)),edges:workflow.edges.filter((e,i)=>!indices.has(i)&&!ids.has(e.source)&&!ids.has(e.target))}); setSelected('');
  }
  function add(type:WorkflowNodeDef['type']) {
    let suffix=1; while(workflow.nodes.some(n=>n.id===type+suffix)) suffix++;
    const id=type+suffix;
    const n:WorkflowNodeDef=type==='agent'?{id,type,agentId:agents[0].id}:type==='tool'?{id,type,toolId:tools[0].id}:type==='router'?{id,type,defaultRoute:DEFAULT_ROUTE,rules:[]}:{id,type};
    onChange({...workflow,nodes:[...workflow.nodes,n]}); setSelected('node:'+id);
  }
  const nodes=[{id:'START',type:'input',kind:'Entry'},...workflow.nodes.map(n=>({id:n.id,type:'default',kind:n.type}))].map((n,i)=>({...n,
    data:{label:<><small>{n.kind.toUpperCase()}</small><br/>{n.id}</>}, position:positions[n.id]??{x:180*(i%3)+20,y:100*Math.floor(i/3)+40}, sourcePosition:Position.Right,targetPosition:Position.Left,
    selected:selected==='node:'+n.id, deletable:n.id!=='START'}));
  const edges=workflow.edges.map((e,i)=>({...e,id:'edge:'+i, selected:index===i, label:isRouter(e.source)?(!e.route||e.route===DEFAULT_ROUTE?'DEFAULT_ROUTE':e.route):undefined, markerEnd:{type:MarkerType.ArrowClosed}}));
  const selectNode=(id:string)=>setSelected('node:'+id);
  return <section className="card workflow-editor"><h3>Workflow</h3><div className="workflow-bar">{presets.map(name=><button key={name} disabled={!agents.length} onClick={()=>{onChange(preset(name,workflow,agents));setPositions({});setSelected('');setFrom('START');setTo('')}}>{name}</button>)}</div>
    <div className="workflow-bar">{(['agent','router','tool','join'] as const).map(k=><button key={k} disabled={k==='agent'&&!agents.length||k==='tool'&&!tools.length} onClick={()=>add(k)}>Add {k}</button>)}</div>
    <div className="workflow-grid"><div className="workflow-surface">{typeof ResizeObserver!=='undefined' && <ReactFlow nodes={nodes} edges={edges} onConnect={c=>connect(c.source,c.target)} onNodeClick={(_,n)=>selectNode(n.id)} onEdgeClick={(_,e)=>setSelected(e.id)} onPaneClick={()=>setSelected('')}
      onNodesChange={changes=>setPositions(prev=>{const next={...prev};for(const c of changes) if(c.type==='position' && c.position) next[c.id]=c.position;return next})}
      onDelete={({nodes:ns,edges:es})=>remove(new Set(ns.map(n=>n.id)),new Set(es.map(e=>Number(e.id.slice(5)))))} fitView><Background/><Controls/></ReactFlow>}</div>
    <aside><label>Inspector<select value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Select node or edge</option>{nodes.map(n=><option key={n.id} value={'node:'+n.id}>{n.id}</option>)}{edges.map(e=><option key={e.id} value={e.id}>{e.source} → {e.target}</option>)}</select></label>
      {node && <WorkflowInspector key={node.id} node={node} agents={agents} tools={tools} change={n=>onChange({...workflow,nodes:workflow.nodes.map(old=>old.id===n.id?n:old)})} remove={()=>remove(new Set([node.id]),new Set())}/>}
      {edge && <><h4>{edge.source} → {edge.target}</h4>{isRouter(edge.source) && <label>Edge route<input placeholder="DEFAULT_ROUTE" value={edge.route===DEFAULT_ROUTE?'':edge.route??''} onChange={e=>onChange({...workflow,edges:workflow.edges.map((old,i)=>i===index?{...old,route:e.target.value||DEFAULT_ROUTE}:old)})}/></label>}<button onClick={()=>remove(new Set(),new Set([index]))}>Delete edge</button></>}
    </aside></div><details><summary>Connect nodes by ID</summary><label>From<select value={from} onChange={e=>setFrom(e.target.value)}>{nodes.map(n=><option key={n.id}>{n.id}</option>)}</select></label><label>To<select value={to} onChange={e=>setTo(e.target.value)}><option value="">Select target</option>{workflow.nodes.map(n=><option key={n.id}>{n.id}</option>)}</select></label><button disabled={!nodes.some(n=>n.id===from)||!workflow.nodes.some(n=>n.id===to)} onClick={()=>connect(from,to)}>Connect</button></details></section>;
}
