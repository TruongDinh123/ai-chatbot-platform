"""SSE & JSON Chat Runtime route (/api/w/{workspaceId}/chat)."""

from __future__ import annotations

import json
import os
from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from adk_core import SecretNotFoundError, WorkspaceRuntimeManager


class ChatRequestBody(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    session_id: str = Field(default="playground-session", min_length=1)
    message: str = Field(min_length=1)
    include_trace: bool = False
    use_draft: bool = False


def create_chat_router(runtime_manager: WorkspaceRuntimeManager) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.post("/w/{workspace_id}/chat")
    async def chat_endpoint(
        workspace_id: str,
        body: ChatRequestBody,
        stream: int | None = Query(default=None),
        accept: str = Header(default=""),
        x_user_id: str = Header(default="local-playground-user"),
        x_user_roles: str | None = Header(default=None),
    ):
        roles = [r.strip() for r in x_user_roles.split(",") if r.strip()] if x_user_roles else ["admin"]
        wants_stream = stream == 1 or "text/event-stream" in accept

        has_key = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
        requires_global_key = False
        if not has_key and runtime_manager.model_factory is None:
            workspace = await runtime_manager.store.get_by_id(workspace_id)
            if workspace is not None:
                config = workspace.draft if body.use_draft else workspace.published
                requires_global_key = config.model_config_obj.llm_secret_ref is None
        if requires_global_key:
            msg = "Chưa cấu hình GEMINI_API_KEY trong biến môi trường của runtime-api."
            if wants_stream:
                async def missing_key_sse():
                    yield f"data: {json.dumps({'type': 'error', 'message': msg}, ensure_ascii=False)}\n\n"

                    yield 'data: {"type": "done"}\n\n'

                return StreamingResponse(missing_key_sse(), media_type="text/event-stream")
            raise HTTPException(status_code=503, detail=msg)

        if wants_stream:
            async def event_stream():
                try:
                    async for ev in runtime_manager.stream_chat(
                        workspace_id=workspace_id,
                        user_id=x_user_id,
                        session_id=body.session_id,
                        message=body.message,
                        roles=roles,
                        use_draft=body.use_draft,
                    ):
                        if not body.include_trace and ev["type"] not in {"meta", "chunk", "guardrail", "error", "done"}:
                            continue
                        yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                except SecretNotFoundError as exc:
                    error = {"type": "error", "code": "secret_not_found", "message": str(exc)}
                    yield f"data: {json.dumps(error, ensure_ascii=False)}\n\n"
                    yield 'data: {"type": "done"}\n\n'
                except ValueError:
                    yield 'data: {"type": "error", "message": "Invalid workspace request."}\n\n'
                    yield 'data: {"type": "done"}\n\n'

            return StreamingResponse(
                event_stream(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
            )

        chunks: list[str] = []
        guardrail_reason: str | None = None
        stream_error: str | None = None

        try:
            async for ev in runtime_manager.stream_chat(
                workspace_id=workspace_id,
                user_id=x_user_id,
                session_id=body.session_id,
                message=body.message,
                roles=roles,
                use_draft=body.use_draft,
            ):
                if ev.get("type") == "chunk":
                    chunks.append(str(ev.get("text", "")))
                elif ev.get("type") == "guardrail":
                    guardrail_reason = str(ev.get("reason", ""))
                elif ev.get("type") == "error":
                    stream_error = str(ev.get("message", ""))
        except SecretNotFoundError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        if stream_error:
            raise HTTPException(status_code=500, detail=stream_error)
        if guardrail_reason:
            return JSONResponse(status_code=400, content={"blocked": True, "reason": guardrail_reason})

        return {
            "workspaceId": workspace_id,
            "sessionId": body.session_id,
            "reply": "\n".join(chunks),
        }

    return router
