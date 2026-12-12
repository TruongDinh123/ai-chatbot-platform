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


def test_workflow_validation_on_draft_and_publish(tmp_path):
    import json

    app, *_ = create_app(data_dir=tmp_path)
    client = TestClient(app)
    url = '/api/workspaces/default-assistant'
    workspace = client.get(url).json()['workspace']
    draft = workspace['draft']
    draft['schemaVersion'] = 2
    draft['workflow'] = {
        'id': 'cycle', 'name': 'cycle',
        'nodes': [{'id': 'a', 'type': 'agent', 'agentId': draft['agents'][0]['id']}],
        'edges': [{'source': 'START', 'target': 'a'}, {'source': 'a', 'target': 'a'}],
    }
    rejected = client.put(url + '/draft', json=draft)
    assert rejected.status_code == 400 and 'cycle' in rejected.text
    # Simulate a persisted draft that predates publish validation.
    (tmp_path / 'default-assistant.json').write_text(json.dumps(workspace), encoding='utf-8')
    rejected = client.post(url + '/publish')
    assert rejected.status_code == 400 and 'cycle' in rejected.text


def test_workflow_create_rejects_unregistered_tool(tmp_path):
    app, *_ = create_app(data_dir=tmp_path)
    client = TestClient(app)
    draft = client.get('/api/workspaces/default-assistant').json()['workspace']['draft']
    draft['schemaVersion'] = 2
    draft['workflow'] = {
        'id': 'fixed', 'name': 'fixed',
        'nodes': [{'id': 'lookup', 'type': 'tool', 'toolId': 'not_registered'}],
        'edges': [{'source': 'START', 'target': 'lookup'}],
    }
    result = client.post('/api/workspaces', json={'id': 'bad-graph', 'name': 'Bad', 'config': draft})
    assert result.status_code == 400 and 'not_registered' in result.text


def test_published_legacy_graph_routes_chat_after_v2_upgrade(tmp_path):
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types
    from adk_core.testing import StubLlm

    async def reply(request, stream):
        instructions = request.config.system_instruction
        text = '  Sales  ' if 'classify-ticket' in str(instructions) else 'Sales response'
        return LlmResponse(content=types.Content(role='model', parts=[types.Part(text=text)]), turn_complete=True)

    app, *_ = create_app(tmp_path, model_factory=lambda name, key: StubLlm(model=name, handler=reply))
    client = TestClient(app)
    url = '/api/workspaces/default-assistant'
    draft = client.get(url).json()['workspace']['draft']
    draft['schemaVersion'] = 1
    draft['agents'] = [dict(id=name, name=name, description=name, instruction=instruction, memoryMode='none')
                       for name, instruction in [('classifier', 'classify-ticket'), ('sales', 'sales-ticket')]]
    draft['agents'][0]['outputKey'] = 'intent_label'
    draft['workflow'] = dict(id='legacy', name='legacy', mode='routing_graph', entryAgentId='classifier',
                             routes={'SALES': 'sales'})
    response = client.put(url + '/draft', json=draft)
    assert response.status_code == 200
    assert response.json()['workspace']['draft']['schemaVersion'] == 2
    published = client.post(url + '/publish')
    assert published.status_code == 200
    assert published.json()['workspace']['published']['workflow']['nodes'][0]['type'] == 'agent'
    chat = client.post('/api/w/default-assistant/chat', json={'message': 'Discuss purchase'})
    assert chat.status_code == 200
    assert 'Sales response' in chat.json()['reply']

def test_chat_requests_streaming_from_model(tmp_path):
    import json
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types
    from adk_core.testing import StubLlm

    modes = []
    async def reply(request, stream):
        modes.append(stream)
        return LlmResponse(content=types.Content(role='model', parts=[types.Part(text='Contact demo@example.org')]), turn_complete=True)

    app, *_ = create_app(tmp_path, model_factory=lambda name, key: StubLlm(model=name, handler=reply))
    response = TestClient(app).post('/api/w/default-assistant/chat?stream=1', json={'message': 'Hello', 'includeTrace': True})
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
    assert modes == [True]
    assert [ev['type'] for ev in events] == ['meta', 'node_start', 'chunk', 'done']
    assert events[2]['text'] == 'Contact [REDACTED_EMAIL]'
    public = TestClient(app).post('/api/w/default-assistant/chat?stream=1', json={'message': 'Hello'})
    assert [json.loads(line[6:])['type'] for line in public.text.splitlines() if line.startswith('data: ')] == ['meta', 'chunk', 'done']
