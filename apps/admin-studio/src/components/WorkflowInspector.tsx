import {useState} from 'react';
import type {RouterRule, WorkflowNodeDef} from '../types';
import type {EditorProps} from './WorkflowCanvasEditor';

function JsonInput({label,value,object,onChange}:{label:string;value:unknown;object?:boolean;onChange:(v:unknown)=>void}) {
  const [text,setText]=useState(JSON.stringify(value??(object?{}:null)));
  const [invalid,setInvalid]=useState(false);
  return <label>{label}<textarea value={text} aria-invalid={invalid} onChange={e=>{
    const raw=e.target.value; setText(raw);
    try { const parsed=JSON.parse(raw); if(object && (!parsed || typeof parsed!=='object'||Array.isArray(parsed))) throw Error(); onChange(parsed); setInvalid(false); } catch { setInvalid(true); }
  }}/>{invalid && <small role="alert">Invalid JSON. Only the last valid value will be saved.</small>}</label>;
}
export function WorkflowInspector({node,agents,tools,change,remove}:Pick<EditorProps,'agents'|'tools'>&{node:WorkflowNodeDef;change:(n:WorkflowNodeDef)=>void;remove:()=>void}) {
  function updateRule(i:number,patch:Partial<RouterRule>) {
    if(node.type==='router') change({...node,rules:node.rules.map((r,j)=>j===i?{...r,...patch}:r)});
  }
  return <><h4>{node.id}</h4>
    {node.type==='agent' && <label>Agent<select value={node.agentId} onChange={e=>change({...node,agentId:e.target.value})}>{agents.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label>}
    {node.type==='tool' && <><label>Tool<select value={node.toolId} onChange={e=>change({...node,toolId:e.target.value})}>{tools.map(t=><option key={t.id}>{t.id}</option>)}</select></label>
      <label>outputKey<input value={node.outputKey??''} onChange={e=>change({...node,outputKey:e.target.value||undefined})}/></label>
      <JsonInput label="toolArgs (JSON)" value={node.toolArgs} object onChange={v=>change({...node,toolArgs:v as Record<string,unknown>})}/></>}
    {node.type==='router' && <><p>Fallback: DEFAULT_ROUTE</p>{node.rules.map((rule,i)=><fieldset key={i}><legend>Rule {i+1}</legend>
      <label>Source<select value={rule.source} onChange={e=>updateRule(i,{source:e.target.value as RouterRule['source']})}><option>last_output</option><option>state</option></select></label>
      <label>Path<input value={rule.path??''} onChange={e=>updateRule(i,{path:e.target.value||undefined})}/></label>
      <label>Operator<select value={rule.operator} onChange={e=>updateRule(i,{operator:e.target.value as RouterRule['operator']})}>{['eq','neq','contains','in','exists'].map(k=><option key={k}>{k}</option>)}</select></label>
      {rule.operator!=='exists' && <JsonInput label="Value (JSON)" value={rule.value} onChange={value=>updateRule(i,{value})}/>}
      <label>Rule route<input value={rule.route} onChange={e=>updateRule(i,{route:e.target.value})}/></label>
      <button onClick={()=>change({...node,rules:node.rules.filter((_,j)=>j!==i)})}>Delete rule</button></fieldset>)}
      <button onClick={()=>change({...node,rules:[...node.rules,{source:'last_output',operator:'exists',route:'match'}]})}>Add rule</button>
      <label>maxIterations<input type="number" min="1" value={node.maxIterations??''} onChange={e=>change({...node,maxIterations:e.target.value?Number(e.target.value):undefined})}/></label>
      <label>exitRoute<input value={node.exitRoute??''} onChange={e=>change({...node,exitRoute:e.target.value||undefined})}/></label></>}
    {node.type==='join' && <p>Wait for all parallel predecessors.</p>}
    <fieldset><legend>Retry</legend>{(['maxAttempts','initialDelay','maxDelay','backoffFactor','jitter'] as const).map(k=><label key={k}>{k}<input type="number" step={k==='maxAttempts'?1:'any'} value={node.retryConfig?.[k]??''} onChange={e=>change({...node,retryConfig:{...node.retryConfig,[k]:e.target.value?Number(e.target.value):undefined}})}/></label>)}</fieldset>
    <button onClick={remove}>Delete node</button></>;
}
