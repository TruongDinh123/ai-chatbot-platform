"""Compile WorkspaceConfig into an ADK App (LlmAgent or ADK 2.0 Workflow + WorkspaceCorePlugin)."""

from __future__ import annotations

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps import App
from google.adk.events import Event, EventActions
from google.adk.workflow import START, Workflow, node

from adk_core.factory.agent_factory import ModelFactory, build_llm_agent
from adk_core.plugins.workspace_plugin import WorkspaceCorePlugin
from adk_core.registry.tool_registry import ToolRegistry
from adk_core.schemas.workspace import WorkspaceConfig
from adk_core.services.secrets import SecretProvider


def build_root_runnable(
    config: WorkspaceConfig,
    tool_registry: ToolRegistry,
    *,
    secret_provider: SecretProvider | None = None,
    model_factory: ModelFactory | None = None,
) -> BaseAgent | Workflow:
    """Compile agents and workflow definition into an executable ADK root node."""
    agent_map: dict[str, LlmAgent] = {
        agent_def.id: build_llm_agent(
            agent_def, config, tool_registry,
            secret_provider=secret_provider, model_factory=model_factory,
        )
        for agent_def in config.agents
    }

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
    secret_provider: SecretProvider | None = None,
    model_factory: ModelFactory | None = None,
) -> App:
    """Wrap compiled root runnable in an ADK App with WorkspaceCorePlugin & optional ContextCacheConfig."""
    root_node = build_root_runnable(
        config, tool_registry, secret_provider=secret_provider, model_factory=model_factory,
    )

    allowed_tools: set[str] = set()
    for agent_def in config.agents:
        allowed_tools.update(agent_def.tool_ids)
        if agent_def.skill_ids:
            allowed_tools.update({"load_skill", "load_skill_resource", "run_skill_script"})
        if agent_def.memory_mode == "preload":
            allowed_tools.add("preload_memory")
        elif agent_def.memory_mode == "load":
            allowed_tools.add("load_memory")

    plugin = WorkspaceCorePlugin(
        workspace_id=workspace_id,
        guardrails=config.guardrails,
        auto_save_memory=True,
        allowed_tool_names=allowed_tools if allowed_tools else None,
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
