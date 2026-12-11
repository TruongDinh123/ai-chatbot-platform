"""Integration tests for FastAPI runtime-api (Control Plane + Chat guardrails)."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from runtime_api.main import create_app


def test_control_plane_crud_and_publish(tmp_path: Path) -> None:
    app, _, _, _ = create_app(data_dir=tmp_path)
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["runtime"] == "python-google-adk"

    regs = client.get("/api/registries")
    assert regs.status_code == 200
    assert "gemini-flash-latest" in regs.json()["models"]
    assert any(c["key"] == "workspace_core_plugin" for c in regs.json()["callbacks"])

    listed = client.get("/api/workspaces")
    assert listed.status_code == 200
    assert listed.json()["workspaces"][0]["id"] == "default-assistant"

    created = client.post(
        "/api/workspaces",
        json={"id": "ilis-test", "name": "iLIS Test", "description": "Test"},
    )
    assert created.status_code == 201
    ws = created.json()["workspace"]
    assert ws["activeVersion"] == 1

    pub = client.post("/api/workspaces/ilis-test/publish")
    assert pub.status_code == 200
    assert pub.json()["workspace"]["activeVersion"] == 2

    deleted = client.delete("/api/workspaces/ilis-test")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
