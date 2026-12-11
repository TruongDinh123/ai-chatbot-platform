"""Atomic JSON file store for multi-workspace configs (draft & published)."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from adk_core.schemas.workspace import (
    WorkspaceConfig,
    WorkspaceCreateInput,
    WorkspaceRecord,
)

_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class WorkspaceStore(Protocol):
    async def list(self) -> list[WorkspaceRecord]: ...
    async def get_by_id(self, workspace_id: str) -> WorkspaceRecord | None: ...
    async def create(self, data: WorkspaceCreateInput) -> WorkspaceRecord: ...
    async def update_draft(self, workspace_id: str, draft: WorkspaceConfig) -> WorkspaceRecord: ...
    async def publish(self, workspace_id: str) -> WorkspaceRecord: ...
    async def delete(self, workspace_id: str) -> bool: ...


def create_default_workspace_config(name: str = "Trợ lý Mặc định") -> WorkspaceConfig:
    return WorkspaceConfig.model_validate(
        {
            "schemaVersion": 2,
            "modelConfig": {
                "model": "gemini-flash-latest",
                "temperature": 0.3,
                "maxOutputTokens": 2048,
                "contextCacheTtlSeconds": 7200,
                "enableContextCache": False,
            },
            "systemRules": (
                "Luôn trả lời bằng tiếng Việt rõ ràng, trung thực, "
                "không tự bịa số liệu khi chưa gọi công cụ kiểm chứng."
            ),
            "guardrails": {
                "enabled": True,
                "blockPromptInjection": True,
                "redactPii": True,
                "bannedPatterns": [],
                "fallbackMessage": "Yêu cầu của bạn vượt ngoài chính sách an toàn của hệ thống.",
            },
            "skills": [
                {
                    "id": "standard-greeting",
                    "name": "standard-greeting",
                    "description": "Quy chuẩn chào hỏi và thu thập thông tin ban đầu từ người dùng.",
                    "instructions": (
                        "Khi người dùng bắt đầu hội thoại, chào lịch sự và hỏi rõ mục tiêu "
                        "tra cứu hoặc nghiệp vụ cần hỗ trợ."
                    ),
                    "references": [],
                }
            ],
            "mcpServers": [],
            "agents": [
                {
                    "id": "main_assistant",
                    "name": "main_assistant",
                    "model": "gemini-flash-latest",
                    "description": f"Trợ lý tổng hợp cho workspace {name}.",
                    "instruction": (
                        "Bạn là trợ lý AI chuyên nghiệp. Sử dụng công cụ được cấp "
                        "khi cần kiểm tra thời gian hoặc ngữ cảnh workspace."
                    ),
                    "toolIds": ["get_current_time", "get_workspace_info"],
                    "skillIds": ["standard-greeting"],
                    "memoryMode": "preload",
                    "afterAgentCallbacks": [],
                }
            ],
            "workflow": {
                "id": "default_wf",
                "name": "default_workflow",
                "nodes": [{"id": "entry", "type": "agent", "agentId": "main_assistant"}],
                "edges": [{"source": "START", "target": "entry"}],
            },
        }
    )


class JsonFileWorkspaceStore:
    """Stores each workspace as an isolated JSON file with atomic writes."""

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self._seeded = False

    def _file_path(self, workspace_id: str) -> Path:
        if not _ID_RE.match(workspace_id):
            raise ValueError(f'Workspace ID "{workspace_id}" không hợp lệ.')
        return self.data_dir / f"{workspace_id}.json"

    async def _ensure_dir_and_seed(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if self._seeded:
            return
        json_files = [p for p in self.data_dir.iterdir() if p.is_file() and p.suffix == ".json"]
        if not json_files:
            await self.create(
                WorkspaceCreateInput(
                    id="default-assistant",
                    name="Trợ lý AI Mặc định",
                    description="Workspace mẫu khởi tạo sẵn để thử nghiệm cấu hình Agent, Skills, Guardrails và Chat.",
                    cors_origins=["http://localhost:5175"],
                )
            )
        self._seeded = True

    def _write_atomic(self, record: WorkspaceRecord) -> None:
        target = self._file_path(record.id)
        temp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
        temp.write_text(
            json.dumps(record.model_dump(by_alias=True), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp, target)

    async def list(self) -> list[WorkspaceRecord]:
        await self._ensure_dir_and_seed()
        records: list[WorkspaceRecord] = []
        for path in sorted(self.data_dir.glob("*.json")):
            raw = json.loads(path.read_text(encoding="utf-8"))
            records.append(WorkspaceRecord.model_validate(raw))
        return records

    async def get_by_id(self, workspace_id: str) -> WorkspaceRecord | None:
        await self._ensure_dir_and_seed()
        path = self._file_path(workspace_id)
        if not path.exists():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        return WorkspaceRecord.model_validate(raw)

    async def create(self, data: WorkspaceCreateInput) -> WorkspaceRecord:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self._file_path(data.id)
        if path.exists():
            raise ValueError(f'Workspace "{data.id}" đã tồn tại.')
        now = datetime.now(timezone.utc).isoformat()
        cfg = data.config or create_default_workspace_config(data.name)
        record = WorkspaceRecord(
            id=data.id,
            slug=data.id,
            name=data.name,
            description=data.description,
            cors_origins=data.cors_origins,
            active_version=1,
            draft=cfg,
            published=cfg,
            updated_at=now,
            published_at=now,
        )
        self._write_atomic(record)
        return record

    async def update_draft(self, workspace_id: str, draft: WorkspaceConfig) -> WorkspaceRecord:
        existing = await self.get_by_id(workspace_id)
        if not existing:
            raise ValueError(f'Không tìm thấy workspace "{workspace_id}".')
        updated = existing.model_copy(
            update={
                "draft": draft,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        self._write_atomic(updated)
        return updated

    async def publish(self, workspace_id: str) -> WorkspaceRecord:
        existing = await self.get_by_id(workspace_id)
        if not existing:
            raise ValueError(f'Không tìm thấy workspace "{workspace_id}".')
        now = datetime.now(timezone.utc).isoformat()
        published = existing.model_copy(
            update={
                "active_version": existing.active_version + 1,
                "published": existing.draft,
                "updated_at": now,
                "published_at": now,
            }
        )
        self._write_atomic(published)
        return published

    async def delete(self, workspace_id: str) -> bool:
        await self._ensure_dir_and_seed()
        path = self._file_path(workspace_id)
        if not path.exists():
            return False
        path.unlink()
        return True
