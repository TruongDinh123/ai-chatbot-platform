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
