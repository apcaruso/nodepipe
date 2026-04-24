from __future__ import annotations

from dataclasses import dataclass

from engine.hydraulics import compute_node_heads
from engine.model import Network


@dataclass(slots=True)
class SolveResult:
    flows_by_edge_id: dict[str, float]
    served_nodes: set[str]
    unserved_nodes: set[str]
    warnings: list[str]
    node_heads_m: dict[str, float] | None = None


def solve_tree_flows(network: Network) -> SolveResult:
    network.rebuild_indexes()
    source = network.get_source()
    if source is None:
        raise ValueError("Invalid network: exactly 1 source is required.")

    flows_by_edge_id = {edge.id: 0.0 for edge in network.edges}
    served_nodes: set[str] = set()
    unserved_nodes: set[str] = set()
    warnings: list[str] = []
    active_stack: set[str] = set()

    def collect_subtree(start_id: str) -> set[str]:
        stack = [start_id]
        subtree: set[str] = set()
        while stack:
            node_id = stack.pop()
            if node_id in subtree:
                continue
            subtree.add(node_id)
            for edge in network.outgoing_edges.get(node_id, []):
                if edge.to_id in network.node_by_id:
                    stack.append(edge.to_id)
        return subtree

    def dfs_postorder(node_id: str) -> float:
        if node_id in active_stack:
            raise ValueError("Cycle detected during solve: not supported.")

        active_stack.add(node_id)
        served_nodes.add(node_id)
        unserved_nodes.discard(node_id)

        node = network.node_by_id[node_id]
        aggregate_demand = node.demand_Lps

        for edge in network.outgoing_edges.get(node_id, []):
            if not edge.is_open():
                flows_by_edge_id[edge.id] = 0.0
                blocked_subtree = collect_subtree(edge.to_id)
                new_unserved = blocked_subtree - served_nodes
                if new_unserved:
                    unserved_nodes.update(new_unserved)
                    warnings.append(
                        f"Closed edge '{edge.id}': unserved nodes -> "
                        + ", ".join(sorted(new_unserved))
                    )
                continue

            child_flow = dfs_postorder(edge.to_id)
            flows_by_edge_id[edge.id] = child_flow
            aggregate_demand += child_flow

        active_stack.remove(node_id)
        return aggregate_demand

    dfs_postorder(source.id)

    for node_id in network.node_by_id:
        if node_id not in served_nodes and node_id not in unserved_nodes:
            unserved_nodes.add(node_id)
            warnings.append(
                f"Node '{node_id}' was not reached during solve (network is not fully served)."
            )

    node_heads_m: dict[str, float] | None = None
    if source.source_head_m is not None:
        node_heads_m = compute_node_heads(
            network=network,
            flows_by_edge_id=flows_by_edge_id,
            source_id=source.id,
            source_head_m=source.source_head_m,
        )

    return SolveResult(
        flows_by_edge_id=flows_by_edge_id,
        served_nodes=served_nodes,
        unserved_nodes=unserved_nodes,
        warnings=warnings,
        node_heads_m=node_heads_m,
    )
