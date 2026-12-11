import {
  LOAD_MEMORY,
  LlmAgent,
  PRELOAD_MEMORY,
  SkillToolset,
  type Skill,
  type ToolUnion,
} from '@google/adk';
import type { AgentDef, SkillDef, WorkspaceConfig } from '../schemas/workspace.js';
import type { CallbackRegistry } from '../registry/callbackRegistry.js';
import type { ToolRegistry } from '../registry/toolRegistry.js';

export interface PlatformRegistries {
  tools: ToolRegistry;
  callbacks: CallbackRegistry;
}

function toAdkSkill(def: SkillDef): Skill {
  const references: Record<string, string> = {};
  for (const ref of def.references) {
    references[ref.name] = ref.content;
  }
  return {
    frontmatter: {
      name: def.name,
      description: def.description,
    },
    instructions: def.instructions,
    resources: Object.keys(references).length > 0 ? { references } : undefined,
  };
}

/**
 * Biên dịch cấu hình AgentDef từ DB/JSON thành một LlmAgent thực thụ của Google ADK.
 */
export function buildAgentFromConfig(
  agentDef: AgentDef,
  workspaceConfig: WorkspaceConfig,
  registries: PlatformRegistries,
): LlmAgent {
  const tools: ToolUnion[] = registries.tools.resolveMany(agentDef.toolIds);

  if (agentDef.memoryMode === 'preload') {
    tools.push(PRELOAD_MEMORY);
  } else if (agentDef.memoryMode === 'load') {
    tools.push(LOAD_MEMORY);
  }

  if (agentDef.skillIds.length > 0) {
    const selectedSkills: Skill[] = agentDef.skillIds.map((skillId) => {
      const found = workspaceConfig.skills.find((s) => s.id === skillId || s.name === skillId);
      if (!found) {
        throw new Error(`Skill "${skillId}" không tồn tại trong workspace.`);
      }
      return toAdkSkill(found);
    });
    tools.push(new SkillToolset(selectedSkills));
  }

  const afterCallbacks = registries.callbacks.resolveMany(agentDef.afterAgentCallbacks);
  const rulesBlock = workspaceConfig.systemRules.trim();
  const fullInstruction = rulesBlock
    ? `${agentDef.instruction.trim()}\n\n[WORKSPACE RULES]\n${rulesBlock}`
    : agentDef.instruction.trim();

  return new LlmAgent({
    name: agentDef.name,
    model: agentDef.model || workspaceConfig.modelConfig.model,
    description: agentDef.description,
    instruction: fullInstruction,
    tools,
    generateContentConfig: {
      temperature: workspaceConfig.modelConfig.temperature,
      maxOutputTokens: workspaceConfig.modelConfig.maxOutputTokens,
    },
    afterAgentCallback: afterCallbacks.length > 0 ? afterCallbacks : undefined,
  });
}
