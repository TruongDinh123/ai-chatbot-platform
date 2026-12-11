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
