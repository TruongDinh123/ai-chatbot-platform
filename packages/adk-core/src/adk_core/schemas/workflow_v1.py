"""Convert the two legacy workflow templates to declarative graph data."""

from typing import Any, Literal

from pydantic import Field

from adk_core.schemas.workspace import DEFAULT_ROUTE, CamelModel


class _LegacyWorkflow(CamelModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    mode: Literal["single_agent", "routing_graph"] = "single_agent"
    entry_agent_id: str = Field(min_length=1)
    classifier_agent_id: str | None = None
    routes: dict[str, str] = Field(default_factory=dict)
    default_agent_id: str | None = None


def upgrade_workflow(payload: dict[str, Any]) -> dict[str, Any]:
    legacy = _LegacyWorkflow.model_validate(payload)
    graph: dict[str, Any] = {"id": legacy.id, "name": legacy.name}
    if legacy.mode == "single_agent":
        return {
            **graph,
            "nodes": [{"id": "entry", "type": "agent", "agentId": legacy.entry_agent_id}],
            "edges": [{"source": "START", "target": "entry"}],
        }

    if not legacy.routes:
        raise ValueError("routing_graph requires at least one route")
    classifier = legacy.classifier_agent_id or legacy.entry_agent_id
    targets = {key.strip().upper(): agent_id for key, agent_id in legacy.routes.items()}
    default_agent = legacy.default_agent_id or next(iter(legacy.routes.values()))
    default_key = next(
        (key.strip().upper() for key, agent_id in legacy.routes.items() if agent_id == default_agent),
        next(iter(targets)),
    )
    # Legacy routing reads the classifier's `intent_label` state key rather
    # than its event output. Use internal edge labels to avoid reserved labels.
    rules = []
    agent_nodes = {}
    edges = [{"source": "START", "target": "classifier"},
             {"source": "classifier", "target": "intent_router"}]
    for index, (key, agent_id) in enumerate(targets.items()):
        target = agent_nodes.setdefault(agent_id, f"target_{index}")
        route = f"route_{index}"
        rules.append({"source": "state", "path": "intent_label", "operator": "eq",
                      "value": key, "route": route, "normalize": "trim_upper"})
        edges.append({"source": "intent_router", "target": target, "route": route})
    edges.append({"source": "intent_router", "target": agent_nodes[targets[default_key]], "route": DEFAULT_ROUTE})
    return {
        **graph,
        "nodes": [{"id": "classifier", "type": "agent", "agentId": classifier}] + [{"id": node_id, "type": "agent", "agentId": agent_id} for agent_id, node_id in agent_nodes.items()]
        + [{"id": "intent_router", "type": "router", "rules": rules}],
        "edges": edges,
    }
