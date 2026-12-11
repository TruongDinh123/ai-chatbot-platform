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


def test_composition_draft_and_publish(tmp_path):
    app, *_ = create_app(data_dir=tmp_path)
    client = TestClient(app)
    url = '/api/workspaces/default-assistant'
    draft = client.get(url).json()['workspace']['draft']
    parent = draft['agents'][0]
    child = dict(parent, id='worker', name='worker', outputKey='child_result')
    draft['agents'].append(child)
    parent.update(agentToolIds=['worker'], outputKey='parent_result')
    assert client.put(url+'/draft', json=draft).status_code == 200
    assert client.post(url+'/publish').json()['workspace']['published']['agents'][0]['agentToolIds'] == ['worker']
    child['subAgentIds'] = [parent['id']]
    rejected = client.put(url+'/draft', json=draft)
    assert rejected.status_code == 400 and 'cycle' in rejected.text
    child['subAgentIds'] = ['missing']
    rejected = client.put(url+'/draft', json=draft)
    assert rejected.status_code == 400 and 'missing' in rejected.text
