import { promises as fs } from 'node:fs';
import * as path from 'node:path';
import {
  WorkspaceConfigSchema,
  WorkspaceCreateInputSchema,
  WorkspaceRecordSchema,
  type WorkspaceConfig,
  type WorkspaceCreateInput,
  type WorkspaceRecord,
} from '../schemas/workspace.js';

export interface WorkspaceStore {
  list(): Promise<WorkspaceRecord[]>;
  getById(id: string): Promise<WorkspaceRecord | null>;
  create(input: WorkspaceCreateInput): Promise<WorkspaceRecord>;
  updateDraft(id: string, draft: WorkspaceConfig): Promise<WorkspaceRecord>;
  publish(id: string): Promise<WorkspaceRecord>;
  delete(id: string): Promise<boolean>;
}

export function createDefaultWorkspaceConfig(name = 'Trợ lý Mặc định'): WorkspaceConfig {
  return WorkspaceConfigSchema.parse({
    modelConfig: {
      model: 'gemini-flash-latest',
      temperature: 0.3,
      maxOutputTokens: 2048,
      contextCacheTtlSeconds: 7200,
    },
    systemRules:
      'Luôn trả lời bằng tiếng Việt rõ ràng, trung thực, không tự bịa số liệu khi chưa gọi công cụ kiểm chứng.',
    guardrails: {
      enabled: true,
      blockPromptInjection: true,
      redactPii: true,
      bannedPatterns: [],
      fallbackMessage: 'Yêu cầu của bạn vượt ngoài chính sách an toàn của hệ thống.',
    },
    skills: [
      {
        id: 'standard-greeting',
        name: 'standard-greeting',
        description: 'Quy chuẩn chào hỏi và thu thập thông tin ban đầu từ người dùng.',
        instructions:
          'Khi người dùng bắt đầu hội thoại, chào lịch sự và hỏi rõ mục tiêu tra cứu hoặc nghiệp vụ cần hỗ trợ.',
        references: [],
      },
    ],
    mcpServers: [],
    agents: [
      {
        id: 'main_assistant',
        name: 'main_assistant',
        model: 'gemini-flash-latest',
        description: `Trợ lý tổng hợp cho workspace ${name}.`,
        instruction:
          'Bạn là trợ lý AI chuyên nghiệp. Sử dụng công cụ được cấp khi cần kiểm tra thời gian hoặc ngữ cảnh workspace.',
        toolIds: ['get_current_time', 'get_workspace_info'],
        skillIds: ['standard-greeting'],
        memoryMode: 'preload',
        afterAgentCallbacks: [
          { key: 'auto_save_memory', config: {} },
          { key: 'structured_audit_log', config: { level: 'INFO' } },
        ],
      },
    ],
    workflow: {
      id: 'default_wf',
      name: 'default_workflow',
      mode: 'single_agent',
      entryAgentId: 'main_assistant',
      routes: {},
    },
  });
}

/**
 * Lưu trữ cấu hình mỗi workspace thành 1 file JSON riêng biệt, ghi atomic (temp + rename).
 */
export class JsonFileWorkspaceStore implements WorkspaceStore {
  private seeded = false;

  constructor(private readonly dataDir: string) {}

  private filePath(id: string): string {
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id)) {
      throw new Error(`Workspace ID "${id}" không hợp lệ.`);
    }
    return path.join(this.dataDir, `${id}.json`);
  }

  private async ensureDirAndSeed(): Promise<void> {
    await fs.mkdir(this.dataDir, { recursive: true });
    if (this.seeded) return;
    const files = await fs.readdir(this.dataDir);
    if (files.filter((f) => f.endsWith('.json')).length === 0) {
      await this.create({
        id: 'default-assistant',
        name: 'Trợ lý AI Mặc định',
        description: 'Workspace mẫu khởi tạo sẵn để thử nghiệm cấu hình Agent, Skills, Guardrails và Chat.',
        corsOrigins: ['http://localhost:5175'],
      });
    }
    this.seeded = true;
  }

  private async writeAtomic(record: WorkspaceRecord): Promise<void> {
    const target = this.filePath(record.id);
    const temp = `${target}.${process.pid}.${Date.now()}.tmp`;
    await fs.writeFile(temp, JSON.stringify(record, null, 2), 'utf8');
    await fs.rename(temp, target);
  }

  async list(): Promise<WorkspaceRecord[]> {
    await this.ensureDirAndSeed();
    const entries = await fs.readdir(this.dataDir);
    const records: WorkspaceRecord[] = [];
    for (const file of entries) {
      if (!file.endsWith('.json')) continue;
      const raw = await fs.readFile(path.join(this.dataDir, file), 'utf8');
      records.push(WorkspaceRecordSchema.parse(JSON.parse(raw)));
    }
    return records.sort((a, b) => a.id.localeCompare(b.id));
  }

  async getById(id: string): Promise<WorkspaceRecord | null> {
    await this.ensureDirAndSeed();
    try {
      const raw = await fs.readFile(this.filePath(id), 'utf8');
      return WorkspaceRecordSchema.parse(JSON.parse(raw));
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code === 'ENOENT') return null;
      throw err;
    }
  }

  async create(rawInput: WorkspaceCreateInput): Promise<WorkspaceRecord> {
    await fs.mkdir(this.dataDir, { recursive: true });
    const input = WorkspaceCreateInputSchema.parse(rawInput);
    const target = this.filePath(input.id);

    try {
      await fs.access(target);
      throw new Error(`Workspace "${input.id}" đã tồn tại.`);
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code !== 'ENOENT') throw err;
    }

    const now = new Date().toISOString();
    const initialConfig = input.config
      ? WorkspaceConfigSchema.parse(input.config)
      : createDefaultWorkspaceConfig(input.name);

    const record = WorkspaceRecordSchema.parse({
      id: input.id,
      slug: input.id,
      name: input.name,
      description: input.description,
      corsOrigins: input.corsOrigins,
      activeVersion: 1,
      draft: initialConfig,
      published: initialConfig,
      updatedAt: now,
      publishedAt: now,
    });

    await this.writeAtomic(record);
    this.seeded = true;
    return record;
  }

  async updateDraft(id: string, rawDraft: WorkspaceConfig): Promise<WorkspaceRecord> {
    const existing = await this.getById(id);
    if (!existing) {
      throw new Error(`Không tìm thấy workspace "${id}".`);
    }
    const draft = WorkspaceConfigSchema.parse(rawDraft);
    const updated: WorkspaceRecord = WorkspaceRecordSchema.parse({
      ...existing,
      draft,
      updatedAt: new Date().toISOString(),
    });
    await this.writeAtomic(updated);
    return updated;
  }

  async publish(id: string): Promise<WorkspaceRecord> {
    const existing = await this.getById(id);
    if (!existing) {
      throw new Error(`Không tìm thấy workspace "${id}".`);
    }
    const now = new Date().toISOString();
    const updated: WorkspaceRecord = WorkspaceRecordSchema.parse({
      ...existing,
      activeVersion: existing.activeVersion + 1,
      published: existing.draft,
      updatedAt: now,
      publishedAt: now,
    });
    await this.writeAtomic(updated);
    return updated;
  }

  async delete(id: string): Promise<boolean> {
    await this.ensureDirAndSeed();
    try {
      await fs.unlink(this.filePath(id));
      return true;
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code === 'ENOENT') return false;
      throw err;
    }
  }
}
