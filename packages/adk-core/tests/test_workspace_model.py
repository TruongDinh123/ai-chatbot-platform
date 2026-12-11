"""Workspace model credentials through the ADK compiler and runtime."""

import asyncio
import os

import pytest
from google.adk.models.google_llm import Gemini

from adk_core import (
    JsonFileWorkspaceStore,
    SecretNotFoundError,
    WorkspaceConfig,
    WorkspaceCreateInput,
    WorkspaceRuntimeManager,
    build_workspace_app,
    create_default_tool_registry,
    create_default_workspace_config,
)
from adk_core.testing import FakeSecretProvider, StubLlm


def test_explicit_model_key_and_legacy_default(monkeypatch):
    monkeypatch.setenv("WORKSPACE_MODEL_KEY", "offline-explicit-key")
    monkeypatch.setenv("GOOGLE_API_KEY", "offline-default-key")
    registry = create_default_tool_registry()
    config = create_default_workspace_config()
    raw = config.model_dump(by_alias=True)
    raw["modelConfig"]["llmSecretRef"] = "WORKSPACE_MODEL_KEY"
    explicit = build_workspace_app("explicit", WorkspaceConfig.model_validate(raw), registry)
    legacy = build_workspace_app("legacy", config, registry)

    assert explicit.name == "ws_explicit"
    assert isinstance(explicit.root_agent.model, Gemini)
    assert explicit.root_agent.model.client_kwargs["api_key"] == "offline-explicit-key"
    assert legacy.root_agent.model == config.agents[0].model
    assert os.environ["GOOGLE_API_KEY"] == "offline-default-key"


async def test_concurrent_runners_isolate_keys_sessions_and_invalidation(tmp_path):
    store = JsonFileWorkspaceStore(tmp_path)
    provider = FakeSecretProvider({"KEY_A": "fake-key-a", "KEY_B": "fake-key-b"})
    for workspace_id, reference in [("alpha", "KEY_A"), ("beta", "KEY_B"), ("broken", "MISSING")]:
        workspace = await store.create(WorkspaceCreateInput(id=workspace_id, name=workspace_id))
        workspace.draft.model_config_obj.llm_secret_ref = reference
        await store.update_draft(workspace_id, workspace.draft)
        await store.publish(workspace_id)

    builds = []

    def model_factory(name, api_key):
        builds.append(api_key)
        return StubLlm(model=name, reply={"fake-key-a": "Alpha reply", "fake-key-b": "Beta reply"}[api_key])

    runtime = WorkspaceRuntimeManager(
        store, create_default_tool_registry(), secret_provider=provider, model_factory=model_factory,
    )

    async def chat(workspace_id):
        return [event async for event in runtime.stream_chat(
            workspace_id=workspace_id, user_id="same-user", session_id="same-session", message="Hello",
        )]

    with pytest.raises(SecretNotFoundError, match="MISSING"):
        await chat("broken")
    alpha, beta = await asyncio.gather(chat("alpha"), chat("beta"))
    assert [event["text"] for event in alpha if event["type"] == "chunk"] == ["Alpha reply"]
    assert [event["text"] for event in beta if event["type"] == "chunk"] == ["Beta reply"]

    for app_name, workspace_id in [("ws_alpha", "alpha"), ("ws_beta", "beta")]:
        session = await runtime.session_service.get_session(
            app_name=app_name, user_id="same-user", session_id="same-session",
        )
        assert session.app_name == app_name
        assert session.state["user:workspace_id"] == workspace_id

    assert sorted(builds) == ["fake-key-a", "fake-key-b"]
    await asyncio.gather(chat("alpha"), chat("beta"))
    assert len(builds) == 2
    runtime.invalidate("alpha")
    await asyncio.gather(chat("alpha"), chat("beta"))
    assert builds[2:] == ["fake-key-a"]
