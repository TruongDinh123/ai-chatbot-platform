import pytest
from adk_core.schemas.workspace import WorkspaceConfig


def test_mixed_composition_cycle_rejected():
    with pytest.raises(ValueError, match="cycle"):
        WorkspaceConfig.model_validate({
            "workflow": {"id": "w", "name": "w", "entryAgentId": "a"},
            "agents": [
                {"id": "a", "name": "a", "description": "A", "instruction": "A", "subAgentIds": ["b"]},
                {"id": "b", "name": "b", "description": "B", "instruction": "B", "agentToolIds": ["a"]},
            ],
        })


def test_compiled_root_exposes_only_configured_children():
    from google.adk.tools.agent_tool import AgentTool
    from adk_core import build_workspace_app, create_default_tool_registry
    from adk_core.testing import StubLlm

    agents = [dict(id=name, name=name, description=name, instruction=name, memoryMode="none") for name in ("parent", "delegate", "worker")]
    agents[0].update(subAgentIds=["delegate"], agentToolIds=["worker"])
    config = WorkspaceConfig.model_validate({"workflow": {"id": "w", "name": "w", "entryAgentId": "parent"}, "agents": agents})
    root = build_workspace_app("test", config, create_default_tool_registry(), model_factory=lambda name, key: StubLlm(model=name)).root_agent
    assert [child.name for child in root.sub_agents] == ["delegate"]
    assert [tool.name for tool in root.tools if isinstance(tool, AgentTool)] == ["worker"]


@pytest.mark.parametrize("key", ["user:roles", "app:data", "temp:value", ""])
def test_output_key_is_session_local(key):
    from adk_core.schemas.workspace import AgentDef
    with pytest.raises(ValueError, match="outputKey"):
        AgentDef.model_validate(dict(id="a", name="a", description="A", instruction="A", outputKey=key))


@pytest.mark.asyncio
async def test_transfer_checks_destination():
    from types import SimpleNamespace
    from adk_core import build_workspace_app, create_default_tool_registry
    from adk_core.testing import StubLlm
    agents = [dict(id=n, name=n, description=n, instruction=n) for n in ('parent', 'child', 'other')]
    agents[0]['subAgentIds'] = ['child']
    config = WorkspaceConfig.model_validate({'agents': agents, 'workflow': dict(id='w', name='w', entryAgentId='parent')})
    plugin = build_workspace_app('test', config, create_default_tool_registry(), model_factory=lambda n,k: StubLlm(model=n)).plugins[0]
    ctx = SimpleNamespace(agent_name='parent', state={}, session=SimpleNamespace(id='s'))
    async def check(target):
        return await plugin.before_tool_callback(tool=SimpleNamespace(name='transfer_to_agent'), tool_args={'agent_name': target}, tool_context=ctx)
    assert await check('child') is None
    assert (await check('other'))['status'] == 'denied'


@pytest.mark.asyncio
async def test_agent_tool_writes_separate_session_outputs():
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types
    from adk_core import build_workspace_app, create_default_tool_registry
    from adk_core.testing import StubLlm

    agents = [dict(id=n, name=n, description=n, instruction=n, memoryMode='none', outputKey=n+'_result') for n in ('parent', 'worker')]
    agents[0]['agentToolIds'] = ['worker']
    agents[1]['model'] = 'gemini-2.5-pro'
    agents[1]['instruction'] = 'Read {shared_marker}'
    config = WorkspaceConfig.model_validate({'agents': agents, 'workflow': dict(id='w', name='w', entryAgentId='parent')})
    async def parent(request, stream):
        answered = any(p.function_response for c in request.contents for p in c.parts)
        part = types.Part.from_text(text='parent answer') if answered else types.Part.from_function_call(name='worker', args={'request':'hello'})
        return LlmResponse(content=types.Content(role='model', parts=[part]), turn_complete=True)
    async def worker(request, stream):
        assert 'shared-value' in str(request.config.system_instruction)
        return LlmResponse(content=types.Content(role='model', parts=[types.Part.from_text(text='worker answer')]), turn_complete=True)
    app = build_workspace_app('test', config, create_default_tool_registry(), model_factory=lambda n,k: StubLlm(model=n, handler=worker if n=='gemini-2.5-pro' else parent))
    sessions = InMemorySessionService()
    ids = dict(app_name=app.name, user_id='user', session_id='session')
    await sessions.create_session(**ids, state={'shared_marker':'shared-value'})
    async with Runner(app=app, session_service=sessions) as runner:
        async for _ in runner.run_async(user_id='user', session_id='session', new_message=types.Content(role='user', parts=[types.Part.from_text(text='hello')])):
            pass
    state = (await sessions.get_session(**ids)).state
    assert state['worker_result'] == 'worker answer'
    assert state['parent_result'] == 'parent answer'
