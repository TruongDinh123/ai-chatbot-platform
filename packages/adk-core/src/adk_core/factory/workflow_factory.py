"""Compile WorkspaceConfig into an ADK App (LlmAgent or ADK 2.0 Workflow + WorkspaceCorePlugin)."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.context import Context
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps import App
from google.adk.events import Event, EventActions
from google.adk.tools import BaseTool
from google.adk.workflow import DEFAULT_ROUTE, START, BaseNode, Edge, JoinNode, RetryConfig, Workflow, node

from adk_core.factory.agent_factory import ModelFactory, build_llm_agent
from adk_core.plugins.workspace_plugin import AgentToolPolicy, WorkspaceCorePlugin
from adk_core.registry.tool_registry import ToolRegistry
from adk_core.schemas.workspace import (
    AgentNodeDef, JoinNodeDef, RouterNodeDef, RouterRule, ToolNodeDef, WorkspaceConfig,
)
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
    root, _, _ = _compile_workspace(
        config, tool_registry, workspace_id, mcp_secret_provider,
        allow_local_dev, secret_provider, model_factory,
    )
    return root


def _build_agents(config, tool_registry, secret_provider, model_factory, workspace_id, mcp_secret_provider, allow_local_dev) -> dict[str, LlmAgent]:
    return {
        agent_def.id: build_llm_agent(
            agent_def, config, tool_registry,
            workspace_id=workspace_id, mcp_secret_provider=mcp_secret_provider, allow_local_dev=allow_local_dev,
            secret_provider=secret_provider, model_factory=model_factory,
        )
        for agent_def in config.agents
    }

_MISSING = object()


def _lookup(value: Any, path: str | None) -> Any:
    if path is None:
        return value
    for key in path.split("."):
        if isinstance(value, Mapping):
            value = value.get(key, _MISSING)
        else:
            return _MISSING
    return value


def _matches(rule: RouterRule, source: Any) -> bool:
    value = _lookup(source, rule.path)
    if rule.operator == "exists":
        return value is not _MISSING
    if value is _MISSING:
        return False
    if rule.normalize == "trim_upper":
        if not isinstance(value, str):
            return False
        value = value.strip().upper()
    if rule.operator == "eq":
        return value == rule.value
    if rule.operator == "neq":
        return value != rule.value
    container, member = (value, rule.value) if rule.operator == "contains" else (rule.value, value)
    if not isinstance(container, (str, list, Mapping)):
        return False
    try:
        return member in container
    except TypeError:
        return False


def _router_node(item: RouterNodeDef, name: str, retry: RetryConfig | None) -> BaseNode:
    @node(name=name, retry_config=retry)
    def route(ctx: Context, node_input: Any = None) -> Event:
        delta = {}
        selected = next(
            (rule.route for rule in item.rules if _matches(
                rule, ctx.state.to_dict() if rule.source == "state" else node_input,
            )),
            DEFAULT_ROUTE,
        )
        if item.max_iterations is not None:
            key = f"temp:loop_count:{item.id}"
            count = ctx.state.get(key, 0)
            if count >= item.max_iterations:
                selected = item.exit_route
            else:
                count += 1
            delta[key] = count
        return Event(actions=EventActions(route=selected, state_delta=delta))

    return route


def _tool_node(item: ToolNodeDef, name: str, registry: ToolRegistry, retry: RetryConfig | None) -> BaseNode:
    tool = registry.get(item.tool_id)

    @node(name=name, retry_config=retry)
    async def run_tool(ctx: Context) -> Event:
        # No model-controlled arguments: this is a deterministic registry call.
        args = deepcopy(item.tool_args)
        plugins = ctx.get_invocation_context().plugin_manager
        output = await plugins.run_before_tool_callback(tool=tool, tool_args=args, tool_context=ctx)
        if output is None:
            try:
                output = await tool.run_async(args=args, tool_context=ctx)
            except Exception as exc:
                output = await plugins.run_on_tool_error_callback(tool=tool, tool_args=args, tool_context=ctx, error=exc)
                if output is None:
                    raise
            altered = await plugins.run_after_tool_callback(tool=tool, tool_args=args, tool_context=ctx, result=output)
            if altered is not None:
                output = altered
        delta = {item.output_key: output} if item.output_key is not None else {}
        return Event(output=output, actions=EventActions(state_delta=delta))

    return run_tool


def _compile_root(config: WorkspaceConfig, agents: dict[str, LlmAgent], registry: ToolRegistry,
                  policies: dict[str, AgentToolPolicy], tool_nodes: dict[str, BaseTool]) -> BaseAgent | Workflow:
    workflow = config.workflow
    if len(workflow.nodes) == 1 and len(workflow.edges) == 1:
        only = workflow.nodes[0]
        if isinstance(only, AgentNodeDef) and only.retry_config is None:
            # Keep the native chat root, including legacy history and transfers.
            return agents[only.agent_id]

    compiled: dict[str, BaseNode] = {"START": START}
    reserved_names = {workflow.name, START.name}
    agent_names = set(policies)
    used_names = set(reserved_names)
    for item in workflow.nodes:
        agent = agents[item.agent_id] if isinstance(item, AgentNodeDef) else None
        if agent is not None and agent.name not in used_names:
            name = agent.name
        else:
            name = item.id
            while name in used_names or name in agent_names:
                name = f"graph_{name}"
        used_names.add(name)
        retry = RetryConfig(**item.retry_config.model_dump()) if item.retry_config else None
        if agent is not None:
            compiled[item.id] = node(agent, name=name, retry_config=retry)
            policies[name] = policies[agent.name]
        elif isinstance(item, RouterNodeDef):
            compiled[item.id] = _router_node(item, name, retry)
        elif isinstance(item, ToolNodeDef):
            compiled[item.id] = _tool_node(item, name, registry, retry)
            tool_nodes[name] = registry.get(item.tool_id)
        elif isinstance(item, JoinNodeDef):
            compiled[item.id] = JoinNode(name=name, retry_config=retry)

    routers = {item.id for item in workflow.nodes if isinstance(item, RouterNodeDef)}
    return Workflow(name=workflow.name, edges=[
        Edge(from_node=compiled[edge.source], to_node=compiled[edge.target],
             route=(edge.route or DEFAULT_ROUTE) if edge.source in routers else None)
        for edge in workflow.edges
    ])


def _compile_workspace(config, tool_registry, workspace_id, mcp_secret_provider,
                       allow_local_dev, secret_provider, model_factory):
    config.validate_workflow()
    agents = _build_agents(config, tool_registry, secret_provider, model_factory, workspace_id, mcp_secret_provider, allow_local_dev)
    policies = {}
    for definition in config.agents:
        agent = agents[definition.id]
        if agent.name in policies:
            raise ValueError("Agent names must be unique within a workspace.")
        policies[agent.name] = AgentToolPolicy.from_agent(agent, definition.allowed_roles)

    tool_nodes: dict[str, BaseTool] = {}
    root_node = _compile_root(config, agents, tool_registry, policies, tool_nodes)
    return root_node, policies, tool_nodes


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
    root_node, policies, tool_nodes = _compile_workspace(
        config, tool_registry, workspace_id, mcp_secret_provider,
        allow_local_dev, secret_provider, model_factory,
    )
    plugin = WorkspaceCorePlugin(
        workspace_id=workspace_id,
        guardrails=config.guardrails,
        auto_save_memory=True,
        agent_policies=policies,
        workflow_tools=tool_nodes,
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
