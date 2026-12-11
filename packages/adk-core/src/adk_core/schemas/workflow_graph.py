"""Structural validation shared by schema loading and ADK compilation."""

from collections import defaultdict
from graphlib import CycleError, TopologicalSorter

from adk_core.schemas.workspace import JoinNodeDef, RouterNodeDef, WorkflowDef


def _reachable(start, successors):
    seen = set()
    pending = [start]
    while pending:
        current = pending.pop()
        if current not in seen:
            seen.add(current)
            pending.extend(successors[current])
    return seen


def validate_graph(workflow: WorkflowDef) -> None:
    nodes = {item.id: item for item in workflow.nodes}
    if len(nodes) != len(workflow.nodes) or "START" in nodes:
        raise ValueError("Workflow node IDs must be unique; START is reserved")
    successors = defaultdict(set)
    predecessors = defaultdict(set)
    routes = defaultdict(dict)
    seen = set()
    for edge in workflow.edges:
        source, target, route = edge.source, edge.target, edge.route
        if (source != "START" and source not in nodes) or target not in nodes:
            raise ValueError(f"Unknown workflow edge endpoint: {source} -> {target}")
        if isinstance(nodes.get(source), RouterNodeDef):
            router = nodes[source]
            route = route or router.default_route
            if route in routes[source]:
                raise ValueError(f"Router {source} has duplicate route {route}")
            routes[source][route] = target
        elif route is not None:
            raise ValueError(f"Only routers support route labels: {source}")
        if (source, target, route) in seen:
            raise ValueError(f"Duplicate workflow edge: {source} -> {target}")
        seen.add((source, target, route))
        successors[source].add(target)
        predecessors[target].add(source)
    if _reachable("START", successors) - {"START"} != nodes.keys():
        raise ValueError("All workflow nodes must be reachable from START")

    bounded = set()
    for ident, item in nodes.items():
        if not isinstance(item, RouterNodeDef):
            continue
        branch = routes[ident]
        if item.default_route not in branch:
            raise ValueError(f"Router {ident} requires a DEFAULT_ROUTE edge")
        for rule in item.rules:
            if rule.route not in branch:
                raise ValueError(f"Router {ident} has no edge for route {rule.route}")
        if item.exit_route is not None:
            if item.exit_route not in branch:
                raise ValueError(f"Router {ident} has no edge for exitRoute {item.exit_route}")
            if ident not in _reachable(branch[item.exit_route], successors):
                bounded.add(ident)

    # Removing every effective bound must break ALL cycles, not merely one
    # cycle per strongly connected component.
    residual = {ident: predecessors[ident] - bounded for ident in nodes.keys() - bounded}
    try:
        TopologicalSorter(residual).prepare()
    except CycleError as exc:
        raise ValueError("Unbounded workflow cycle: " + " -> ".join(exc.args[1])) from exc

    for ident, item in nodes.items():
        if isinstance(item, JoinNodeDef):
            _validate_join(ident, nodes, predecessors, successors)


def _validate_join(ident, nodes, predecessors, successors):
    inputs = predecessors[ident]
    if len(inputs) < 2 or "START" in inputs:
        raise ValueError(f"Join {ident} requires multiple parallel predecessors")
    # A fan-out must be able to assign each input to a distinct branch that
    # guarantees reaching it before the join; exclusive routes cannot count.
    guarantees = {key: ({key} & inputs) for key in nodes}
    changed = True
    while changed:
        changed = False
        for key, item in nodes.items():
            if key == ident or isinstance(item, JoinNodeDef) or not successors[key]:
                continue
            downstream = [guarantees[child] for child in successors[key]]
            implied = set.intersection(*downstream) if isinstance(item, RouterNodeDef) else set.union(*downstream)
            if not implied <= guarantees[key]:
                guarantees[key].update(implied)
                changed = True

    def has_parallel_inputs(branches):
        assigned = {}

        def assign(target, visited):
            for child in branches:
                if child in visited or target not in guarantees[child]:
                    continue
                visited.add(child)
                if child not in assigned or assign(assigned[child], visited):
                    assigned[child] = target
                    return True
            return False

        return all(assign(target, set()) for target in inputs)

    for source in predecessors_of(inputs, predecessors) - {ident}:
        if not isinstance(nodes.get(source), RouterNodeDef) and has_parallel_inputs(successors[source]):
            return
    raise ValueError(f"Join {ident} requires converging parallel predecessors")


def predecessors_of(inputs, predecessors):
    ancestors = set()
    for source in inputs:
        ancestors.update(_reachable(source, predecessors))
    return ancestors
