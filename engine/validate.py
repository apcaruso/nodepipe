from __future__ import annotations

from collections import deque
from math import isfinite

from engine.model import Network


def validate(network: Network) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    network.rebuild_indexes()

    if not network.nodes:
        errors.append("The network contains no nodes.")
        return errors, warnings

    if len(network.node_by_id) != len(network.nodes):
        errors.append("Duplicate node IDs found.")

    if len(network.edge_by_id) != len(network.edges):
        errors.append("Duplicate edge IDs found.")

    for node in network.nodes:
        if not node.id.strip():
            errors.append("Every node must have a non-empty ID.")
        if node.demand_Lps < 0:
            errors.append(f"Node '{node.id}': demand_Lps must be >= 0.")
        if node.is_source and node.source_head_m is not None and not isfinite(node.source_head_m):
            errors.append(f"Source node '{node.id}': invalid source_head_m.")

    valid_status = {"open", "closed"}
    for edge in network.edges:
        if not edge.id.strip():
            errors.append("Every edge must have a non-empty ID.")
        if edge.from_id not in network.node_by_id:
            errors.append(f"Edge '{edge.id}': from_id '{edge.from_id}' does not exist.")
        if edge.to_id not in network.node_by_id:
            errors.append(f"Edge '{edge.id}': to_id '{edge.to_id}' does not exist.")
        if edge.from_id == edge.to_id:
            errors.append(f"Edge '{edge.id}': from_id and to_id cannot be the same.")
        if edge.length_m <= 0:
            errors.append(f"Edge '{edge.id}': length_m must be > 0.")
        if edge.diameter_mm <= 0:
            errors.append(f"Edge '{edge.id}': diameter_mm must be > 0.")
        if edge.status.lower() not in valid_status:
            errors.append(f"Edge '{edge.id}': status must be 'open' or 'closed'.")

    sources = [node for node in network.nodes if node.is_source]
    if len(sources) != 1:
        errors.append("The MVP requires exactly 1 source (is_source=True).")
        return errors, warnings

    source = sources[0]
    if source.source_head_m is None:
        warnings.append(
            "Source has no source_head_m: only flows will be calculated (no heads)."
        )

    if _has_cycle(network):
        errors.append("The network contains a cycle: the MVP solver supports only trees.")

    # Directed tree structure from the source:
    # every node except the source must have exactly one incoming edge.
    for node in network.nodes:
        in_degree = len(network.incoming_edges.get(node.id, []))
        if node.id == source.id and in_degree != 0:
            errors.append(f"Source '{node.id}' must not have incoming edges.")
        if node.id != source.id and in_degree != 1:
            errors.append(
                f"Node '{node.id}' has in-degree={in_degree}: a tree node must have 1."
            )

    reachable = _reachable_from_source(network, source.id)
    unreachable = sorted(set(network.node_by_id) - reachable)
    if unreachable:
        errors.append(
            "Nodes unreachable from the source: " + ", ".join(unreachable)
        )

    if any(edge.status.lower() == "closed" for edge in network.edges):
        warnings.append("Closed edges found: some nodes may be unserved.")

    return errors, warnings


def _reachable_from_source(network: Network, source_id: str) -> set[str]:
    visited: set[str] = set()
    queue: deque[str] = deque([source_id])
    while queue:
        node_id = queue.popleft()
        if node_id in visited:
            continue
        visited.add(node_id)
        for edge in network.outgoing_edges.get(node_id, []):
            if edge.to_id in network.node_by_id:
                queue.append(edge.to_id)
    return visited


def _has_cycle(network: Network) -> bool:
    visited: set[str] = set()
    recursion_stack: set[str] = set()

    def dfs(node_id: str) -> bool:
        visited.add(node_id)
        recursion_stack.add(node_id)

        for edge in network.outgoing_edges.get(node_id, []):
            next_id = edge.to_id
            if next_id not in network.node_by_id:
                continue
            if next_id not in visited:
                if dfs(next_id):
                    return True
            elif next_id in recursion_stack:
                return True

        recursion_stack.remove(node_id)
        return False

    for node_id in network.node_by_id:
        if node_id not in visited and dfs(node_id):
            return True
    return False
