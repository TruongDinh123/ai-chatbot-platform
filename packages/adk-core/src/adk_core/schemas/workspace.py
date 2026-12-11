"""Pydantic v2 schemas for multi-workspace ADK configuration (camelCase JSON compatible)."""

from __future__ import annotations

from graphlib import CycleError, TopologicalSorter
from typing import Annotated, Any, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from pydantic.alias_generators import to_camel

ALLOWED_MODELS: tuple[str, ...] = (
    "gemini-flash-latest",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-3.8-flash",
)


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


class ModelConfig(CamelModel):
    model: str = "gemini-flash-latest"
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_output_tokens: int = Field(default=2048, ge=128, le=8192)
    context_cache_ttl_seconds: int = Field(default=7200, ge=300, le=86400)
    enable_context_cache: bool = False
    llm_secret_ref: str | None = None

    @field_validator("model")
    @classmethod
    def validate_model(cls, value: str) -> str:
        if value not in ALLOWED_MODELS:
            raise ValueError(f'Model "{value}" không nằm trong danh sách cho phép: {ALLOWED_MODELS}')
        return value


class GuardrailConfig(CamelModel):
    enabled: bool = True
    block_prompt_injection: bool = True
    redact_pii: bool = True
    banned_patterns: list[str] = Field(default_factory=list)
    fallback_message: str = "Yêu cầu không phù hợp với chính sách an toàn của hệ thống."


class SkillReference(CamelModel):
    name: str = Field(min_length=1)
    content: str = ""


class SkillDef(CamelModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str = Field(min_length=1, max_length=1024)
    instructions: str = Field(min_length=1)
    references: list[SkillReference] = Field(default_factory=list)


class McpServerRef(CamelModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    transport: Literal["streamable_http", "sse"] = "streamable_http"
    endpoint_url: str = Field(min_length=1)
    auth_secret_ref: str = Field(min_length=1)
    allowed_tools: list[str] = Field(default_factory=list)
    enabled: bool = True


class CallbackRef(CamelModel):
    key: str = Field(min_length=1)
    config: dict[str, Any] = Field(default_factory=dict)


class AgentDef(CamelModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    model: str = "gemini-flash-latest"
    description: str = Field(min_length=1)
    instruction: str = Field(min_length=1)
    tool_ids: list[str] = Field(default_factory=list)
    mcp_server_ids: list[str] = Field(default_factory=list)
    sub_agent_ids: list[str] = Field(default_factory=list)
    agent_tool_ids: list[str] = Field(default_factory=list)
    output_key: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
    allowed_roles: list[Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1)]] = Field(default_factory=list)
    skill_ids: list[str] = Field(default_factory=list)
    memory_mode: Literal["none", "preload", "load"] = "preload"
    after_agent_callbacks: list[CallbackRef] = Field(default_factory=list)

    @field_validator("model")
    @classmethod
    def validate_model(cls, value: str) -> str:
        if value not in ALLOWED_MODELS:
            raise ValueError(f'Model "{value}" không nằm trong danh sách cho phép: {ALLOWED_MODELS}')
        return value


class NodeRetryConfig(CamelModel):
    max_attempts: int | None = Field(default=None, ge=1)
    initial_delay: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    max_delay: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    backoff_factor: float | None = Field(default=None, ge=1, allow_inf_nan=False)
    jitter: float | None = Field(default=None, ge=0, allow_inf_nan=False)


DEFAULT_ROUTE = "__DEFAULT__"


class RouterRule(CamelModel):
    source: Literal["last_output", "state"]
    path: str | None = None
    operator: Literal["eq", "neq", "contains", "in", "exists"]
    value: Any = None
    route: str = Field(min_length=1)
    normalize: Literal["trim_upper"] | None = None


class WorkflowNodeDef(CamelModel):
    id: str = Field(min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
    type: Literal["agent", "router", "tool", "join"]
    retry_config: NodeRetryConfig | None = None


class AgentNodeDef(WorkflowNodeDef):
    type: Literal["agent"]
    agent_id: str = Field(min_length=1)


class RouterNodeDef(WorkflowNodeDef):
    type: Literal["router"]
    rules: list[RouterRule] = Field(default_factory=list)
    default_route: Literal["__DEFAULT__"] = DEFAULT_ROUTE
    max_iterations: int | None = Field(default=None, ge=1)
    exit_route: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_loop_bound(self) -> RouterNodeDef:
        if self.exit_route is not None and self.max_iterations is None:
            self.max_iterations = 5
        if self.max_iterations is not None and self.exit_route is None:
            raise ValueError("A bounded router requires exitRoute")
        return self


class ToolNodeDef(WorkflowNodeDef):
    type: Literal["tool"]
    tool_id: str = Field(min_length=1)
    tool_args: dict[str, Any] = Field(default_factory=dict)
    output_key: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]+$")


class JoinNodeDef(WorkflowNodeDef):
    type: Literal["join"]


class WorkflowEdgeDef(CamelModel):
    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    route: str | None = Field(default=None, min_length=1)


class WorkflowDef(CamelModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
    nodes: list[Annotated[AgentNodeDef | RouterNodeDef | ToolNodeDef | JoinNodeDef, Field(discriminator="type")]] = Field(min_length=1)
    edges: list[WorkflowEdgeDef] = Field(min_length=1)


class WorkspaceConfig(CamelModel):
    schema_version: Literal[2] = 2
    model_config_obj: ModelConfig = Field(default_factory=ModelConfig, alias="modelConfig")
    system_rules: str = ""
    guardrails: GuardrailConfig = Field(default_factory=GuardrailConfig)
    skills: list[SkillDef] = Field(default_factory=list)
    mcp_servers: list[McpServerRef] = Field(default_factory=list)
    agents: list[AgentDef] = Field(min_length=1)
    workflow: WorkflowDef

    @model_validator(mode="before")
    @classmethod
    def upgrade_legacy_workflow(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schemaVersion", value.get("schema_version"))
        workflow = value.get("workflow")
        if version not in (None, 1) or not isinstance(workflow, dict) or "nodes" in workflow or "edges" in workflow:
            return value
        from adk_core.schemas.workflow_v1 import upgrade_workflow

        return {**value, "schemaVersion": 2, "workflow": upgrade_workflow(workflow)}

    @model_validator(mode="after")
    def validate_workflow(self) -> WorkspaceConfig:
        from adk_core.schemas.workflow_graph import validate_graph

        ids = {agent.id for agent in self.agents}
        if len(ids) != len(self.agents):
            raise ValueError("Duplicate agent ID")
        for item in self.workflow.nodes:
            if isinstance(item, AgentNodeDef) and item.agent_id not in ids:
                raise ValueError(f"Workflow node {item.id} references unknown agent {item.agent_id}")
        validate_graph(self.workflow)
        return self

    @model_validator(mode="after")
    def validate_connector_bindings(self) -> WorkspaceConfig:
        servers = {server.id: server for server in self.mcp_servers}
        if len(servers) != len(self.mcp_servers):
            raise ValueError("Duplicate MCP server ID")
        for agent in self.agents:
            for connector in agent.mcp_server_ids:
                server = servers.get(connector)
                if server is None or not server.enabled:
                    raise ValueError(f"Agent {agent.id}: MCP server {connector} is missing or disabled")
        return self

    @model_validator(mode="after")
    def validate_composition(self) -> WorkspaceConfig:
        ids = {agent.id for agent in self.agents}
        graph = TopologicalSorter()
        for agent in self.agents:
            children = agent.sub_agent_ids + agent.agent_tool_ids
            for child in children:
                if child not in ids:
                    raise ValueError(f'Agent "{agent.id}" references unknown workspace agent "{child}".')
            graph.add(agent.id, *children)
        try:
            graph.prepare()
        except CycleError as exc:
            path = " -> ".join(reversed(exc.args[1]))
            raise ValueError(f"Agent composition cycle: {path}") from exc
        return self


class WorkspaceCreateInput(CamelModel):
    id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5175"])
    config: WorkspaceConfig | None = None


class WorkspaceRecord(CamelModel):
    id: str = Field(min_length=1)
    slug: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = ""
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5175"])
    active_version: int = Field(default=1, ge=0)
    draft: WorkspaceConfig
    published: WorkspaceConfig
    updated_at: str
    published_at: str
