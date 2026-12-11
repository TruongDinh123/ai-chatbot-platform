import {
  InMemoryMemoryService,
  InMemorySessionService,
  Runner,
  stringifyContent,
  type BaseMemoryService,
  type BaseSessionService,
} from '@google/adk';
import { createUserContent } from '@google/genai';
import type { PlatformRegistries } from '../factory/agentFactory.js';
import { buildRootRunnable } from '../factory/workflowFactory.js';
import { applyOutputGuardrail, evaluateInputGuardrail } from '../guardrails/guardrails.js';
import type { WorkspaceRecord } from '../schemas/workspace.js';
import type { WorkspaceStore } from '../storage/workspaceStore.js';

export type ChatStreamEvent =
  | { type: 'meta'; workspaceId: string; version: number; sessionId: string }
  | { type: 'chunk'; author?: string; text: string }
  | { type: 'guardrail'; reason: string }
  | { type: 'error'; message: string }
  | { type: 'done' };

export interface StreamChatParams {
  workspaceId: string;
  userId: string;
  sessionId: string;
  message: string;
  roles?: string[];
  useDraft?: boolean;
}

interface CachedRunnerEntry {
  version: number;
  runner: Runner;
  workspace: WorkspaceRecord;
}

/**
 * Runtime Manager đa workspace: cache Runner theo workspaceId:version,
 * cô lập session/memory theo appName = "ws:<workspaceId>" và thực thi Guardrails.
 */
export class WorkspaceRuntimeManager {
  private readonly runnerCache = new Map<string, CachedRunnerEntry>();
  private readonly sessionService: BaseSessionService;
  private readonly memoryService: BaseMemoryService;

  constructor(
    private readonly store: WorkspaceStore,
    private readonly registries: PlatformRegistries,
    services?: {
      sessionService?: BaseSessionService;
      memoryService?: BaseMemoryService;
    },
  ) {
    this.sessionService = services?.sessionService ?? new InMemorySessionService();
    this.memoryService = services?.memoryService ?? new InMemoryMemoryService();
  }

  invalidate(workspaceId: string): void {
    this.runnerCache.delete(`${workspaceId}:published`);
    this.runnerCache.delete(`${workspaceId}:draft`);
  }

  private async getRunnerEntry(workspaceId: string, useDraft = false): Promise<CachedRunnerEntry> {
    const workspace = await this.store.getById(workspaceId);
    if (!workspace) {
      throw new Error(`Workspace "${workspaceId}" không tồn tại.`);
    }

    const cacheKey = `${workspaceId}:${useDraft ? 'draft' : 'published'}`;
    const targetVersion = useDraft
      ? Date.parse(workspace.updatedAt)
      : workspace.activeVersion;

    const cached = this.runnerCache.get(cacheKey);
    if (cached && cached.version === targetVersion) {
      return cached;
    }

    const config = useDraft ? workspace.draft : workspace.published;
    const rootRunnable = buildRootRunnable(config, this.registries);
    const runner = new Runner({
      appName: `ws:${workspace.id}`,
      agent: rootRunnable,
      sessionService: this.sessionService,
      memoryService: this.memoryService,
      autoCreateSession: false,
    });

    const entry: CachedRunnerEntry = { version: targetVersion, runner, workspace };
    this.runnerCache.set(cacheKey, entry);
    return entry;
  }

  async *streamChat(params: StreamChatParams): AsyncGenerator<ChatStreamEvent, void, void> {
    const entry = await this.getRunnerEntry(params.workspaceId, params.useDraft);
    const config = params.useDraft ? entry.workspace.draft : entry.workspace.published;

    yield {
      type: 'meta',
      workspaceId: entry.workspace.id,
      version: entry.workspace.activeVersion,
      sessionId: params.sessionId,
    };

    const guard = evaluateInputGuardrail(params.message, config.guardrails);
    if (!guard.allowed) {
      yield {
        type: 'guardrail',
        reason: guard.reason ?? config.guardrails.fallbackMessage,
      };
      yield { type: 'done' };
      return;
    }

    const appName = `ws:${entry.workspace.id}`;
    const existing = await this.sessionService.getSession({
      appName,
      userId: params.userId,
      sessionId: params.sessionId,
    });

    if (!existing) {
      await this.sessionService.createSession({
        appName,
        userId: params.userId,
        sessionId: params.sessionId,
        state: {
          'user:workspace_id': entry.workspace.id,
          'user:roles': params.roles ?? ['viewer'],
        },
      });
    }

    try {
      for await (const event of entry.runner.runAsync({
        userId: params.userId,
        sessionId: params.sessionId,
        newMessage: createUserContent(guard.sanitizedText),
      })) {
        const rawText = stringifyContent(event).trim();
        if (rawText) {
          const safeText = applyOutputGuardrail(rawText, config.guardrails);
          yield {
            type: 'chunk',
            author: event.author,
            text: safeText,
          };
        }
      }
      yield { type: 'done' };
    } catch (err) {
      yield {
        type: 'error',
        message: err instanceof Error ? err.message : 'Lỗi chạy ADK Runner.',
      };
    }
  }
}
