"""Control Plane FastAPI routes (/api/registries, /api/workspaces/*)."""

from __future__ import annotations

import os
from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from adk_core import (
    ALLOWED_MODELS,
    ToolRegistry,
    WorkspaceConfig,
    WorkspaceCreateInput,
    WorkspaceRuntimeManager,
    WorkspaceStore,
)
from runtime_api.mcp_validator import validate_mcp_endpoint


def create_control_plane_router(
    *,
    store: WorkspaceStore,
    tool_registry: ToolRegistry,
    runtime_manager: WorkspaceRuntimeManager,
) -> APIRouter:
    router = APIRouter(prefix="/api")

    def validate_endpoints(draft: WorkspaceConfig) -> None:
        allow_local_dev = os.getenv("APP_ENV") in {"development", "test"}
        for mcp in draft.mcp_servers:
            valid, reason = validate_mcp_endpoint(mcp.endpoint_url, allow_local_dev=allow_local_dev)
            if not valid:
                raise HTTPException(status_code=400, detail=f'MCP "{mcp.name}": {reason}')

    @router.get("/registries")
    async def get_registries() -> dict[str, object]:
        return {
            "models": list(ALLOWED_MODELS),
            "tools": tool_registry.list_metadata(),
            "callbacks": [
                {
                    "key": "workspace_core_plugin",
                    "description": (
                        "Global ADK BasePlugin (Guardrails, RBAC tool check, "
                        "Structured Audit Log, Auto-save Memory) gắn tự động tại Runner."
                    ),
                }
            ],
        }

    @router.get("/workspaces")
    async def list_workspaces() -> dict[str, object]:
        items = await store.list()
        return {"workspaces": [w.model_dump(by_alias=True) for w in items]}

    @router.post("/workspaces", status_code=201)
    async def create_workspace(payload: dict[str, object]) -> dict[str, object]:
        try:
            data = WorkspaceCreateInput.model_validate(payload)
            if data.config is not None:
                validate_endpoints(data.config)
                runtime_manager.compile_app(data.id, data.config)
            created = await store.create(data)
            return {"workspace": created.model_dump(by_alias=True)}
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=exc.errors(include_context=False, include_input=False)) from exc
        except ValueError as exc:
            msg = str(exc)
            status = 409 if "đã tồn tại" in msg else 400
            raise HTTPException(status_code=status, detail=msg) from exc

    @router.get("/workspaces/{workspace_id}")
    async def get_workspace(workspace_id: str) -> dict[str, object]:
        ws = await store.get_by_id(workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail=f'Không tìm thấy workspace "{workspace_id}".')
        return {"workspace": ws.model_dump(by_alias=True)}

    @router.put("/workspaces/{workspace_id}/draft")
    async def update_draft(workspace_id: str, payload: dict[str, object]) -> dict[str, object]:
        try:
            draft = WorkspaceConfig.model_validate(payload)
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=exc.errors(include_context=False, include_input=False)) from exc

        validate_endpoints(draft)

        try:
            runtime_manager.compile_app(workspace_id, draft)
            updated = await store.update_draft(workspace_id, draft)
        except ValueError as exc:
            msg = str(exc)
            status = 404 if "Không tìm thấy workspace" in msg else 400
            raise HTTPException(status_code=status, detail=msg) from exc

        runtime_manager.invalidate(workspace_id)
        return {"workspace": updated.model_dump(by_alias=True)}

    @router.post("/workspaces/{workspace_id}/publish")
    async def publish_workspace(workspace_id: str) -> dict[str, object]:
        try:
            existing = await store.get_by_id(workspace_id)
            if not existing:
                raise HTTPException(status_code=404, detail=f'Không tìm thấy workspace "{workspace_id}".')
            validate_endpoints(existing.draft)
            runtime_manager.compile_app(workspace_id, existing.draft)
            published = await store.publish(workspace_id)
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=exc.errors(include_context=False, include_input=False)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        runtime_manager.invalidate(workspace_id)
        return {"workspace": published.model_dump(by_alias=True)}

    @router.delete("/workspaces/{workspace_id}")
    async def delete_workspace(workspace_id: str) -> dict[str, object]:
        removed = await store.delete(workspace_id)
        if not removed:
            raise HTTPException(status_code=404, detail=f'Không tìm thấy workspace "{workspace_id}".')
        runtime_manager.invalidate(workspace_id)
        return {"deleted": True, "id": workspace_id}

    return router
