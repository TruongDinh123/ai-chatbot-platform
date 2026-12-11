import pytest
from fastapi.testclient import TestClient

from runtime_api.main import create_app


@pytest.mark.parametrize('bad', [[' '], [7], 'editor', [None]])
def test_draft_rejects_invalid_roles(tmp_path, bad):
    app, *_ = create_app(tmp_path)
    with TestClient(app) as client:
        base = '/api/workspaces/role-test'
        response = client.post('/api/workspaces', json={'id': 'role-test', 'name': 'Roles'})
        draft = response.json()['workspace']['draft']
        draft['agents'][0]['allowedRoles'] = bad
        assert client.put(base + '/draft', json=draft).status_code == 400
        draft['agents'][0]['allowedRoles'] = ['editor']
        assert client.put(base + '/draft', json=draft).status_code == 200
        published = client.post(base + '/publish')
        assert published.status_code == 200
        assert published.json()['workspace']['published']['agents'][0]['allowedRoles'] == ['editor']


def test_http_role_decisions_on_published_agents(tmp_path):
    import json
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types
    from adk_core.testing import FakeSecretProvider, StubLlm

    async def respond(request, stream):
        last = request.contents[-1].parts[0]
        if last.function_response:
            part = types.Part.from_text(text=json.dumps(last.function_response.response))
        else:
            part = types.Part.from_function_call(name='get_workspace_info', args={})
        return LlmResponse(content=types.Content(role='model', parts=[part]))

    app, *_ = create_app(tmp_path, secret_provider=FakeSecretProvider({}),
                         model_factory=lambda name, key: StubLlm(model=name, handler=respond))
    with TestClient(app) as client:
        for workspace, role in [('alpha', 'editor'), ('beta', 'viewer')]:
            base = '/api/workspaces/' + workspace
            draft = client.post('/api/workspaces', json={'id': workspace, 'name': workspace}).json()['workspace']['draft']
            draft['agents'][0].update(allowedRoles=[role], toolIds=['get_workspace_info'], skillIds=[], memoryMode='none')
            assert client.put(base + '/draft', json=draft).status_code == 200
            assert client.post(base + '/publish').status_code == 200
        for workspace, role, expected in [('alpha', 'editor', 'success'), ('beta', 'editor', 'denied'),
                                          ('beta', 'viewer', 'success'), ('alpha', 'viewer', 'denied')]:
            res = client.post(f'/api/w/{workspace}/chat', json={'message': 'Lookup'}, headers={'X-User-Roles': role})
            assert res.status_code == 200
            result = json.loads(res.json()['reply'])
            assert result['status'] == expected
            if expected == 'denied':
                assert result['reason'] == 'role_not_allowed'
            else:
                assert result['workspaceId'] == workspace
