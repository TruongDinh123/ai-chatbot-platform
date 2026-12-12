export interface TraceEntry {
  type: string;
  author?: string;
  nodeId?: string;
  targetAgent?: string;
  toolName?: string;
  args?: unknown;
  result?: unknown;
  reason?: string;
  message?: string;
}

export function PlaygroundTracePanel({ entries }: { entries: TraceEntry[] }) {
  return <section aria-label="Execution trace"><strong>Execution trace</strong><ol>
    {entries.map((ev, i) => <li key={i}>
      <code>{ev.type}</code>{' '}{[ev.nodeId, ev.author, ev.targetAgent, ev.toolName, ev.reason, ev.message].filter(Boolean).join(' / ')}
      {ev.type === 'tool_call' && <pre>{JSON.stringify(ev.args, null, 2)}</pre>}
      {ev.type === 'tool_result' && <pre>{JSON.stringify(ev.result, null, 2)}</pre>}
    </li>)}
  </ol></section>;
}
