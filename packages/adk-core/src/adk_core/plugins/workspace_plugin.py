"""Global ADK BasePlugin registered on Runner/App for guardrails, RBAC, audit logging, and memory."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.skill_toolset import SkillToolset
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from adk_core.guardrails.guardrails import apply_output_guardrail, evaluate_input_guardrail
from adk_core.schemas.workspace import GuardrailConfig

logger = logging.getLogger("adk_core.plugin")


@dataclass(frozen=True)
class AgentToolPolicy:
    tools: frozenset[str]
    roles: frozenset[str]
    skills: tuple[SkillToolset, ...]
    transfer_targets: frozenset[str] = frozenset()

    @classmethod
    def from_agent(cls, agent: LlmAgent, roles: list[str]) -> AgentToolPolicy:
        names = {tool.name for tool in agent.tools if isinstance(tool, BaseTool)}
        for toolset in agent.tools:
            if isinstance(toolset, McpToolset) and isinstance(toolset.tool_filter, list):
                names.update(toolset.tool_filter)
        if agent.sub_agents:
            names.add("transfer_to_agent")
        return cls(frozenset(names), frozenset(roles), tuple(
            tool for tool in agent.tools if isinstance(tool, SkillToolset)
        ), frozenset(child.name for child in agent.sub_agents))

    async def permits_tool(self, name: str, context: ToolContext) -> bool:
        if name in self.tools:
            return True
        for skill in self.skills:
            if any(tool.name == name for tool in await skill.get_tools(context)):
                return True
        return False


class WorkspaceCorePlugin(BasePlugin):
    """Centralized Runner-level plugin replacing scattered per-agent callbacks."""

    def __init__(
        self,
        workspace_id: str,
        guardrails: GuardrailConfig,
        *,
        auto_save_memory: bool = True,
        agent_policies: dict[str, AgentToolPolicy] | None = None,
        workflow_tools: dict[str, BaseTool] | None = None,
    ) -> None:
        super().__init__(name=f"workspace_core_{workspace_id}")
        self.workspace_id = workspace_id
        self.guardrails = guardrails
        self.auto_save_memory = auto_save_memory
        self.agent_policies = dict(agent_policies or {})
        self.workflow_tools = dict(workflow_tools or {})

    async def before_model_callback(
        self,
        *,
        callback_context: Any,
        llm_request: LlmRequest,
    ) -> LlmResponse | None:
        """Screen latest user message before sending to the LLM."""
        try:
            if not llm_request.contents:
                return None
            last = llm_request.contents[-1]
            if last.role != "user" or not last.parts:
                return None
            text = " ".join(p.text for p in last.parts if getattr(p, "text", None))
            result = evaluate_input_guardrail(text, self.guardrails)
            if not result.allowed:
                return LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[types.Part.from_text(text=result.reason or self.guardrails.fallback_message)],
                    )
                )
        except Exception as exc:  # pragma: no cover - defensive plugin boundary
            logger.exception("WorkspaceCorePlugin.before_model_callback failed: %s", exc)
        return None

    async def after_model_callback(
        self,
        *,
        callback_context: Any,
        llm_response: LlmResponse,
    ) -> LlmResponse | None:
        """Redact PII in model output when enabled."""
        try:
            if not self.guardrails.enabled or not self.guardrails.redact_pii:
                return None
            content = getattr(llm_response, "content", None)
            if not content or not content.parts:
                return None
            changed = False
            new_parts: list[types.Part] = []
            for part in content.parts:
                text = getattr(part, "text", None)
                if text:
                    redacted = apply_output_guardrail(text, self.guardrails)
                    if redacted != text:
                        changed = True
                        new_parts.append(types.Part.from_text(text=redacted))
                        continue
                new_parts.append(part)
            if changed:
                llm_response.content = types.Content(role=content.role, parts=new_parts)
                return llm_response
        except Exception as exc:  # pragma: no cover - defensive plugin boundary
            logger.exception("WorkspaceCorePlugin.after_model_callback failed: %s", exc)
        return None

    async def before_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
    ) -> dict[str, Any] | None:
        """Deny unknown callers, unassigned tools, and roles outside the policy."""
        agent = getattr(tool_context, "agent_name", None)
        node_name = getattr(getattr(tool_context, "node", None), "name", None)
        roles: list[str] = []
        reason = None
        try:
            raw_roles = tool_context.state.get("user:roles", [])
            if isinstance(raw_roles, list) and all(isinstance(r, str) for r in raw_roles):
                roles = raw_roles
            policy = self.agent_policies.get(agent)
            if node_name in self.workflow_tools:
                # Static Workflow Nodes get precisely one registry binding;
                # model calls must still pass their own Agent policy below.
                agent = node_name
                if self.workflow_tools[node_name] is not tool:
                    reason = "tool_not_allowed"
            elif policy is None:
                reason = "unknown_agent"
            elif policy.roles and policy.roles.isdisjoint(roles):
                reason = "role_not_allowed"
            elif tool.name == "transfer_to_agent" and tool_args.get("agent_name") not in policy.transfer_targets:
                reason = "transfer_target_not_allowed"
            elif not await policy.permits_tool(tool.name, tool_context):
                reason = "tool_not_allowed"
        except Exception:
            reason = "policy_unavailable"
        audit = dict(workspace_id=self.workspace_id, agent_name=agent, tool_name=tool.name,
                     user_roles=roles, session_id=getattr(getattr(tool_context, "session", None), "id", None),
                     timestamp=datetime.now(timezone.utc).isoformat())
        if reason:
            logger.warning(json.dumps(dict(audit, event="tool_denied", reason=reason)))
            return {"status": "denied", "reason": reason, "tool_name": tool.name}
        logger.info(json.dumps(dict(audit, event="before_tool_call")))
        return None

    async def after_run_callback(self, *, invocation_context: Any) -> None:
        """Persist session to memory_service and emit structured audit log after run."""
        try:
            session = getattr(invocation_context, "session", None)
            memory_service = getattr(invocation_context, "memory_service", None)
            if self.auto_save_memory and memory_service is not None and session is not None:
                await memory_service.add_session_to_memory(session)
            logger.info(
                json.dumps(
                    {
                        "event": "after_run",
                        "workspace_id": self.workspace_id,
                        "invocation_id": getattr(invocation_context, "invocation_id", None),
                        "session_id": getattr(session, "id", None),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
            )
        except Exception as exc:  # pragma: no cover
            logger.exception("WorkspaceCorePlugin.after_run_callback failed: %s", exc)
