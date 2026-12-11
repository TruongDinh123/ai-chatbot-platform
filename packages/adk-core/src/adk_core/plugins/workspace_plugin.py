"""Global ADK BasePlugin registered on Runner/App for guardrails, RBAC, audit logging, and memory."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from adk_core.guardrails.guardrails import apply_output_guardrail, evaluate_input_guardrail
from adk_core.schemas.workspace import GuardrailConfig

logger = logging.getLogger("adk_core.plugin")


class WorkspaceCorePlugin(BasePlugin):
    """Centralized Runner-level plugin replacing scattered per-agent callbacks."""

    def __init__(
        self,
        workspace_id: str,
        guardrails: GuardrailConfig,
        *,
        auto_save_memory: bool = True,
        allowed_tool_names: set[str] | None = None,
    ) -> None:
        super().__init__(name=f"workspace_core_{workspace_id}")
        self.workspace_id = workspace_id
        self.guardrails = guardrails
        self.auto_save_memory = auto_save_memory
        self.allowed_tool_names = allowed_tool_names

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
        """Enforce workspace allowlist and log structured tool invocation."""
        try:
            if self.allowed_tool_names is not None and tool.name not in self.allowed_tool_names:
                return {
                    "status": "denied",
                    "message": f'Tool "{tool.name}" is not allowlisted for workspace "{self.workspace_id}".',
                }
            logger.info(
                json.dumps(
                    {
                        "event": "before_tool_call",
                        "workspace_id": self.workspace_id,
                        "tool": tool.name,
                        "session_id": tool_context.session.id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
            )
        except Exception as exc:  # pragma: no cover
            logger.exception("WorkspaceCorePlugin.before_tool_callback failed: %s", exc)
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
