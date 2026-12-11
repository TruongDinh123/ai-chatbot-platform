import pytest

from adk_core import WorkspaceConfig


def test_legacy_single_agent_is_serialized_as_v2():
    config = WorkspaceConfig.model_validate({
        "schemaVersion": 1,
        "agents": [{"id": "help", "name": "help", "instruction": "Help", "description": "Help"}],
        "workflow": {"id": "flow", "name": "flow", "entryAgentId": "help"},
    })
    result = config.model_dump(by_alias=True)
    assert result["schemaVersion"] == 2
    assert result["workflow"]["nodes"][0]["agentId"] == "help"
    assert result["workflow"]["edges"][0]["source"] == "START"
    assert "entryAgentId" not in result["workflow"]


def config_for(nodes, edges):
    return WorkspaceConfig.model_validate({
        "schemaVersion": 2,
        "agents": [{"id": "help", "name": "help", "instruction": "Help", "description": "Help"}],
        "workflow": {"id": "flow", "name": "flow", "nodes": nodes,
                     "edges": [dict(zip(("source", "target", "route"), edge)) for edge in edges]},
    })


def test_rejects_unbounded_subcycle_inside_bounded_graph():
    nodes = [{"id": "r", "type": "router", "exitRoute": "done"}]
    nodes += [{"id": i, "type": "agent", "agentId": "help"} for i in ("a", "b", "end")]
    with pytest.raises(ValueError, match="cycle"):
        config_for(nodes, [("START", "r"), ("r", "a", "__DEFAULT__"), ("r", "end", "done"),
                           ("a", "r"), ("a", "b"), ("b", "a")])


def test_rejects_join_between_exclusive_routes():
    nodes = [{"id": "r", "type": "router"}, {"id": "j", "type": "join"}]
    nodes += [{"id": i, "type": "agent", "agentId": "help"} for i in ("a", "b")]
    with pytest.raises(ValueError, match="parallel"):
        config_for(nodes, [("START", "r"), ("r", "a", "__DEFAULT__"), ("r", "b", "alt"),
                           ("a", "j"), ("b", "j")])


async def run_workflow(config, registry=None, replies=("ready", "finished")):
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    from adk_core import build_workspace_app, create_default_tool_registry
    from adk_core.testing import StubLlm

    replies = iter(replies)
    app = build_workspace_app("test", config, registry or create_default_tool_registry(),
                              model_factory=lambda name, key: StubLlm(model=name, reply=next(replies, "answer")))
    sessions = InMemorySessionService()
    await sessions.create_session(app_name=app.name, user_id="user", session_id="session")
    runner = Runner(app=app, session_service=sessions)
    events = [event async for event in runner.run_async(user_id="user", session_id="session",
              new_message=types.Content(role="user", parts=[types.Part(text="Hi")]))]
    return events


@pytest.mark.asyncio
async def test_agent_router_tool_join_and_retry():
    from google.adk.tools import FunctionTool
    from adk_core import create_default_tool_registry

    calls = []

    def flaky(value: str) -> dict:
        """Return the supplied value after a transient failure."""
        calls.append(value)
        if len(calls) == 1:
            raise RuntimeError("transient")
        return {"result": value}

    registry = create_default_tool_registry()
    registry.register("flaky", FunctionTool(flaky))
    nodes = [
        {"id": "a", "type": "agent", "agentId": "help"},
        {"id": "r", "type": "router", "rules": [
            {"source": "last_output", "operator": "eq", "value": "ready", "route": "ok"}]},
        {"id": "fan", "type": "tool", "toolId": "get_workspace_info"},
        {"id": "left", "type": "tool", "toolId": "flaky", "toolArgs": {"value": "static"},
         "outputKey": "left_result", "retryConfig": {"maxAttempts": 2, "initialDelay": 0, "jitter": 0}},
        {"id": "right", "type": "tool", "toolId": "get_workspace_info"},
        {"id": "fallback", "type": "tool", "toolId": "get_workspace_info"},
        {"id": "j", "type": "join"},
    ]
    config = config_for(nodes, [("START", "a"), ("a", "r"), ("r", "fan", "ok"),
                                ("r", "fallback"), ("fan", "left"), ("fan", "right"),
                                ("left", "j"), ("right", "j")])
    events = await run_workflow(config, registry)
    assert calls == ["static", "static"]
    assert any(e.actions.state_delta.get("left_result") == {"result": "static"} for e in events)
    assert any(isinstance(e.output, dict) and len(e.output) == 2 and {"result": "static"} in e.output.values()
               for e in events)


@pytest.mark.asyncio
async def test_bounded_loop_uses_default_limit_and_exits():
    from google.adk.tools import FunctionTool, ToolContext
    from adk_core import create_default_tool_registry

    counts = []

    def observe(tool_context: ToolContext) -> dict:
        """Observe the invocation-local loop count."""
        counts.append(tool_context.state.get("temp:loop_count:repeat"))
        return {"ok": True}

    registry = create_default_tool_registry()
    registry.register("observe", FunctionTool(observe))
    config = config_for([
        {"id": "repeat", "type": "router", "exitRoute": "done"},
        {"id": "work", "type": "tool", "toolId": "observe"},
        {"id": "end", "type": "tool", "toolId": "get_workspace_info", "outputKey": "done"},
    ], [("START", "repeat"), ("repeat", "work"), ("work", "repeat"), ("repeat", "end", "done")])
    events = await run_workflow(config, registry)
    assert counts == [1, 2, 3, 4, 5]
    assert any("done" in e.actions.state_delta for e in events)


@pytest.mark.asyncio
@pytest.mark.parametrize(("operator", "value", "path", "expected"), [
    ("eq", "alpha", "label", "selected"), ("neq", "beta", "label", "selected"),
    ("contains", "ph", "label", "selected"), ("in", ["alpha"], "label", "selected"),
    ("exists", None, "label", "selected"), ("exists", None, "absent", "fallback"),
    ("eq", "ALPHA", "label", "fallback"),
])
async def test_router_matches_nested_state_or_falls_back(operator, value, path, expected):
    from google.adk.tools import FunctionTool
    from adk_core import create_default_tool_registry

    def payload() -> dict:
        """Return sample structured state."""
        return {"nested": {"label": "alpha"}}

    registry = create_default_tool_registry()
    registry.register("payload", FunctionTool(payload))
    nodes = [
        {"id": "initial", "type": "tool", "toolId": "payload", "outputKey": "data"},
        {"id": "r", "type": "router", "rules": [
            {"source": "state", "path": f"data.nested.{path}", "operator": operator, "value": value, "route": "match"},
            {"source": "state", "path": "data", "operator": "exists", "route": "__DEFAULT__"},
        ]},
        {"id": "selected", "type": "tool", "toolId": "payload", "outputKey": "selected"},
        {"id": "fallback", "type": "tool", "toolId": "payload", "outputKey": "fallback"},
    ]
    config = config_for(nodes, [("START", "initial"), ("initial", "r"),
                               ("r", "selected", "match"), ("r", "fallback")])
    events = await run_workflow(config, registry)
    observed = {key for event in events for key in event.actions.state_delta}
    assert observed & {"selected", "fallback"} == {expected}


@pytest.mark.asyncio
@pytest.mark.parametrize(("label", "expected"), [("  sales  ", "sales"), ("unknown", "help")])
async def test_legacy_routing_preserves_label_normalization_and_fallback(label, expected):
    agents = [dict(id=id, name=id, description=id, instruction=id) for id in ("classify", "sales", "help")]
    agents[0]["outputKey"] = "intent_label"
    config = WorkspaceConfig.model_validate({"agents": agents, "workflow": {
        "id": "flow", "name": "flow", "mode": "routing_graph", "entryAgentId": "classify",
        "routes": {"SALES": "sales", "HELP": "help"}, "defaultAgentId": "help",
    }})
    config = WorkspaceConfig.model_validate_json(config.model_dump_json(by_alias=True))
    events = await run_workflow(config, replies=(label, "answer"))
    assert any(event.content and event.content.parts[0].text == "answer" and event.author == expected
               for event in events)


@pytest.mark.asyncio
async def test_legacy_single_agent_executes_as_chat_root():
    config = WorkspaceConfig.model_validate({
        "agents": [dict(id="help", name="help", description="help", instruction="help")],
        "workflow": dict(id="flow", name="flow", mode="single_agent", entryAgentId="help"),
    })
    events = await run_workflow(config, replies=("answer",))
    assert any(event.content and event.content.parts[0].text == "answer" and event.author == "help"
               for event in events)
