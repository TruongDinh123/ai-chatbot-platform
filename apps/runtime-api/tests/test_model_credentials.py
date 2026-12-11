"""Offline JSON/SSE coverage for the workspace model credential seam."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from adk_core.testing import FakeSecretProvider, StubLlm
from runtime_api.main import create_app


def test_workspace_credentials_through_control_plane_and_concurrent_chat(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    values = {"KEY_A": "synthetic-secret-alpha", "KEY_B": "synthetic-secret-beta"}
    replies = {values["KEY_A"]: "Alpha reply", values["KEY_B"]: "Beta reply"}
    overlap = Barrier(2)

    def model_factory(name, api_key):
        async def respond(request, stream):
            await asyncio.to_thread(overlap.wait, 5)
            return LlmResponse(content=types.Content(
                role="model", parts=[types.Part.from_text(text=replies[api_key])],
            ))

        return StubLlm(model=name, handler=respond)

    app, _, _, _ = create_app(
        tmp_path, secret_provider=FakeSecretProvider(values), model_factory=model_factory,
    )
    with TestClient(app) as client:
        for workspace_id, reference in [("alpha", "KEY_A"), ("beta", "KEY_B")]:
            response = client.post("/api/workspaces", json={"id": workspace_id, "name": workspace_id})
            assert response.status_code == 201
            draft = response.json()["workspace"]["draft"]
            draft["modelConfig"]["llmSecretRef"] = reference
            update = client.put(f"/api/workspaces/{workspace_id}/draft", json=draft)
            assert update.status_code == 200, update.text
            publish = client.post(f"/api/workspaces/{workspace_id}/publish")
            assert publish.status_code == 200, publish.text
            assert publish.json()["workspace"]["published"]["modelConfig"]["llmSecretRef"] == reference
            for secret in values.values():
                assert secret not in update.text and secret not in publish.text
                assert secret not in (tmp_path / f"{workspace_id}.json").read_text(encoding="utf-8")

        invalid_draft = {**draft, "modelConfig": {**draft["modelConfig"], "llmSecretRef": "MISSING"}}
        invalid = client.put("/api/workspaces/alpha/draft", json=invalid_draft)
        assert invalid.status_code == 400 and "MISSING" in invalid.text

        with ThreadPoolExecutor(2) as pool:
            alpha, beta = list(pool.map(
                lambda ws: client.post(f"/api/w/{ws}/chat", json={"message": "Hello"}),
                ["alpha", "beta"],
            ))
        assert alpha.status_code == beta.status_code == 200
        assert alpha.json()["reply"] == "Alpha reply"
        assert beta.json()["reply"] == "Beta reply"


def test_missing_runtime_key_is_reported_in_json_and_sse(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("DISAPPEARING_KEY", "not-a-real-key")
    app, _, _, _ = create_app(tmp_path)
    with TestClient(app) as client:
        response = client.post("/api/workspaces", json={"id": "alpha", "name": "Alpha"})
        draft = response.json()["workspace"]["draft"]
        draft["modelConfig"]["llmSecretRef"] = "DISAPPEARING_KEY"
        assert client.put("/api/workspaces/alpha/draft", json=draft).status_code == 200
        assert client.post("/api/workspaces/alpha/publish").status_code == 200
        monkeypatch.delenv("DISAPPEARING_KEY")

        request = {"message": "Hello"}
        response = client.post("/api/w/alpha/chat", json=request)
        assert response.status_code == 422 and "DISAPPEARING_KEY" in response.json()["detail"]
        response = client.post("/api/w/alpha/chat?stream=1", json=request)
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        assert response.headers["content-type"].startswith("text/event-stream")
        assert [event["type"] for event in events] == ["error", "done"]
        assert "DISAPPEARING_KEY" in events[0]["message"]

        assert client.post("/api/workspaces", json={"id": "legacy", "name": "Legacy"}).status_code == 201
        legacy = client.post("/api/w/legacy/chat", json=request)
        assert legacy.status_code == 503


def test_factory_without_global_key_and_provider_errors_do_not_leak(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    secret = "synthetic-unexpected-model-error-secret"

    def model_factory(name, api_key):
        if api_key is None:
            return StubLlm(model=name)

        async def fail(request, stream):
            raise RuntimeError(f"Model SDK returned a message with {api_key}")

        return StubLlm(model=name, handler=fail)

    app, _, _, _ = create_app(
        tmp_path, secret_provider=FakeSecretProvider({"SECRET": secret}), model_factory=model_factory,
    )
    with TestClient(app) as client:
        legacy = client.post("/api/w/default-assistant/chat", json={"message": "Hello"})
        assert legacy.status_code == 200 and legacy.json()["reply"] == "Offline reply"
        response = client.post("/api/workspaces", json={"id": "broken", "name": "Broken"})
        draft = response.json()["workspace"]["draft"]
        draft["modelConfig"]["llmSecretRef"] = "SECRET"
        assert client.put("/api/workspaces/broken/draft", json=draft).status_code == 200
        assert client.post("/api/workspaces/broken/publish").status_code == 200
        for suffix, status in [("", 500), ("?stream=1", 200)]:
            response = client.post(f"/api/w/broken/chat{suffix}", json={"message": "Hello"})
            assert response.status_code == status
            assert secret not in response.text
            assert "Workspace model request failed" in response.text
