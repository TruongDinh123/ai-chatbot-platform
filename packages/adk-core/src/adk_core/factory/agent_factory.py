"""Build ADK LlmAgents and inline SkillToolsets from validated WorkspaceConfig."""

from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.skills import models as skill_models
from google.adk.tools import load_memory, preload_memory
from google.adk.tools.skill_toolset import SkillToolset
from google.genai import types

from adk_core.registry.tool_registry import ToolRegistry
from adk_core.schemas.workspace import AgentDef, SkillDef, WorkspaceConfig


def build_skill_toolset(skills: list[SkillDef]) -> SkillToolset | None:
    """Convert WorkspaceConfig SkillDefs into an ADK SkillToolset."""
    if not skills:
        return None
    adk_skills: list[skill_models.Skill] = []
    for skill_def in skills:
        refs = {ref.name: ref.content for ref in skill_def.references}
        adk_skills.append(
            skill_models.Skill(
                frontmatter=skill_models.Frontmatter(
                    name=skill_def.name,
                    description=skill_def.description,
                ),
                instructions=skill_def.instructions,
                resources=skill_models.Resources(references=refs),
            )
        )
    return SkillToolset(skills=adk_skills)


def build_llm_agent(
    agent_def: AgentDef,
    config: WorkspaceConfig,
    tool_registry: ToolRegistry,
) -> LlmAgent:
    """Instantiate a single LlmAgent from AgentDef without per-agent callback clutter."""
    skill_map = {s.id: s for s in config.skills}
    resolved_skills: list[SkillDef] = []
    for skill_id in agent_def.skill_ids:
        if skill_id not in skill_map:
            raise ValueError(f'Agent "{agent_def.id}" tham chiếu skill "{skill_id}" không tồn tại.')
        resolved_skills.append(skill_map[skill_id])

    tools: list[object] = list(tool_registry.resolve_many(agent_def.tool_ids))
    skill_toolset = build_skill_toolset(resolved_skills)
    if skill_toolset is not None:
        tools.append(skill_toolset)

    if agent_def.memory_mode == "preload":
        tools.append(preload_memory)
    elif agent_def.memory_mode == "load":
        tools.append(load_memory)

    system_rules = config.system_rules.strip()
    instruction = f"{system_rules}\n\n{agent_def.instruction}" if system_rules else agent_def.instruction

    return LlmAgent(
        name=agent_def.name,
        model=agent_def.model,
        description=agent_def.description,
        instruction=instruction,
        tools=tools,
        generate_content_config=types.GenerateContentConfig(
            temperature=config.model_config_obj.temperature,
            max_output_tokens=config.model_config_obj.max_output_tokens,
        ),
    )
