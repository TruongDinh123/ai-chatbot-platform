"""Allowlisted FunctionTool registry (no arbitrary code execution from Web UI)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from google.adk.tools import FunctionTool, ToolContext


@dataclass(slots=True)
class RegisteredToolMeta:
    id: str
    description: str
    category: str


@dataclass(slots=True)
class _ToolEntry:
    meta: RegisteredToolMeta
    tool: FunctionTool


class ToolRegistry:
    """Allowlist registry for pre-approved FunctionTools."""

    def __init__(self) -> None:
        self._entries: dict[str, _ToolEntry] = {}

    def register(self, tool_id: str, tool: FunctionTool, category: str = "general") -> None:
        self._entries[tool_id] = _ToolEntry(
            meta=RegisteredToolMeta(
                id=tool_id,
                description=tool.description or "",
                category=category,
            ),
            tool=tool,
        )

    def has(self, tool_id: str) -> bool:
        return tool_id in self._entries

    def get(self, tool_id: str) -> FunctionTool:
        entry = self._entries.get(tool_id)
        if not entry:
            raise ValueError(f'Tool "{tool_id}" chưa được đăng ký trong allowlist ToolRegistry.')
        return entry.tool

    def resolve_many(self, ids: list[str]) -> list[FunctionTool]:
        return [self.get(tool_id) for tool_id in ids]

    def list_metadata(self) -> list[dict[str, str]]:
        return [
            {
                "id": entry.meta.id,
                "description": entry.meta.description,
                "category": entry.meta.category,
            }
            for entry in self._entries.values()
        ]


def get_current_time(time_zone: str = "Asia/Ho_Chi_Minh") -> dict[str, str]:
    """Trả về ngày giờ hiện tại theo múi giờ IANA chuẩn (mặc định Asia/Ho_Chi_Minh)."""
    try:
        tz = ZoneInfo(time_zone)
    except Exception:
        tz = ZoneInfo("Asia/Ho_Chi_Minh")
        time_zone = "Asia/Ho_Chi_Minh"
    now = datetime.now(tz)
    return {
        "status": "success",
        "timeZone": time_zone,
        "iso": now.isoformat(),
        "formatted": now.strftime("%Y-%m-%d %H:%M:%S %Z"),
    }


def get_workspace_info(tool_context: ToolContext) -> dict[str, object]:
    """Đọc thông tin ngữ cảnh workspace và vai trò người dùng hiện tại từ Session State."""
    state = tool_context.state
    return {
        "status": "success",
        "workspaceId": state.get("user:workspace_id", "unknown"),
        "roles": state.get("user:roles", []),
    }


def create_default_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register("get_current_time", FunctionTool(func=get_current_time), category="utility")
    registry.register("get_workspace_info", FunctionTool(func=get_workspace_info), category="context")
    return registry
