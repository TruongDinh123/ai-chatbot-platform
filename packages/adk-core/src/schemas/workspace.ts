import { z } from 'zod';

export const ALLOWED_MODELS = [
  'gemini-flash-latest',
  'gemini-2.5-flash',
  'gemini-2.5-pro',
  'gemini-3.8-flash',
] as const;

export const AllowedModelSchema = z.enum(ALLOWED_MODELS);

export const ModelConfigSchema = z.object({
  model: AllowedModelSchema.default('gemini-flash-latest'),
  temperature: z.number().min(0).max(2).default(0.3),
  maxOutputTokens: z.number().int().min(128).max(8192).default(2048),
  contextCacheTtlSeconds: z.number().int().min(300).max(86400).default(7200),
});

export const GuardrailConfigSchema = z.object({
  enabled: z.boolean().default(true),
  blockPromptInjection: z.boolean().default(true),
  redactPii: z.boolean().default(true),
  bannedPatterns: z.array(z.string().min(1)).default([]),
  fallbackMessage: z
    .string()
    .min(1)
    .default('Yêu cầu không phù hợp với chính sách an toàn của hệ thống.'),
});

export const SkillDefSchema = z.object({
  id: z.string().min(1),
  name: z
    .string()
    .min(1)
    .max(64)
    .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'Tên Skill phải theo chuẩn kebab-case (a-z, 0-9, -)'),
  description: z.string().min(1).max(1024),
  instructions: z.string().min(1),
  references: z
    .array(
      z.object({
        name: z.string().min(1),
        content: z.string(),
      }),
    )
    .default([]),
});

export const McpServerRefSchema = z.object({
  id: z.string().min(1),
  name: z.string().min(1),
  endpointUrl: z.string().url(),
  authSecretRef: z.string().min(1),
  allowedTools: z.array(z.string().min(1)).default([]),
  enabled: z.boolean().default(true),
});

export const CallbackRefSchema = z.object({
  key: z.string().min(1),
  config: z.record(z.string(), z.unknown()).default({}),
});

export const AgentDefSchema = z.object({
  id: z.string().min(1),
  name: z
    .string()
    .min(1)
    .max(64)
    .regex(/^[a-zA-Z0-9_-]+$/, 'Tên Agent chỉ gồm chữ cái, số, _ hoặc -'),
  model: AllowedModelSchema.default('gemini-flash-latest'),
  description: z.string().min(1),
  instruction: z.string().min(1),
  toolIds: z.array(z.string().min(1)).default([]),
  skillIds: z.array(z.string().min(1)).default([]),
  memoryMode: z.enum(['none', 'preload', 'load']).default('preload'),
  afterAgentCallbacks: z.array(CallbackRefSchema).default([]),
});

export const WorkflowDefSchema = z.object({
  id: z.string().min(1),
  name: z
    .string()
    .min(1)
    .regex(/^[a-zA-Z0-9_-]+$/),
  mode: z.enum(['single_agent', 'routing_graph']).default('single_agent'),
  entryAgentId: z.string().min(1),
  classifierAgentId: z.string().optional(),
  routes: z.record(z.string(), z.string().min(1)).default({}),
  defaultAgentId: z.string().optional(),
});

export const WorkspaceConfigSchema = z.object({
  modelConfig: ModelConfigSchema.prefault({}),
  systemRules: z.string().default(''),
  guardrails: GuardrailConfigSchema.prefault({}),
  skills: z.array(SkillDefSchema).default([]),
  mcpServers: z.array(McpServerRefSchema).default([]),
  agents: z.array(AgentDefSchema).min(1, 'Workspace phải có ít nhất 1 Agent'),
  workflow: WorkflowDefSchema,
});

export const WorkspaceCreateInputSchema = z.object({
  id: z
    .string()
    .min(2)
    .max(64)
    .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'Workspace ID phải dạng kebab-case'),
  name: z.string().min(1).max(120),
  description: z.string().default(''),
  corsOrigins: z.array(z.string().min(1)).default(['http://localhost:5175']),
  config: WorkspaceConfigSchema.optional(),
});

export const WorkspaceRecordSchema = z.object({
  id: z.string().min(1),
  slug: z.string().min(1),
  name: z.string().min(1),
  description: z.string().default(''),
  corsOrigins: z.array(z.string()).default(['http://localhost:5175']),
  activeVersion: z.number().int().nonnegative().default(1),
  draft: WorkspaceConfigSchema,
  published: WorkspaceConfigSchema,
  updatedAt: z.string(),
  publishedAt: z.string(),
});

export type ModelConfig = z.infer<typeof ModelConfigSchema>;
export type GuardrailConfig = z.infer<typeof GuardrailConfigSchema>;
export type SkillDef = z.infer<typeof SkillDefSchema>;
export type McpServerRef = z.infer<typeof McpServerRefSchema>;
export type CallbackRef = z.infer<typeof CallbackRefSchema>;
export type AgentDef = z.infer<typeof AgentDefSchema>;
export type WorkflowDef = z.infer<typeof WorkflowDefSchema>;
export type WorkspaceConfig = z.infer<typeof WorkspaceConfigSchema>;
export type WorkspaceCreateInput = z.infer<typeof WorkspaceCreateInputSchema>;
export type WorkspaceRecord = z.infer<typeof WorkspaceRecordSchema>;
