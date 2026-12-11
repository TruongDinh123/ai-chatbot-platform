import type { SingleAgentCallback } from '@google/adk';
import type { CallbackRef } from '../schemas/workspace.js';

export interface RegisteredCallbackMeta {
  key: string;
  description: string;
}

export type CallbackFactory = (config: Record<string, unknown>) => SingleAgentCallback;

interface CallbackEntry {
  meta: RegisteredCallbackMeta;
  factory: CallbackFactory;
}

/**
 * Allowlist Registry chứa các Callback chuẩn đã kiểm duyệt.
 * Web Admin Studio chỉ gán key + config JSON; không bao giờ chạy eval/Function().
 */
export class CallbackRegistry {
  private readonly entries = new Map<string, CallbackEntry>();

  register(key: string, description: string, factory: CallbackFactory): void {
    this.entries.set(key, {
      meta: { key, description },
      factory,
    });
  }

  has(key: string): boolean {
    return this.entries.has(key);
  }

  resolve(ref: CallbackRef): SingleAgentCallback {
    const entry = this.entries.get(ref.key);
    if (!entry) {
      throw new Error(`Callback "${ref.key}" chưa được đăng ký trong allowlist CallbackRegistry.`);
    }
    return entry.factory(ref.config ?? {});
  }

  resolveMany(refs: CallbackRef[]): SingleAgentCallback[] {
    return refs.map((ref) => this.resolve(ref));
  }

  listMetadata(): RegisteredCallbackMeta[] {
    return Array.from(this.entries.values()).map((e) => e.meta);
  }
}

export function createDefaultCallbackRegistry(): CallbackRegistry {
  const registry = new CallbackRegistry();

  registry.register(
    'auto_save_memory',
    'Tự động lưu phiên hội thoại vào Long-term MemoryService sau mỗi lượt trả lời.',
    () => async (ctx) => {
      try {
        const memoryService = ctx.invocationContext.memoryService;
        if (memoryService) {
          await memoryService.addSessionToMemory(ctx.invocationContext.session);
        }
      } catch (err) {
        console.error('[CallbackError:auto_save_memory]', err);
      }
      return undefined;
    },
  );

  registry.register(
    'structured_audit_log',
    'Ghi log JSON có cấu trúc (invocationId, agent, workspaceId) phục vụ observability.',
    (cfg) => async (ctx) => {
      try {
        const level = typeof cfg.level === 'string' ? cfg.level : 'INFO';
        const workspaceId = ctx.state.get('user:workspace_id') ?? 'unknown';
        console.log(
          JSON.stringify({
            severity: level,
            event: 'after_agent_turn',
            invocationId: ctx.invocationId,
            agent: ctx.agentName,
            workspaceId,
            sessionId: ctx.session.id,
            timestamp: new Date().toISOString(),
          }),
        );
      } catch (err) {
        console.error('[CallbackError:structured_audit_log]', err);
      }
      return undefined;
    },
  );

  return registry;
}
