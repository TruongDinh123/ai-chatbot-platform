export interface SkillDef {
  id: string;
  name: string;
  description: string;
  instructions: string;
  references: Array<{ name: string; content: string }>;
}

export interface McpServerRef {
  id: string;
  name: string;
  endpointUrl: string;
  authSecretRef: string;
  allowedTools: string[];
  enabled: boolean;
}

export interface CallbackRef {
  key: string;
  config: Record<string, unknown>;
}

export interface AgentDef {
  id: string;
  name: string;
  model: string;
  description: string;
  instruction: string;
  toolIds: string[];
  subAgentIds?: string[];
  agentToolIds?: string[];
  outputKey?: string | null;
  allowedRoles?: string[];
  skillIds: string[];
  mcpServerIds?: string[];
  memoryMode: 'none' | 'preload' | 'load';
  afterAgentCallbacks: CallbackRef[];
}

export const DEFAULT_ROUTE = '__DEFAULT__';

export interface NodeRetryConfig {
  maxAttempts?: number | null;
  initialDelay?: number | null;
  maxDelay?: number | null;
  backoffFactor?: number | null;
  jitter?: number | null;
}

export interface RouterRule {
  source: 'last_output' | 'state';
  path?: string | null;
  operator: 'eq' | 'neq' | 'contains' | 'in' | 'exists';
  value?: unknown;
  route: string;
  normalize?: 'trim_upper' | null;
}

export type WorkflowNodeDef = {
  id: string;
  retryConfig?: NodeRetryConfig | null;
} & (
  | { type: 'agent'; agentId: string }
  | { type: 'router'; rules: RouterRule[]; defaultRoute: typeof DEFAULT_ROUTE; maxIterations?: number | null; exitRoute?: string | null }
  | { type: 'tool'; toolId: string; toolArgs?: Record<string, unknown>; outputKey?: string | null }
  | { type: 'join' }
);

export interface WorkflowEdgeDef {
  source: string;
  target: string;
  route?: string | null;
}

export interface WorkflowDef {
  id: string;
  name: string;
  nodes: WorkflowNodeDef[];
  edges: WorkflowEdgeDef[];
}


export interface ModelConfig {
  model: string;
  temperature: number;
  maxOutputTokens: number;
  contextCacheTtlSeconds: number;
  llmSecretRef?: string | null;
}

export interface WorkspaceConfig {
  schemaVersion: 2;
  modelConfig: ModelConfig;
  systemRules: string;
  guardrails: {
    enabled: boolean;
    blockPromptInjection: boolean;
    redactPii: boolean;
    bannedPatterns: string[];
    fallbackMessage: string;
  };
  skills: SkillDef[];
  mcpServers: McpServerRef[];
  agents: AgentDef[];
  workflow: WorkflowDef;
}

export interface WorkspaceRecord {
  id: string;
  slug: string;
  name: string;
  description: string;
  corsOrigins: string[];
  activeVersion: number;
  draft: WorkspaceConfig;
  published: WorkspaceConfig;
  updatedAt: string;
  publishedAt: string;
}

export interface RegistriesPayload {
  models: string[];
  tools: Array<{ id: string; description: string; category: string }>;
  callbacks: Array<{ key: string; description: string }>;
}
