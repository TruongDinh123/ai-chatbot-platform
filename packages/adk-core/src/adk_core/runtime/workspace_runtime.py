"""Multi-workspace ADK RunnerRegistry & SSE streaming runtime."""

from __future__ import annotations

import logging
import re
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, AsyncGenerator

from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.apps import App
from google.adk.memory import BaseMemoryService
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService
from google.genai import types

from adk_core.factory.agent_factory import ModelFactory
from adk_core.factory.workflow_factory import build_workspace_app
from adk_core.guardrails.guardrails import apply_output_guardrail, evaluate_input_guardrail
from adk_core.registry.tool_registry import ToolRegistry
from adk_core.schemas.workspace import WorkspaceConfig, WorkspaceRecord
from adk_core.services.adk_services import create_memory_service, create_session_service
from adk_core.services.secrets import EnvSecretProvider, SecretProvider
from adk_core.storage.workspace_store import WorkspaceStore

logger = logging.getLogger(__name__)


_CREDENTIAL = re.compile(r"\b(?:Bearer\s+[^\s,;]+|AIza[\w-]+|sk-[\w-]+)", re.I)


def safe_text(value: str, config: WorkspaceConfig) -> str:
    return apply_output_guardrail(_CREDENTIAL.sub("[REDACTED]", value), config.guardrails)


def clean_trace(value: Any, config: WorkspaceConfig) -> Any:
    if isinstance(value, dict):
        return {
            safe_text(key, config): (
                "[REDACTED]" if any(word in key.lower().replace("_", "").replace("-", "")
                                    for word in ("authorization", "apikey", "token", "secret", "password"))
                else clean_trace(item, config)
            ) for key, item in value.items()
        }
    if isinstance(value, list):
        return [clean_trace(item, config) for item in value]
    if isinstance(value, str):
        return safe_text(value, config)
    return value


@dataclass(slots=True)
class CachedRunnerEntry:
    version_key: str
    runner: Runner
    workspace: WorkspaceRecord


class RunnerRegistry:
    """LRU cache of ADK Runners keyed by (workspace_id, mode) and version."""

    def __init__(self, max_entries: int = 128) -> None:
        self._max_entries = max_entries
        self._cache: OrderedDict[str, CachedRunnerEntry] = OrderedDict()

    def get(self, cache_key: str, version_key: str) -> CachedRunnerEntry | None:
        entry = self._cache.get(cache_key)
        if entry and entry.version_key == version_key:
            self._cache.move_to_end(cache_key)
            return entry
        return None

    def put(self, cache_key: str, entry: CachedRunnerEntry) -> None:
        self._cache[cache_key] = entry
        self._cache.move_to_end(cache_key)
        while len(self._cache) > self._max_entries:
            self._cache.popitem(last=False)

    def invalidate(self, workspace_id: str) -> None:
        self._cache.pop(f"{workspace_id}:published", None)
        self._cache.pop(f"{workspace_id}:draft", None)


class WorkspaceRuntimeManager:
    """Coordinates RunnerRegistry, SessionService, MemoryService, and Guardrails per workspace."""

    def __init__(
        self,
        store: WorkspaceStore,
        tool_registry: ToolRegistry,
        *,
        session_service: BaseSessionService | None = None,
        memory_service: BaseMemoryService | None = None,
        max_cached_runners: int = 128,
        mcp_secret_provider: SecretProvider | None = None,
        allow_local_dev: bool = False,
        secret_provider: SecretProvider | None = None,
        model_factory: ModelFactory | None = None,
    ) -> None:
        self.store = store
        self.mcp_secret_provider = mcp_secret_provider
        self.allow_local_dev = allow_local_dev
        self.tool_registry = tool_registry
        self.secret_provider = secret_provider if secret_provider is not None else EnvSecretProvider()
        self.model_factory = model_factory
        self.session_service = session_service or create_session_service()
        self.memory_service = memory_service or create_memory_service()
        self.runner_registry = RunnerRegistry(max_entries=max_cached_runners)

    def invalidate(self, workspace_id: str) -> None:
        self.runner_registry.invalidate(workspace_id)

    def compile_app(self, workspace_id: str, config: WorkspaceConfig) -> App:
        """Compile with the same dependencies for config validation and chat."""
        return build_workspace_app(
            workspace_id, config, self.tool_registry,
            mcp_secret_provider=self.mcp_secret_provider, allow_local_dev=self.allow_local_dev,
            secret_provider=self.secret_provider, model_factory=self.model_factory,
        )

    async def _get_runner_entry(self, workspace_id: str, use_draft: bool = False) -> CachedRunnerEntry:
        workspace = await self.store.get_by_id(workspace_id)
        if not workspace:
            raise ValueError(f'Workspace "{workspace_id}" không tồn tại.')

        mode = "draft" if use_draft else "published"
        cache_key = f"{workspace_id}:{mode}"
        version_key = workspace.updated_at if use_draft else str(workspace.active_version)

        cached = self.runner_registry.get(cache_key, version_key)
        if cached is not None:
            return cached

        config = workspace.draft if use_draft else workspace.published
        app = self.compile_app(workspace.id, config)
        runner = Runner(
            app=app,
            session_service=self.session_service,
            memory_service=self.memory_service,
            auto_create_session=False,
        )
        entry = CachedRunnerEntry(version_key=version_key, runner=runner, workspace=workspace)
        self.runner_registry.put(cache_key, entry)
        return entry

    async def stream_chat(
        self,
        *,
        workspace_id: str,
        user_id: str,
        session_id: str,
        message: str,
        roles: list[str] | None = None,
        use_draft: bool = False,
    ) -> AsyncGenerator[dict[str, Any], None]:
        entry = await self._get_runner_entry(workspace_id, use_draft=use_draft)
        config = entry.workspace.draft if use_draft else entry.workspace.published

        yield {
            "type": "meta",
            "workspaceId": entry.workspace.id,
            "version": entry.workspace.active_version,
            "sessionId": session_id,
        }

        guard = evaluate_input_guardrail(message, config.guardrails)
        if not guard.allowed:
            yield {
                "type": "guardrail",
                "reason": safe_text(guard.reason or config.guardrails.fallback_message, config),
            }
            yield {"type": "done"}
            return

        app_name = f"ws_{entry.workspace.id}"
        existing = await self.session_service.get_session(
            app_name=app_name,
            user_id=user_id,
            session_id=session_id,
        )
        if existing is None:
            await self.session_service.create_session(
                app_name=app_name,
                user_id=user_id,
                session_id=session_id,
                state={
                    "user:workspace_id": entry.workspace.id,
                    "user:roles": roles if roles is not None else ["user"],
                },
            )

        user_content = types.Content(
            role="user",
            parts=[types.Part.from_text(text=message)],
        )

        last_node = None
        partials: dict[tuple, str] = {}
        released: dict[tuple, int] = {}
        try:
            async for event in entry.runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=user_content,
                run_config=RunConfig(streaming_mode=StreamingMode.SSE),
                state_delta={"user:roles": roles if roles is not None else ["user"]},
            ):
                node = event.node_info.path or event.author
                identity = (node, event.node_info.run_id, event.author)
                if identity != last_node:
                    yield {"type": "node_start", "nodeId": node, "author": event.author}
                    last_node = identity
                if event.error_code:
                    yield {"type": "error", "message": "Workspace model request failed."}
                    break
                if event.actions.transfer_to_agent:
                    yield {"type": "agent_transfer", "author": event.author, "targetAgent": event.actions.transfer_to_agent}
                parts = (event.content.parts or []) if event.content else []
                raw = "".join(part.text for part in parts if part.text and not part.thought)
                if event.partial and raw:
                    total = partials.get(identity, "") + raw
                    partials[identity] = total
                    # Whitespace closes an email/token, but not a phone number or
                    # a pending Bearer credential. Hold those until a safe boundary.
                    end = released.get(identity, 0)
                    boundary = end
                    for match in re.finditer(r"\s+", total[end:]):
                        pos = end + match.end()
                        prefix = total[:pos].rstrip()
                        if prefix and not (prefix[-1].isdigit() or prefix.lower().endswith("bearer")):
                            boundary = pos
                    if boundary > end:
                        yield {"type": "chunk", "author": event.author, "text": safe_text(total[end:boundary], config)}
                        released[identity] = boundary
                if event.partial:
                    continue
                if raw or event.turn_complete:
                    total = raw or partials.get(identity, "")
                    end = released.pop(identity, 0)
                    partials.pop(identity, None)
                    if total[end:]:
                        yield {"type": "chunk", "author": event.author, "text": safe_text(total[end:], config)}
                for part in parts:
                    if part.function_call:
                        call = part.function_call
                        yield {"type": "tool_call", "toolName": call.name, "args": clean_trace(call.args, config)}
                    elif part.function_response:
                        result = part.function_response
                        yield {"type": "tool_result", "toolName": result.name, "result": clean_trace(result.response, config)}

        except Exception as exc:
            # Provider/SDK exception text can include request credentials.
            logger.warning("Chat failed for workspace %s (%s)", entry.workspace.id, type(exc).__name__)
            yield {"type": "error", "message": "Workspace model request failed."}

        yield {"type": "done"}
