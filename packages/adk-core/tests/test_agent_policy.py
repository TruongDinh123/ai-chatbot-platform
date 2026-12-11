import json
from types import SimpleNamespace

import pytest
from google.adk.tools import FunctionTool

from adk_core import build_workspace_app, create_default_tool_registry, create_default_workspace_config
from adk_core.testing import StubLlm


@pytest.mark.asyncio
async def test_agent_permissions_are_local_to_workspace_and_agent(caplog):
    def write_note() -> str:
        """Save a test note."""
        return 'saved'

    registry = create_default_tool_registry()
    write = FunctionTool(func=write_note)
    registry.register('notes', write)
    config = create_default_workspace_config()
    reader = config.agents[0]
    reader.tool_ids = ['get_workspace_info']
    reader.memory_mode = 'none'
    reader.skill_ids = []
    writer = reader.model_copy(update={'name': 'writer', 'id': 'writer', 'tool_ids': ['notes'], 'allowed_roles': ['editor']})
    config.agents = [reader, writer]

    def compile(workspace):
        return build_workspace_app(workspace, config, registry, model_factory=lambda name, key: StubLlm(model=name)).plugins[0]

    a = compile('alpha')
    writer.tool_ids = []
    b = compile('beta')

    async def check(plugin, agent, roles):
        ctx = SimpleNamespace(agent_name=agent, state={'user:roles': roles}, session=SimpleNamespace(id='session'))
        return await plugin.before_tool_callback(tool=write, tool_args={}, tool_context=ctx)

    assert (await check(a, reader.name, ['editor']))['reason'] == 'tool_not_allowed'
    assert await check(a, writer.name, ['editor']) is None
    assert (await check(b, writer.name, ['editor']))['status'] == 'denied'
    assert (await check(a, 'unknown', ['editor']))['status'] == 'denied'
    assert (await check(a, writer.name, ['viewer']))['reason'] == 'role_not_allowed'
    audit = json.loads(caplog.records[-1].getMessage())
    assert {key: audit[key] for key in ('workspace_id', 'agent_name', 'tool_name', 'user_roles', 'reason')} == {
        'workspace_id': 'alpha', 'agent_name': 'writer', 'tool_name': 'write_note',
        'user_roles': ['viewer'], 'reason': 'role_not_allowed',
    }
