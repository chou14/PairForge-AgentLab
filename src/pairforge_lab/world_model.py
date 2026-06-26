from __future__ import annotations

from collections import defaultdict, deque

from .storage import LabStore
from .utils import safe_node


CAUSAL_RELATIONS = {"causes", "enables", "inhibits"}


def validate_world(store: LabStore, initiative_id: str) -> dict:
    nodes = {row["id"]: row for row in store.nodes(initiative_id)}
    edges = list(store.edges(initiative_id))
    adjacency = defaultdict(list)
    indegree = {node_id: 0 for node_id in nodes}

    for edge in edges:
        if edge["relation"] in CAUSAL_RELATIONS:
            adjacency[edge["source_node_id"]].append(edge["target_node_id"])
            indegree[edge["target_node_id"]] += 1

    queue = deque([node_id for node_id, degree in indegree.items() if degree == 0])
    order = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for target in adjacency[node]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)

    cycle = len(order) != len(nodes) if nodes else False
    low_confidence = [
        edge["id"] for edge in edges
        if edge["relation"] in CAUSAL_RELATIONS and edge["confidence"] < 0.5
    ]
    missing_mechanism = [
        edge["id"] for edge in edges
        if edge["relation"] in CAUSAL_RELATIONS and not edge["mechanism"].strip()
    ]
    return {
        "valid": not cycle and not missing_mechanism,
        "cycle_detected": cycle,
        "topological_order": [nodes[node]["name"] for node in order if node in nodes],
        "low_confidence_edges": low_confidence,
        "missing_mechanism_edges": missing_mechanism,
        "node_count": len(nodes),
        "edge_count": len(edges),
    }


def world_mermaid(store: LabStore, initiative_id: str) -> str:
    nodes = {row["id"]: row for row in store.nodes(initiative_id)}
    edges = store.edges(initiative_id)
    lines = ["flowchart LR"]
    for node_id, node in nodes.items():
        lines.append(f'{safe_node(node_id)}["{node["name"]}<br/>{node["kind"]}"]')
    for edge in edges:
        style = "-->" if edge["relation"] in CAUSAL_RELATIONS else "-.->"
        lines.append(
            f'{safe_node(edge["source_node_id"])} {style}|"{edge["relation"]} '
            f'{edge["confidence"]:.2f}"| {safe_node(edge["target_node_id"])}'
        )
    if len(lines) == 1:
        lines.append('Empty["No causal variables yet"]')
    return "\n".join(lines)


def design_experiment(
    store: LabStore, initiative_id: str, edge_id: str,
    hypothesis_id: str | None = None
) -> dict:
    edge = store.get_edge(edge_id)
    source = edge["source_name"]
    target = edge["target_name"]
    relation = edge["relation"]

    if relation == "inhibits":
        prediction = f"对 {source} 做正向干预后，{target} 应显著下降。"
        falsifier = f"在控制已知混杂因素后，{target} 不下降或反向上升。"
    else:
        prediction = f"对 {source} 做可控干预后，{target} 应按机制发生可重复变化。"
        falsifier = f"{source} 改变但 {target} 在多次重复中无稳定变化。"

    intervention = (
        f"设计 do({source}=changed) 的最小可逆实验；固定其他变量，"
        f"记录干预前后 {target} 与副作用。"
    )
    experiment_id = store.add_experiment(
        initiative_id, hypothesis_id, edge_id, intervention, prediction, falsifier
    )
    return {
        "experiment_id": experiment_id,
        "intervention": intervention,
        "predicted_outcome": prediction,
        "falsifier": falsifier,
    }


def causal_paths(store: LabStore, initiative_id: str, source_name: str, target_name: str) -> list[list[str]]:
    nodes = {row["name"]: row["id"] for row in store.nodes(initiative_id)}
    names = {row["id"]: row["name"] for row in store.nodes(initiative_id)}
    if source_name not in nodes or target_name not in nodes:
        return []
    adjacency = defaultdict(list)
    for edge in store.edges(initiative_id):
        if edge["relation"] in CAUSAL_RELATIONS:
            adjacency[edge["source_node_id"]].append(edge["target_node_id"])

    source = nodes[source_name]
    target = nodes[target_name]
    paths = []

    def walk(current, trail):
        if current == target:
            paths.append([names[node] for node in trail])
            return
        for nxt in adjacency[current]:
            if nxt not in trail and len(trail) < 12:
                walk(nxt, trail + [nxt])

    walk(source, [source])
    return paths
