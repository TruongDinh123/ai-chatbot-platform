import pytest
from pydantic import ValidationError

from adk_core import WorkspaceConfig, create_default_workspace_config


@pytest.mark.parametrize('servers', [[], [{'id': 'orders', 'name': 'Orders', 'endpointUrl': 'https://orders.example', 'authSecretRef': 'ORDERS', 'enabled': False}]])
def test_agent_requires_enabled_workspace_connector(servers):
    raw = create_default_workspace_config().model_dump(by_alias=True)
    raw['mcpServers'] = servers
    raw['agents'][0]['mcpServerIds'] = ['orders']
    with pytest.raises(ValidationError, match='orders'):
        WorkspaceConfig.model_validate(raw)


def test_unscoped_environment_reference_is_rejected_before_connecting():
    from adk_core import build_workspace_app, create_default_tool_registry
    raw = create_default_workspace_config().model_dump(by_alias=True)
    raw['mcpServers'] = [dict(id='orders', name='Orders', endpointUrl='https://orders.example/mcp', authSecretRef='UNSCOPED_TEST', allowedTools=['lookup'])]
    raw['agents'][0]['mcpServerIds'] = ['orders']
    with pytest.raises(ValueError, match='MCP_SECRET_'):
        build_workspace_app('test', WorkspaceConfig.model_validate(raw), create_default_tool_registry())


async def test_local_mcp_workspaces_call_only_their_connector(monkeypatch):
    import asyncio
    import socket
    from types import SimpleNamespace
    import uvicorn
    from mcp.server import MCPServer
    from google.adk.tools.mcp_tool import McpToolset
    from adk_core import build_workspace_app, create_default_tool_registry

    async def exercise(workspace, other):
        token = 'synthetic-' + workspace
        ref = 'MCP_SECRET__' + workspace + '__orders'
        monkeypatch.setenv(ref, token)
        server = MCPServer(workspace)
        @server.tool(name='lookup_' + workspace)
        def lookup() -> str:
            return workspace
        @server.tool(name='lookup_' + other)
        def hidden() -> str:
            return 'not assigned'
        app = server.streamable_http_app(stateless_http=True, json_response=True)
        seen = []
        async def checked(scope, receive, send):
            if scope['type'] == 'http':
                authorized = dict(scope['headers']).get(b'authorization') == ('Bearer ' + token).encode()
                seen.append(authorized)
                assert authorized, 'unexpected MCP credential'
            await app(scope, receive, send)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            endpoint = f'http://127.0.0.1:{sock.getsockname()[1]}/mcp'
            service = uvicorn.Server(uvicorn.Config(checked, log_level='error', lifespan='on'))
            task = asyncio.create_task(service.serve(sockets=[sock]))
            tools = None
            try:
                async with asyncio.timeout(10):
                    while not service.started:
                        if task.done():
                            await task
                            raise RuntimeError('server stopped before startup')
                        await asyncio.sleep(.01)
                raw = create_default_workspace_config().model_dump(by_alias=True)
                raw['agents'][0]['mcpServerIds'] = ['orders']
                raw['agents'].append(dict(raw['agents'][0], id='observer', name='observer', mcpServerIds=[], skillIds=[]))
                raw['mcpServers'] = [dict(id='orders', name='Orders', endpointUrl=endpoint, authSecretRef=ref, allowedTools=['lookup_' + workspace])]
                compiled = build_workspace_app(workspace, WorkspaceConfig.model_validate(raw), create_default_tool_registry(), allow_local_dev=True)
                tools, = [item for item in compiled.root_agent.tools if isinstance(item, McpToolset)]
                ctx = SimpleNamespace(agent_name=compiled.root_agent.name, state={}, session=SimpleNamespace(id='test'), _invocation_context=SimpleNamespace(), custom_metadata={})
                tool, = await tools.get_tools(ctx)
                assert tool.name == 'lookup_' + workspace
                policy = compiled.plugins[0]
                assert await policy.before_tool_callback(tool=tool, tool_args={}, tool_context=ctx) is None
                result = await tool.run_async(args={}, tool_context=ctx)
                assert workspace in str(result)
                ctx.agent_name = 'observer'
                assert (await policy.before_tool_callback(tool=tool, tool_args={}, tool_context=ctx))['reason'] == 'tool_not_allowed'
                assert seen and all(seen)
            finally:
                if tools is not None:
                    await tools.close()
                service.should_exit = True
                await asyncio.wait_for(task, timeout=10)
    await asyncio.gather(exercise('alpha', 'beta'), exercise('beta', 'alpha'))
