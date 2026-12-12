export interface StreamChatOptions {
  apiBase: string;
  workspaceId: string;
  sessionId: string;
  message: string;
  userId?: string;
  roles?: string[];
  onChunk: (text: string, author?: string) => void;
  onGuardrail?: (reason: string) => void;
  onError?: (message: string) => void;
  onDone?: () => void;
}

/**
 * Client dùng chung cho cả Admin Studio Playground và website nhúng widget ngoài.
 */
export class ChatbotWidgetClient {
  async streamChat(opts: StreamChatOptions): Promise<void> {
    const base = opts.apiBase.replace(/\/+$/, '');
    const res = await fetch(`${base}/api/w/${encodeURIComponent(opts.workspaceId)}/chat?stream=1`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...(opts.userId ? { 'x-user-id': opts.userId } : {}),
        ...(opts.roles?.length ? { 'x-user-roles': opts.roles.join(',') } : {}),
      },
      body: JSON.stringify({
        includeTrace: false,
        sessionId: opts.sessionId,
        message: opts.message,
      }),
    });

    if (!res.ok || !res.body) {
      const text = await res.text().catch(() => res.statusText);
      opts.onError?.(text || `HTTP ${res.status}`);
      return;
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
        const line = frame
          .split('\n')
          .find((l) => l.startsWith('data: '));
        if (!line) continue;
        try {
          const payload = JSON.parse(line.slice(6)) as {
            type: 'meta' | 'node_start' | 'agent_transfer' | 'tool_call' | 'tool_result' | 'chunk' | 'guardrail' | 'error' | 'done';
            text?: string;
            author?: string;
            reason?: string;
            message?: string;
          };
          if (payload.type === 'chunk' && payload.text) {
            opts.onChunk(payload.text, payload.author);
          } else if (payload.type === 'guardrail') {
            opts.onGuardrail?.(payload.reason ?? 'Yêu cầu bị chặn bởi Guardrails.');
          } else if (payload.type === 'error') {
            opts.onError?.(payload.message ?? 'Lỗi xử lý chat.');
          } else if (payload.type === 'done') {
            opts.onDone?.();
          }
        } catch {
          // Bỏ qua frame không hợp lệ
        }
      }
    }
  }
}

/**
 * Đăng ký Web Component <chatbot-widget workspace="..." api-base="..."></chatbot-widget>
 * để nhúng trực tiếp vào bất kỳ website nào.
 */
export function registerChatbotWidget(tagName = 'chatbot-widget'): void {
  if (typeof window === 'undefined' || typeof customElements === 'undefined') return;
  if (customElements.get(tagName)) return;

  class ChatbotWidgetElement extends HTMLElement {
    private client = new ChatbotWidgetClient();
    private sessionId = `w_${Math.random().toString(36).slice(2, 10)}`;

    connectedCallback(): void {
      const workspaceId = this.getAttribute('workspace') ?? 'default-assistant';
      const apiBase = this.getAttribute('api-base') ?? '';
      const shadow = this.attachShadow({ mode: 'open' });
      shadow.innerHTML = `
        <style>
          :host { display: block; font-family: system-ui, sans-serif; max-width: 380px; }
          .box { border: 1px solid #cbd5e1; border-radius: 12px; background: #fff; color: #0f172a; overflow: hidden; }
          .hdr { padding: 10px 14px; font-weight: 600; font-size: 14px; background: #0f172a; color: #fff; }
          .log { height: 260px; overflow-y: auto; padding: 12px; font-size: 13px; display: flex; flex-direction: column; gap: 8px; }
          .msg { padding: 8px 10px; border-radius: 8px; white-space: pre-wrap; }
          .usr { background: #e2e8f0; align-self: flex-end; }
          .bot { background: #f1f5f9; align-self: flex-start; }
          form { display: flex; gap: 6px; padding: 8px; border-top: 1px solid #e2e8f0; }
          input { flex: 1; padding: 8px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 13px; }
          button { padding: 8px 12px; border: 0; border-radius: 6px; background: #2563eb; color: #fff; cursor: pointer; font-size: 13px; }
        </style>
        <div class="box">
          <div class="hdr">Trợ lý AI • ${workspaceId}</div>
          <div class="log" id="log"></div>
          <form id="frm"><input id="inp" placeholder="Nhập câu hỏi..." /><button type="submit">Gửi</button></form>
        </div>
      `;
      const log = shadow.getElementById('log')!;
      const inp = shadow.getElementById('inp') as HTMLInputElement;
      const frm = shadow.getElementById('frm') as HTMLFormElement;

      frm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const text = inp.value.trim();
        if (!text) return;
        inp.value = '';

        const uDiv = document.createElement('div');
        uDiv.className = 'msg usr';
        uDiv.textContent = text;
        log.appendChild(uDiv);

        const bDiv = document.createElement('div');
        bDiv.className = 'msg bot';
        log.appendChild(bDiv);

        await this.client.streamChat({
          apiBase,
          workspaceId,
          sessionId: this.sessionId,
          message: text,
          onChunk: (chunk) => {
            bDiv.textContent = (bDiv.textContent ?? '') + chunk;
            log.scrollTop = log.scrollHeight;
          },
          onGuardrail: (reason) => {
            bDiv.textContent = `[Guardrail] ${reason}`;
          },
          onError: (err) => {
            bDiv.textContent = `[Lỗi] ${err}`;
          },
        });
      });
    }
  }

  customElements.define(tagName, ChatbotWidgetElement);
}
