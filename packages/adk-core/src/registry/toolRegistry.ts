import { FunctionTool } from '@google/adk';
import { z } from 'zod';

export interface RegisteredToolMeta {
  id: string;
  description: string;
  category: string;
}

interface ToolEntry {
  meta: RegisteredToolMeta;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  tool: FunctionTool<any>;
}

/**
 * Allowlist Registry chứa các FunctionTool đã được kiểm duyệt sẵn.
 * Web Admin Studio chỉ chọn tool theo ID; tuyệt đối không chạy code từ UI.
 */
export class ToolRegistry {
  private readonly entries = new Map<string, ToolEntry>();

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  register(id: string, tool: FunctionTool<any>, category = 'general'): void {
    this.entries.set(id, {
      meta: {
        id,
        description: tool.description,
        category,
      },
      tool,
    });
  }

  has(id: string): boolean {
    return this.entries.has(id);
  }

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  get(id: string): FunctionTool<any> {
    const found = this.entries.get(id);
    if (!found) {
      throw new Error(`Tool "${id}" chưa được đăng ký trong allowlist ToolRegistry.`);
    }
    return found.tool;
  }

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  resolveMany(ids: string[]): FunctionTool<any>[] {
    return ids.map((id) => this.get(id));
  }

  listMetadata(): RegisteredToolMeta[] {
    return Array.from(this.entries.values()).map((e) => e.meta);
  }
}

export function createDefaultToolRegistry(): ToolRegistry {
  const registry = new ToolRegistry();

  registry.register(
    'get_current_time',
    new FunctionTool({
      name: 'get_current_time',
      description: 'Trả về ngày giờ hiện tại theo múi giờ chuẩn (mặc định Asia/Ho_Chi_Minh).',
      parameters: z.object({
        timeZone: z
          .string()
          .default('Asia/Ho_Chi_Minh')
          .describe('Tên múi giờ IANA, ví dụ Asia/Ho_Chi_Minh'),
      }),
      execute: async ({ timeZone }) => {
        const now = new Date();
        const formatted = new Intl.DateTimeFormat('vi-VN', {
          dateStyle: 'full',
          timeStyle: 'medium',
          timeZone,
        }).format(now);
        return {
          status: 'success',
          timeZone,
          iso: now.toISOString(),
          formatted,
        };
      },
    }),
    'utility',
  );

  registry.register(
    'get_workspace_info',
    new FunctionTool({
      name: 'get_workspace_info',
      description: 'Đọc thông tin ngữ cảnh workspace và vai trò của người dùng hiện tại từ Session State.',
      parameters: z.object({}),
      execute: async (_args, toolContext) => {
        const workspaceId = toolContext?.state?.get('user:workspace_id') ?? 'unknown';
        const roles = toolContext?.state?.get('user:roles') ?? [];
        return {
          status: 'success',
          workspaceId,
          roles,
        };
      },
    }),
    'context',
  );

  return registry;
}
