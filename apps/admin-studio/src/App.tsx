import { useEffect, useMemo, useState } from 'react';
import type {
  AgentDef,
  McpServerRef,
  RegistriesPayload,
  SkillDef,
  WorkspaceConfig,
  WorkspaceRecord,
} from './types';

type TabKey = 'params' | 'guardrails' | 'skills' | 'agents' | 'mcp' | 'playground';

interface ChatMessage {
  role: 'user' | 'bot' | 'warn';
  text: string;
}

export function App() {
  const [registries, setRegistries] = useState<RegistriesPayload>({
    models: ['gemini-flash-latest'],
    tools: [],
    callbacks: [],
  });
  const [workspaces, setWorkspaces] = useState<WorkspaceRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [draft, setDraft] = useState<WorkspaceConfig | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>('params');
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [hasGeminiKey, setHasGeminiKey] = useState<boolean>(true);

  // Create workspace inline form
  const [showCreate, setShowCreate] = useState(false);
  const [newWsId, setNewWsId] = useState('');
  const [newWsName, setNewWsName] = useState('');
  const [newWsDesc, setNewWsDesc] = useState('');

  // Playground chat
  const [sessionId, setSessionId] = useState('studio-session-1');
  const [rolesText, setRolesText] = useState('admin');
  const [useDraftInChat, setUseDraftInChat] = useState(true);
  const [chatInput, setChatInput] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatStreaming, setChatStreaming] = useState(false);

  const selectedWorkspace = useMemo(
    () => workspaces.find((w) => w.id === selectedId) ?? null,
    [workspaces, selectedId],
  );

  const hasUnpublishedChanges = useMemo(() => {
    if (!selectedWorkspace || !draft) return false;
    return JSON.stringify(draft) !== JSON.stringify(selectedWorkspace.published);
  }, [selectedWorkspace, draft]);

  async function loadInitial() {
    try {
      const [regRes, wsRes, healthRes] = await Promise.all([
        fetch('/api/registries'),
        fetch('/api/workspaces'),
        fetch('/health'),
      ]);
      if (regRes.ok) {
        setRegistries(await regRes.json());
      }
      if (healthRes.ok) {
        const h = await healthRes.json();
        setHasGeminiKey(Boolean(h.hasGeminiKey));
      }
      if (wsRes.ok) {
        const data = (await wsRes.json()) as { workspaces: WorkspaceRecord[] };
        setWorkspaces(data.workspaces);
        if (data.workspaces.length > 0) {
          const first = data.workspaces[0];
          setSelectedId(first.id);
          setDraft(structuredClone(first.draft));
        }
      }
    } catch (err) {
      setToast({
        kind: 'err',
        text: err instanceof Error ? err.message : 'Không kết nối được Runtime API (cổng 4000).',
      });
    }
  }

  useEffect(() => {
    void loadInitial();
  }, []);

  function selectWorkspace(ws: WorkspaceRecord) {
    setSelectedId(ws.id);
    setDraft(structuredClone(ws.draft));
    setMessages([]);
    setToast(null);
  }

  async function handleCreateWorkspace(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setToast(null);
    try {
      const res = await fetch('/api/workspaces', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id: newWsId.trim(),
          name: newWsName.trim(),
          description: newWsDesc.trim(),
          corsOrigins: ['http://localhost:5175'],
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || 'Tạo workspace thất bại.');
      const created = data.workspace as WorkspaceRecord;
      setWorkspaces((prev) => [...prev, created].sort((a, b) => a.id.localeCompare(b.id)));
      selectWorkspace(created);
      setShowCreate(false);
      setNewWsId('');
      setNewWsName('');
      setNewWsDesc('');
      setToast({ kind: 'ok', text: `Đã tạo workspace "${created.name}".` });
    } catch (err) {
      setToast({ kind: 'err', text: err instanceof Error ? err.message : 'Lỗi tạo workspace.' });
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveDraft() {
    if (!selectedWorkspace || !draft) return;
    setBusy(true);
    setToast(null);
    try {
      const res = await fetch(`/api/workspaces/${encodeURIComponent(selectedWorkspace.id)}/draft`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(draft),
      });
      const data = await res.json();
      if (!res.ok) {
        const details = Array.isArray(data.issues)
          ? data.issues.map((i: { path: string; message: string }) => `${i.path}: ${i.message}`).join(' | ')
          : Array.isArray(data.detail) ? data.detail.map((i: {msg: string}) => i.msg).join(' | ') : data.detail || data.message;
        throw new Error(details || 'Lưu draft thất bại.');
      }
      const updated = data.workspace as WorkspaceRecord;
      setWorkspaces((prev) => prev.map((w) => (w.id === updated.id ? updated : w)));
      setDraft(structuredClone(updated.draft));
      setToast({ kind: 'ok', text: 'Đã lưu cấu hình Draft thành công (đã kiểm tra Zod & build thử).' });
    } catch (err) {
      setToast({ kind: 'err', text: err instanceof Error ? err.message : 'Lỗi lưu draft.' });
    } finally {
      setBusy(false);
    }
  }

  async function handlePublish() {
    if (!selectedWorkspace || !draft) return;
    setBusy(true);
    setToast(null);
    try {
      // Save draft first so publish always deploys what user sees
      const saveRes = await fetch(`/api/workspaces/${encodeURIComponent(selectedWorkspace.id)}/draft`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(draft),
      });
      const saveData = await saveRes.json();
      if (!saveRes.ok) throw new Error(saveData.message || 'Cấu hình chưa hợp lệ.');

      const pubRes = await fetch(`/api/workspaces/${encodeURIComponent(selectedWorkspace.id)}/publish`, {
        method: 'POST',
      });
      const pubData = await pubRes.json();
      if (!pubRes.ok) throw new Error(pubData.message || 'Publish thất bại.');

      const published = pubData.workspace as WorkspaceRecord;
      setWorkspaces((prev) => prev.map((w) => (w.id === published.id ? published : w)));
      setDraft(structuredClone(published.draft));
      setToast({
        kind: 'ok',
        text: `Đã Publish workspace "${published.id}" lên phiên bản v${published.activeVersion}.`,
      });
    } catch (err) {
      setToast({ kind: 'err', text: err instanceof Error ? err.message : 'Lỗi publish.' });
    } finally {
      setBusy(false);
    }
  }

  async function handleSendChat(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedWorkspace || !chatInput.trim() || chatStreaming) return;
    const userText = chatInput.trim();
    setChatInput('');
    setMessages((prev) => [...prev, { role: 'user', text: userText }, { role: 'bot', text: '' }]);
    setChatStreaming(true);

    try {
      const res = await fetch(`/api/w/${encodeURIComponent(selectedWorkspace.id)}/chat?stream=1`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          'x-user-id': 'admin-studio-tester',
          'x-user-roles': rolesText,
        },
        body: JSON.stringify({
          sessionId,
          message: userText,
          useDraft: useDraftInChat,
        }),
      });

      if (!res.ok || !res.body) {
        throw new Error(await res.text());
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split('\n\n');
        buffer = frames.pop() ?? '';

        for (const frame of frames) {
          const line = frame.split('\n').find((l) => l.startsWith('data: '));
          if (!line) continue;
          const ev = JSON.parse(line.slice(6)) as {
            type: string;
            text?: string;
            reason?: string;
            message?: string;
          };
          if (ev.type === 'chunk' && ev.text) {
            setMessages((prev) => {
              const next = [...prev];
              const last = next[next.length - 1];
              if (last && last.role === 'bot') {
                next[next.length - 1] = {
                  role: 'bot',
                  text: last.text ? `${last.text}\n${ev.text}` : ev.text!,
                };
              }
              return next;
            });
          } else if (ev.type === 'guardrail') {
            setMessages((prev) => [
              ...prev.slice(0, -1),
              { role: 'warn', text: `[Guardrail chặn] ${ev.reason ?? ''}` },
            ]);
          } else if (ev.type === 'error') {
            setMessages((prev) => [
              ...prev.slice(0, -1),
              { role: 'warn', text: `[Lỗi Runtime] ${ev.message ?? ''}` },
            ]);
          }
        }
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev.slice(0, -1),
        { role: 'warn', text: err instanceof Error ? err.message : 'Lỗi kết nối chat.' },
      ]);
    } finally {
      setChatStreaming(false);
    }
  }

  function updateAgent(idx: number, patch: Partial<AgentDef>) {
    if (!draft) return;
    const nextAgents = draft.agents.map((a, i) => (i === idx ? { ...a, ...patch } : a));
    setDraft({ ...draft, agents: nextAgents });
  }

  function addNewAgent() {
    if (!draft) return;
    const n = draft.agents.length + 1;
    const id = `agent_${n}`;
    const newAgent: AgentDef = {
      id,
      name: id,
      model: draft.modelConfig.model,
      description: `Chuyên viên AI #${n}`,
      instruction: 'Trả lời chính xác dựa trên công cụ và quy tắc của workspace.',
      toolIds: [],
      skillIds: [],
      memoryMode: 'preload',
      afterAgentCallbacks: [{ key: 'structured_audit_log', config: { level: 'INFO' } }],
    };
    setDraft({ ...draft, agents: [...draft.agents, newAgent] });
  }

  function addNewSkill() {
    if (!draft) return;
    const n = draft.skills.length + 1;
    const slug = `custom-skill-${n}`;
    const skill: SkillDef = {
      id: slug,
      name: slug,
      description: 'Mô tả ngắn điều kiện kích hoạt skill.',
      instructions: '# Hướng dẫn thực thi\n1. Bước 1...\n2. Bước 2...',
      references: [],
    };
    setDraft({ ...draft, skills: [...draft.skills, skill] });
  }

  function addNewMcp() {
    if (!draft) return;
    const n = draft.mcpServers.length + 1;
    const item: McpServerRef = {
      id: `mcp-${n}`,
      name: `MCP Connector ${n}`,
      endpointUrl: 'https://mcp.example.com/sse',
      authSecretRef: 'SECRET_MCP_TOKEN',
      allowedTools: [],
      enabled: true,
    };
    setDraft({ ...draft, mcpServers: [...draft.mcpServers, item] });
  }

  return (
    <div className="layout">
      {/* Sidebar: Workspaces */}
      <aside className="sidebar">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <strong style={{ fontSize: 15 }}>ADK Web Studio</strong>
          <span className="badge">Control Plane</span>
        </div>

        <button className="btn btn-primary" type="button" onClick={() => setShowCreate((v) => !v)}>
          + Tạo Workspace mới
        </button>

        {showCreate && (
          <form className="card" onSubmit={handleCreateWorkspace}>
            <div className="field">
              <label>Workspace ID (kebab-case)</label>
              <input
                required
                placeholder="vd: crm-cskh"
                value={newWsId}
                onChange={(e) => setNewWsId(e.target.value)}
              />
            </div>
            <div className="field">
              <label>Tên dự án</label>
              <input
                required
                placeholder="vd: Trợ lý CSKH"
                value={newWsName}
                onChange={(e) => setNewWsName(e.target.value)}
              />
            </div>
            <div className="field">
              <label>Mô tả</label>
              <input
                placeholder="Mô tả ngắn..."
                value={newWsDesc}
                onChange={(e) => setNewWsDesc(e.target.value)}
              />
            </div>
            <button className="btn btn-success" type="submit" disabled={busy}>
              Khởi tạo
            </button>
          </form>
        )}

        <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>
          Danh sách Workspaces ({workspaces.length})
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {workspaces.map((ws) => (
            <button
              key={ws.id}
              type="button"
              className={`ws-item ${ws.id === selectedId ? 'active' : ''}`}
              onClick={() => selectWorkspace(ws)}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>{ws.name}</strong>
                <span className="badge badge-ok">v{ws.activeVersion}</span>
              </div>
              <span style={{ fontSize: 12, color: 'var(--muted)' }}>{ws.id}</span>
            </button>
          ))}
        </div>
      </aside>

      {/* Main Content */}
      <main className="main">
        {selectedWorkspace && draft ? (
          <>
            <header className="topbar">
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <strong style={{ fontSize: 16 }}>{selectedWorkspace.name}</strong>
                  <span className="badge badge-ok">Published v{selectedWorkspace.activeVersion}</span>
                  {hasUnpublishedChanges && (
                    <span className="badge badge-warn">Có thay đổi chưa Publish</span>
                  )}
                </div>
                <div style={{ fontSize: 12, color: 'var(--muted)' }}>
                  Endpoint chat: <code>POST /api/w/{selectedWorkspace.id}/chat</code>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 8 }}>
                <button className="btn" type="button" onClick={handleSaveDraft} disabled={busy}>
                  Lưu Draft
                </button>
                <button className="btn btn-success" type="button" onClick={handlePublish} disabled={busy}>
                  Publish lên Runtime
                </button>
              </div>
            </header>

            <nav className="tabs">
              {(
                [
                  ['params', '1. Tham số & Rules'],
                  ['guardrails', '2. Guardrails'],
                  ['skills', `3. Skills (${draft.skills.length})`],
                  ['agents', `4. Agents & Workflow (${draft.agents.length})`],
                  ['mcp', `5. MCP Connectors (${draft.mcpServers.length})`],
                  ['playground', '6. Playground Chat'],
                ] as Array<[TabKey, string]>
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`tab ${activeTab === key ? 'active' : ''}`}
                  onClick={() => setActiveTab(key)}
                >
                  {label}
                </button>
              ))}
            </nav>

            <div className="content">
              {toast && (
                <div className={`toast ${toast.kind === 'ok' ? 'toast-ok' : 'toast-err'}`}>
                  {toast.text}
                </div>
              )}

              {/* TAB 1: PARAMS & SYSTEM RULES */}
              {activeTab === 'params' && (
                <section className="card">
                  <h3 style={{ margin: 0 }}>Tham số Model mặc định &amp; Quy tắc toàn Workspace</h3>
                  <div className="row">
                    <div className="field">
                      <label>Model mặc định</label>
                      <select
                        value={draft.modelConfig.model}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            modelConfig: { ...draft.modelConfig, model: e.target.value },
                          })
                        }
                      >
                        {registries.models.map((m) => (
                          <option key={m} value={m}>
                            {m}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label>Temperature (0 - 2)</label>
                      <input
                        type="number"
                        step="0.1"
                        min={0}
                        max={2}
                        value={draft.modelConfig.temperature}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            modelConfig: {
                              ...draft.modelConfig,
                              temperature: Number(e.target.value),
                            },
                          })
                        }
                      />
                    </div>
                    <div className="field">
                      <label>Max Output Tokens</label>
                      <input
                        type="number"
                        min={128}
                        max={8192}
                        value={draft.modelConfig.maxOutputTokens}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            modelConfig: {
                              ...draft.modelConfig,
                              maxOutputTokens: Number(e.target.value),
                            },
                          })
                        }
                      />
                    </div>
                    <div className="field">
                      <label>Context Cache TTL (giây)</label>
                      <input
                        type="number"
                        min={300}
                        max={86400}
                        value={draft.modelConfig.contextCacheTtlSeconds}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            modelConfig: {
                              ...draft.modelConfig,
                              contextCacheTtlSeconds: Number(e.target.value),
                            },
                          })
                        }
                      />
                    </div>
                  </div>
                  <div className="field">
                    <label>System Rules dùng chung cho mọi Agent trong Workspace</label>
                    <textarea
                      value={draft.systemRules}
                      onChange={(e) => setDraft({ ...draft, systemRules: e.target.value })}
                    />
                  </div>
                </section>
              )}

              {/* TAB 2: GUARDRAILS */}
              {activeTab === 'guardrails' && (
                <section className="card">
                  <h3 style={{ margin: 0 }}>Guardrails &amp; Chống Prompt Injection</h3>
                  <div className="check-grid">
                    <label className="check-pill">
                      <input
                        type="checkbox"
                        checked={draft.guardrails.enabled}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            guardrails: { ...draft.guardrails, enabled: e.target.checked },
                          })
                        }
                      />
                      Bật Guardrails
                    </label>
                    <label className="check-pill">
                      <input
                        type="checkbox"
                        checked={draft.guardrails.blockPromptInjection}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            guardrails: {
                              ...draft.guardrails,
                              blockPromptInjection: e.target.checked,
                            },
                          })
                        }
                      />
                      Chặn Prompt Injection
                    </label>
                    <label className="check-pill">
                      <input
                        type="checkbox"
                        checked={draft.guardrails.redactPii}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            guardrails: { ...draft.guardrails, redactPii: e.target.checked },
                          })
                        }
                      />
                      Che PII (Email, SĐT, CCCD, Bearer Token)
                    </label>
                  </div>
                  <div className="field">
                    <label>Từ khóa / Mẫu cấm riêng (mỗi dòng 1 cụm từ)</label>
                    <textarea
                      value={draft.guardrails.bannedPatterns.join('\n')}
                      onChange={(e) =>
                        setDraft({
                          ...draft,
                          guardrails: {
                            ...draft.guardrails,
                            bannedPatterns: e.target.value
                              .split('\n')
                              .map((s) => s.trim())
                              .filter(Boolean),
                          },
                        })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Thông điệp phản hồi khi bị chặn</label>
                    <input
                      value={draft.guardrails.fallbackMessage}
                      onChange={(e) =>
                        setDraft({
                          ...draft,
                          guardrails: { ...draft.guardrails, fallbackMessage: e.target.value },
                        })
                      }
                    />
                  </div>
                </section>
              )}

              {/* TAB 3: SKILLS */}
              {activeTab === 'skills' && (
                <section className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <h3 style={{ margin: 0 }}>Skills (ADK SkillToolset — nạp động theo nhu cầu)</h3>
                    <button className="btn btn-primary" type="button" onClick={addNewSkill}>
                      + Thêm Skill
                    </button>
                  </div>

                  {draft.skills.map((sk, idx) => (
                    <div key={sk.id + idx} className="card" style={{ background: 'var(--bg)' }}>
                      <div className="row">
                        <div className="field">
                          <label>Skill Name (kebab-case)</label>
                          <input
                            value={sk.name}
                            onChange={(e) => {
                              const next = [...draft.skills];
                              next[idx] = { ...sk, id: e.target.value, name: e.target.value };
                              setDraft({ ...draft, skills: next });
                            }}
                          />
                        </div>
                        <div className="field">
                          <label>Description (dùng cho Skill Discovery)</label>
                          <input
                            value={sk.description}
                            onChange={(e) => {
                              const next = [...draft.skills];
                              next[idx] = { ...sk, description: e.target.value };
                              setDraft({ ...draft, skills: next });
                            }}
                          />
                        </div>
                      </div>
                      <div className="field">
                        <label>Nội dung SKILL.md (L2 Instructions)</label>
                        <textarea
                          value={sk.instructions}
                          onChange={(e) => {
                            const next = [...draft.skills];
                            next[idx] = { ...sk, instructions: e.target.value };
                            setDraft({ ...draft, skills: next });
                          }}
                        />
                      </div>
                      <div>
                        <button
                          type="button"
                          className="btn btn-danger"
                          onClick={() =>
                            setDraft({
                              ...draft,
                              skills: draft.skills.filter((_, i) => i !== idx),
                            })
                          }
                        >
                          Xóa Skill
                        </button>
                      </div>
                    </div>
                  ))}
                </section>
              )}

              {/* TAB 4: AGENTS & WORKFLOW */}
              {activeTab === 'agents' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                  <section className="card">
                    <h3 style={{ margin: 0 }}>Cấu hình Workflow Điều phối (ADK 2.0)</h3>
                    <div className="row">
                      <div className="field">
                        <label>Chế độ chạy</label>
                        <select
                          value={draft.workflow.mode}
                          onChange={(e) =>
                            setDraft({
                              ...draft,
                              workflow: {
                                ...draft.workflow,
                                mode: e.target.value as 'single_agent' | 'routing_graph',
                              },
                            })
                          }
                        >
                          <option value="single_agent">Single Agent</option>
                          <option value="routing_graph">ADK 2.0 Routing Graph</option>
                        </select>
                      </div>
                      <div className="field">
                        <label>
                          {draft.workflow.mode === 'single_agent'
                            ? 'Entry Agent'
                            : 'Classifier Agent (Node đầu tiên)'}
                        </label>
                        <select
                          value={
                            draft.workflow.mode === 'single_agent'
                              ? draft.workflow.entryAgentId
                              : draft.workflow.classifierAgentId || draft.workflow.entryAgentId
                          }
                          onChange={(e) =>
                            setDraft({
                              ...draft,
                              workflow: {
                                ...draft.workflow,
                                entryAgentId: e.target.value,
                                classifierAgentId: e.target.value,
                              },
                            })
                          }
                        >
                          {draft.agents.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.name} ({a.id})
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    {draft.workflow.mode === 'routing_graph' && (
                      <div className="field">
                        <label>Bảng Route JSON (ví dụ: {`{"DATA": "agent_2", "FAQ": "agent_3"}`})</label>
                        <textarea
                          value={JSON.stringify(draft.workflow.routes, null, 2)}
                          onChange={(e) => {
                            try {
                              const parsed = JSON.parse(e.target.value) as Record<string, string>;
                              setDraft({
                                ...draft,
                                workflow: { ...draft.workflow, routes: parsed },
                              });
                            } catch {
                              // Giữ nguyên khi đang gõ dở JSON
                            }
                          }}
                        />
                      </div>
                    )}
                  </section>

                  <section className="card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <h3 style={{ margin: 0 }}>Danh sách LlmAgent</h3>
                      <button className="btn btn-primary" type="button" onClick={addNewAgent}>
                        + Tạo Agent mới
                      </button>
                    </div>

                    {draft.agents.map((ag, idx) => (
                      <div key={ag.id} className="card" style={{ background: 'var(--bg)' }}>
                        <div className="row">
                          <div className="field">
                            <label>Agent Name</label>
                            <input
                              value={ag.name}
                              onChange={(e) => updateAgent(idx, { name: e.target.value })}
                            />
                          </div>
                          <div className="field">
                            <label>Model</label>
                            <select
                              value={ag.model}
                              onChange={(e) => updateAgent(idx, { model: e.target.value })}
                            >
                              {registries.models.map((m) => (
                                <option key={m} value={m}>
                                  {m}
                                </option>
                              ))}
                            </select>
                          </div>
                          <div className="field">
                            <label>Long Memory Mode</label>
                            <select
                              value={ag.memoryMode}
                              onChange={(e) =>
                                updateAgent(idx, {
                                  memoryMode: e.target.value as AgentDef['memoryMode'],
                                })
                              }
                            >
                              <option value="preload">PRELOAD_MEMORY</option>
                              <option value="load">LOAD_MEMORY (Agent tự gọi)</option>
                              <option value="none">Tắt Long Memory</option>
                            </select>
                          </div>
                        </div>

                        <div className="field">
                          <label>Description</label>
                          <input
                            value={ag.description}
                            onChange={(e) => updateAgent(idx, { description: e.target.value })}
                          />
                        </div>

                        <div className="field">
                          <label>Instruction (System Prompt của Agent)</label>
                          <textarea
                            value={ag.instruction}
                            onChange={(e) => updateAgent(idx, { instruction: e.target.value })}
                          />
                        </div>

                        <div className="field">
                          {(['subAgentIds', 'agentToolIds'] as const).map((field) => (
                            <label key={field}>
                              {field === 'subAgentIds' ? 'Sub-agents' : 'Agent tools'}: {ag.name}
                              <select multiple value={ag[field] ?? []} onChange={(e) => updateAgent(idx, {
                                [field]: Array.from(e.currentTarget.selectedOptions, option => option.value),
                              })}>
                                {draft.agents.filter(child => child.id !== ag.id).map(child => (
                                  <option key={child.id} value={child.id}>{child.name}</option>
                                ))}
                              </select>
                            </label>
                          ))}
                          <label>Output key: {ag.name}
                            <input value={ag.outputKey ?? ''} onChange={e => updateAgent(idx, {outputKey: e.target.value || null})} />
                          </label>
                        </div>
                        <div className="field">
                          <label>Tools (Chọn từ Allowlisted ToolRegistry)</label>
                          <div className="check-grid">
                            {registries.tools.map((t) => {
                              const checked = ag.toolIds.includes(t.id);
                              return (
                                <label key={t.id} className="check-pill" title={t.description}>
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={(e) => {
                                      const next = e.target.checked
                                        ? [...ag.toolIds, t.id]
                                        : ag.toolIds.filter((x) => x !== t.id);
                                      updateAgent(idx, { toolIds: next });
                                    }}
                                  />
                                  <code>{t.id}</code>
                                </label>
                              );
                            })}
                          </div>
                        </div>

                        <fieldset className="field">
                          <legend>MCP Connectors</legend>
                          <div className="check-grid">
                            {draft.mcpServers.filter((server) => server.enabled).map((server) => {
                              const ids = ag.mcpServerIds ?? [];
                              return <label key={server.id} className="check-pill">
                                <input type="checkbox" checked={ids.includes(server.id)}
                                  onChange={(e) => updateAgent(idx, { mcpServerIds: e.target.checked
                                    ? [...ids, server.id] : ids.filter((id) => id !== server.id) })} />
                                {server.name}
                              </label>;
                            })}
                          </div>
                        </fieldset>

                        <div className="field">
                          <label>Skills gắn cho Agent</label>
                          <div className="check-grid">
                            {draft.skills.map((s) => {
                              const checked = ag.skillIds.includes(s.id);
                              return (
                                <label key={s.id} className="check-pill">
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={(e) => {
                                      const next = e.target.checked
                                        ? [...ag.skillIds, s.id]
                                        : ag.skillIds.filter((x) => x !== s.id);
                                      updateAgent(idx, { skillIds: next });
                                    }}
                                  />
                                  {s.name}
                                </label>
                              );
                            })}
                          </div>
                        </div>

                        <div className="field">
                          <label>afterAgentCallback (Chọn từ Allowlisted CallbackRegistry)</label>
                          <div className="check-grid">
                            {registries.callbacks.map((cb) => {
                              const checked = ag.afterAgentCallbacks.some((c) => c.key === cb.key);
                              return (
                                <label key={cb.key} className="check-pill" title={cb.description}>
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={(e) => {
                                      const next = e.target.checked
                                        ? [...ag.afterAgentCallbacks, { key: cb.key, config: {} }]
                                        : ag.afterAgentCallbacks.filter((c) => c.key !== cb.key);
                                      updateAgent(idx, { afterAgentCallbacks: next });
                                    }}
                                  />
                                  <code>{cb.key}</code>
                                </label>
                              );
                            })}
                          </div>
                        </div>

                        {draft.agents.length > 1 && (
                          <div>
                            <button
                              type="button"
                              className="btn btn-danger"
                              onClick={() =>
                                setDraft({
                                  ...draft,
                                  agents: draft.agents.filter((_, i) => i !== idx),
                                })
                              }
                            >
                              Xóa Agent
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </section>
                </div>
              )}

              {/* TAB 5: MCP CONNECTORS */}
              {activeTab === 'mcp' && (
                <section className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <h3 style={{ margin: 0 }}>MCP Connectors theo từng Workspace</h3>
                    <button className="btn btn-primary" type="button" onClick={addNewMcp}>
                      + Thêm MCP Server
                    </button>
                  </div>
                  {draft.mcpServers.length === 0 && (
                    <div style={{ color: 'var(--muted)', fontSize: 13 }}>
                      Chưa khai báo MCP Server nào cho workspace này.
                    </div>
                  )}
                  {draft.mcpServers.map((m, idx) => (
                    <div key={m.id + idx} className="card" style={{ background: 'var(--bg)' }}>
                      <div className="row">
                        <div className="field">
                          <label>Tên Connector</label>
                          <input
                            value={m.name}
                            onChange={(e) => {
                              const next = [...draft.mcpServers];
                              next[idx] = { ...m, name: e.target.value };
                              setDraft({ ...draft, mcpServers: next });
                            }}
                          />
                        </div>
                        <div className="field">
                          <label>Endpoint URL (HTTPS bắt buộc ở production)</label>
                          <input
                            value={m.endpointUrl}
                            onChange={(e) => {
                              const next = [...draft.mcpServers];
                              next[idx] = { ...m, endpointUrl: e.target.value };
                              setDraft({ ...draft, mcpServers: next });
                            }}
                          />
                        </div>
                        <div className="field">
                          <label>Auth Secret Ref (Tên biến/secret, không nhập token)</label>
                          <input
                            value={m.authSecretRef}
                            onChange={(e) => {
                              const next = [...draft.mcpServers];
                              next[idx] = { ...m, authSecretRef: e.target.value };
                              setDraft({ ...draft, mcpServers: next });
                            }}
                          />
                        </div>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <label className="check-pill">
                          <input
                            type="checkbox"
                            checked={m.enabled}
                            onChange={(e) => {
                              const next = [...draft.mcpServers];
                              next[idx] = { ...m, enabled: e.target.checked };
                              setDraft({ ...draft, mcpServers: next });
                            }}
                          />
                          Kích hoạt
                        </label>
                        <button
                          type="button"
                          className="btn btn-danger"
                          onClick={() =>
                            setDraft({
                              ...draft,
                              mcpServers: draft.mcpServers.filter((_, i) => i !== idx),
                            })
                          }
                        >
                          Xóa Connector
                        </button>
                      </div>
                    </div>
                  ))}
                </section>
              )}

              {/* TAB 6: PLAYGROUND CHAT */}
              {activeTab === 'playground' && (
                <section className="card">
                  <h3 style={{ margin: 0 }}>Playground Chat trực tiếp (SSE Streaming)</h3>
                  {!hasGeminiKey && (
                    <div className="toast toast-err">
                      Backend <code>runtime-api</code> chưa có <code>GEMINI_API_KEY</code>. Hãy đặt key trong file{' '}
                      <code>.env</code> để gọi Gemini thật (Guardrails vẫn hoạt động ngay cả khi chưa có key).
                    </div>
                  )}
                  <div className="row">
                    <div className="field">
                      <label>Session ID</label>
                      <input value={sessionId} onChange={(e) => setSessionId(e.target.value)} />
                    </div>
                    <div className="field">
                      <label>x-user-roles (phân cách dấu phẩy)</label>
                      <input value={rolesText} onChange={(e) => setRolesText(e.target.value)} />
                    </div>
                    <div className="field" style={{ justifyContent: 'flex-end' }}>
                      <label className="check-pill">
                        <input
                          type="checkbox"
                          checked={useDraftInChat}
                          onChange={(e) => setUseDraftInChat(e.target.checked)}
                        />
                        Chạy bằng cấu hình Draft hiện tại
                      </label>
                    </div>
                  </div>

                  <div className="chat-box">
                    {messages.length === 0 && (
                      <div style={{ color: 'var(--muted)', fontSize: 13 }}>
                        Thử nhập tin nhắn bình thường hoặc thử câu prompt injection để kiểm chứng Guardrails.
                      </div>
                    )}
                    {messages.map((msg, i) => (
                      <div
                        key={i}
                        className={`msg ${
                          msg.role === 'user' ? 'msg-user' : 'msg-bot'
                        }`}
                        style={
                          msg.role === 'warn'
                            ? { borderColor: 'var(--danger)', color: 'var(--danger)' }
                            : undefined
                        }
                      >
                        {msg.text || '...'}
                      </div>
                    ))}
                  </div>

                  <form onSubmit={handleSendChat} style={{ display: 'flex', gap: 8 }}>
                    <input
                      style={{
                        flex: 1,
                        background: 'var(--bg)',
                        border: '1px solid var(--border)',
                        color: 'var(--text)',
                        borderRadius: 8,
                        padding: '9px 12px',
                      }}
                      placeholder="Nhập tin nhắn test chatbot..."
                      value={chatInput}
                      onChange={(e) => setChatInput(e.target.value)}
                    />
                    <button className="btn btn-primary" type="submit" disabled={chatStreaming}>
                      {chatStreaming ? 'Đang trả lời...' : 'Gửi'}
                    </button>
                  </form>
                </section>
              )}
            </div>
          </>
        ) : (
          <div className="content">
            <div className="card">Đang tải danh sách workspace từ Runtime API...</div>
          </div>
        )}
      </main>
    </div>
  );
}
