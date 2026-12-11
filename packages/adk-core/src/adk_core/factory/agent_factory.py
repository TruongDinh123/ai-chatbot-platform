"""Build ADK LlmAgents and inline SkillToolsets from validated WorkspaceConfig."""

from __future__ import annotations

from collections.abc import Callable

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.google_llm import Gemini
from google.adk.skills import models as skill_models
from google.adk.tools import load_memory, preload_memory
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.skill_toolset import SkillToolset
from google.genai import types

from adk_core.registry.tool_registry import ToolRegistry
from adk_core.schemas.workspace import AgentDef, SkillDef, WorkspaceConfig
from adk_core.services.secrets import EnvSecretProvider, SecretNotFoundError, SecretProvider

# Receives the agent's configured model name and the resolved key (None for legacy configs).
ModelFactory = Callable[[str, str | None], BaseLlm]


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
    *,
    secret_provider: SecretProvider | None = None,
    model_factory: ModelFactory | None = None,
) -> LlmAgent:
    """Instantiate a single LlmAgent from AgentDef without per-agent callback clutter."""
    servers = {server.id: server for server in config.mcp_servers}
    for connector_id in agent_def.mcp_server_ids:
        server = servers.get(connector_id)
        if server is None or not server.enabled:
            raise ValueError(f"MCP server {connector_id} is missing or disabled")
        if secret_provider is None or isinstance(secret_provider, EnvSecretProvider):
            if not server.auth_secret_ref.startswith("MCP_SECRET_"):
                raise ValueError("MCP environment references must start with MCP_SECRET_")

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

    reference = config.model_config_obj.llm_secret_ref
    api_key = None
    if reference is not None:
        provider = secret_provider if secret_provider is not None else EnvSecretProvider()
        try:
            api_key = provider.resolve(reference)
        except SecretNotFoundError:
            raise SecretNotFoundError(reference) from None
        except Exception:
            raise ValueError("Could not resolve the workspace model Secret Reference.") from None

    model: str | BaseLlm = agent_def.model
    try:
        if model_factory is not None:
            model = model_factory(agent_def.model, api_key)
        elif api_key is not None:
            model = Gemini(model=agent_def.model, client_kwargs={"api_key": api_key})
    except Exception:
        # Model constructors may include credential-bearing arguments in their errors.
        raise ValueError("Could not initialize the workspace model.") from None

    definitions = {item.id: item for item in config.agents}

    def build_child(child_id: str) -> LlmAgent:
        return build_llm_agent(
            definitions[child_id], config, tool_registry,
            secret_provider=secret_provider, model_factory=model_factory,
        )

    tools.extend(AgentTool(agent=build_child(child)) for child in agent_def.agent_tool_ids)
    return LlmAgent(
        sub_agents=[build_child(child) for child in agent_def.sub_agent_ids],
        output_key=agent_def.output_key,
        name=agent_def.name,
        model=model,
        description=agent_def.description,
        instruction=instruction,
        tools=tools,
        generate_content_config=types.GenerateContentConfig(
            temperature=config.model_config_obj.temperature,
            max_output_tokens=config.model_config_obj.max_output_tokens,
        ),
    )
