"""Compile WorkspaceConfig into an ADK App (LlmAgent or ADK 2.0 Workflow + WorkspaceCorePlugin)."""

from __future__ import annotations

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps import App
from google.adk.events import Event, EventActions
from google.adk.workflow import START, Workflow, node

from adk_core.factory.agent_factory import ModelFactory, build_llm_agent
from adk_core.plugins.workspace_plugin import AgentToolPolicy, WorkspaceCorePlugin
from adk_core.registry.tool_registry import ToolRegistry
from adk_core.schemas.workspace import WorkspaceConfig
from adk_core.services.secrets import SecretProvider


def build_root_runnable(
    config: WorkspaceConfig,
    tool_registry: ToolRegistry,
    *,
    workspace_id: str | None = None,
    mcp_secret_provider: SecretProvider | None = None,
    allow_local_dev: bool = False,
    secret_provider: SecretProvider | None = None,
    model_factory: ModelFactory | None = None,
) -> BaseAgent | Workflow:
    """Compile agents and workflow definition into an executable ADK root node."""
    return _compile_root(config, _build_agents(config, tool_registry, secret_provider, model_factory, workspace_id, mcp_secret_provider, allow_local_dev))


def _build_agents(config, tool_registry, secret_provider, model_factory, workspace_id, mcp_secret_provider, allow_local_dev) -> dict[str, LlmAgent]:
    return {
        agent_def.id: build_llm_agent(
            agent_def, config, tool_registry,
            workspace_id=workspace_id, mcp_secret_provider=mcp_secret_provider, allow_local_dev=allow_local_dev,
            secret_provider=secret_provider, model_factory=model_factory,
        )
        for agent_def in config.agents
    }

def _compile_root(config: WorkspaceConfig, agent_map: dict[str, LlmAgent]) -> BaseAgent | Workflow:
    wf = config.workflow
    if wf.mode == "single_agent":
        if wf.entry_agent_id not in agent_map:
            raise ValueError(f'Workflow entryAgentId "{wf.entry_agent_id}" không tồn tại.')
        return agent_map[wf.entry_agent_id]

    classifier_id = wf.classifier_agent_id or wf.entry_agent_id
    if classifier_id not in agent_map:
        raise ValueError(f'Workflow classifierAgentId "{classifier_id}" không tồn tại.')
    classifier_agent = agent_map[classifier_id]

    if not wf.routes:
        raise ValueError("Workflow chế độ routing_graph phải khai báo ít nhất 1 route.")

    route_targets: dict[str, LlmAgent] = {}
    for route_key, target_id in wf.routes.items():
        if target_id not in agent_map:
            raise ValueError(f'Route "{route_key}" trỏ tới agent "{target_id}" không tồn tại.')
        route_targets[route_key.strip().upper()] = agent_map[target_id]

    default_target_id = wf.default_agent_id or next(iter(wf.routes.values()))
    if default_target_id not in agent_map:
        raise ValueError(f'Workflow defaultAgentId "{default_target_id}" không tồn tại.')
    default_key = next(
        (k.strip().upper() for k, v in wf.routes.items() if v == default_target_id),
        next(iter(route_targets.keys())),
    )

    @node(name="intent_router")
    def intent_router(intent_label: str = "") -> Event:
        normalized = (intent_label or "").strip().upper()
        selected = normalized if normalized in route_targets else default_key
        return Event(author="intent_router", actions=EventActions(route=selected))

    return Workflow(
        name=wf.name,
        edges=[
            (START, classifier_agent, intent_router),
            (intent_router, route_targets),
        ],
    )


def build_workspace_app(
    workspace_id: str,
    config: WorkspaceConfig,
    tool_registry: ToolRegistry,
    *,
    mcp_secret_provider: SecretProvider | None = None,
    allow_local_dev: bool = False,
    secret_provider: SecretProvider | None = None,
    model_factory: ModelFactory | None = None,
) -> App:
    """Wrap compiled root runnable in an ADK App with WorkspaceCorePlugin & optional ContextCacheConfig."""
    agents = _build_agents(config, tool_registry, secret_provider, model_factory, workspace_id, mcp_secret_provider, allow_local_dev)
    root_node = _compile_root(config, agents)
    policies = {}
    for definition in config.agents:
        agent = agents[definition.id]
        if agent.name in policies:
            raise ValueError("Agent names must be unique within a workspace.")
        policies[agent.name] = AgentToolPolicy.from_agent(agent, definition.allowed_roles)

    plugin = WorkspaceCorePlugin(
        workspace_id=workspace_id,
        guardrails=config.guardrails,
        auto_save_memory=True,
        agent_policies=policies,
    )

    context_cache = (
        ContextCacheConfig(
            min_tokens=2048,
            ttl_seconds=config.model_config_obj.context_cache_ttl_seconds,
        )
        if config.model_config_obj.enable_context_cache
        else None
    )

    return App(
        name=f"ws_{workspace_id}",
        root_agent=root_node,
        plugins=[plugin],
        context_cache_config=context_cache,
    )
