"""FastAPI application factory and Uvicorn entrypoint for runtime-api."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from adk_core import (
    JsonFileWorkspaceStore,
    ModelFactory,
    SecretProvider,
    ToolRegistry,
    WorkspaceRuntimeManager,
    create_default_tool_registry,
)
from runtime_api.routes.chat import create_chat_router
from runtime_api.routes.control_plane import create_control_plane_router

load_dotenv()


def create_app(
    data_dir: str | Path | None = None,
    *,
    mcp_secret_provider: SecretProvider | None = None,
    secret_provider: SecretProvider | None = None,
    model_factory: ModelFactory | None = None,
) -> tuple[FastAPI, JsonFileWorkspaceStore, ToolRegistry, WorkspaceRuntimeManager]:
    resolved_dir = Path(data_dir) if data_dir else Path(os.getenv("DATA_DIR", "./data/workspaces")).resolve()
    cors_origins = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5175").split(",")
        if origin.strip()
    ]

    store = JsonFileWorkspaceStore(resolved_dir)
    tool_registry = create_default_tool_registry()
    runtime_manager = WorkspaceRuntimeManager(
        store, tool_registry, mcp_secret_provider=mcp_secret_provider,
        allow_local_dev=os.getenv("APP_ENV") in {"development", "test"}, secret_provider=secret_provider, model_factory=model_factory,
    )

    app = FastAPI(title="AI Chatbot Platform Runtime API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "ai-chatbot-platform-runtime-api",
            "runtime": "python-google-adk",
            "hasGeminiKey": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")),
        }

    app.include_router(
        create_control_plane_router(
            store=store,
            tool_registry=tool_registry,
            runtime_manager=runtime_manager,
        )
    )
    app.include_router(create_chat_router(runtime_manager))
    return app, store, tool_registry, runtime_manager


app, _, _, _ = create_app()


def main() -> None:
    import uvicorn

    port = int(os.getenv("PORT", "4000"))
    uvicorn.run("runtime_api.main:app", host="0.0.0.0", port=port, reload=False)


if __name__ == "__main__":
    main()
