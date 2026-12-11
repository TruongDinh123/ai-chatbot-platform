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

export interface WorkflowDef {
  id: string;
  name: string;
  mode: 'single_agent' | 'routing_graph';
  entryAgentId: string;
  classifierAgentId?: string;
  routes: Record<string, string>;
  defaultAgentId?: string;
}

export interface ModelConfig {
  model: string;
  temperature: number;
  maxOutputTokens: number;
  contextCacheTtlSeconds: number;
  llmSecretRef?: string | null;
}

export interface WorkspaceConfig {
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
