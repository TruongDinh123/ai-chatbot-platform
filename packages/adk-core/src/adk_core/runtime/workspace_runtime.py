"""Multi-workspace ADK RunnerRegistry & SSE streaming runtime."""

from __future__ import annotations

import logging
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, AsyncGenerator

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
                "reason": guard.reason or config.guardrails.fallback_message,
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

        try:
            async for event in entry.runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=user_content,
                state_delta={"user:roles": roles if roles is not None else ["user"]},
            ):
                content = getattr(event, "content", None)
                if not content or not getattr(content, "parts", None):
                    continue
                raw_text = "".join(
                    part.text for part in content.parts if getattr(part, "text", None)
                ).strip()
                if not raw_text:
                    continue
                safe_text = apply_output_guardrail(raw_text, config.guardrails)
                yield {
                    "type": "chunk",
                    "author": getattr(event, "author", None),
                    "text": safe_text,
                }
        except Exception as exc:
            # Provider/SDK exception text can include request credentials.
            logger.warning("Chat failed for workspace %s (%s)", entry.workspace.id, type(exc).__name__)
            yield {"type": "error", "message": "Workspace model request failed."}

        yield {"type": "done"}
