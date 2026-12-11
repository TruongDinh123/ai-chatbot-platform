"""SessionService and MemoryService factories supporting dev InMemory and production DB/Vertex."""

from __future__ import annotations

import os
from google.adk.memory import BaseMemoryService, InMemoryMemoryService
from google.adk.sessions import BaseSessionService, InMemorySessionService


def create_session_service(db_url: str | None = None) -> BaseSessionService:
    """Create SessionService: DatabaseSessionService if SESSION_DB_URL is set, else InMemorySessionService."""
    target_url = db_url or os.getenv("SESSION_DB_URL")
    if target_url:
        from google.adk.sessions import DatabaseSessionService

        return DatabaseSessionService(db_url=target_url)
    return InMemorySessionService()


def create_memory_service(
    project: str | None = None,
    location: str | None = None,
    agent_engine_id: str | None = None,
) -> BaseMemoryService:
    """Create MemoryService: VertexAiMemoryBankService if configured, else InMemoryMemoryService."""
    proj = project or os.getenv("VERTEX_PROJECT_ID")
    loc = location or os.getenv("VERTEX_LOCATION")
    engine = agent_engine_id or os.getenv("VERTEX_AGENT_ENGINE_ID")
    if proj and loc and engine:
        from google.adk.memory import VertexAiMemoryBankService

        return VertexAiMemoryBankService(
            project=proj,
            location=loc,
            agent_engine_id=engine,
        )
    return InMemoryMemoryService()
