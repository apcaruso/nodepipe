from __future__ import annotations

from engine.model import Network


def head_loss_m(
    length_m: float,
    diameter_mm: float,
    flow_lps: float,
    loss_coeff: float = 1e-4,
) -> float:
    """
    Simplified MVP formula:
    h_loss = k * L * Q^2 / D^5
    where Q is in m3/s and D is in m.
    """
    q_m3s = max(flow_lps, 0.0) / 1000.0
    d_m = diameter_mm / 1000.0
    if d_m <= 0:
        return float("inf")
    return loss_coeff * length_m * (q_m3s ** 2) / (d_m ** 5)


def compute_node_heads(
    network: Network,
    flows_by_edge_id: dict[str, float],
    source_id: str,
    source_head_m: float,
) -> dict[str, float]:
    heads: dict[str, float] = {source_id: source_head_m}
    stack: list[str] = [source_id]

    while stack:
        node_id = stack.pop()
        parent_head = heads[node_id]
        for edge in network.outgoing_edges.get(node_id, []):
            if not edge.is_open():
                continue
            flow = flows_by_edge_id.get(edge.id, 0.0)
            loss = head_loss_m(edge.length_m, edge.diameter_mm, flow)
            heads[edge.to_id] = parent_head - loss
            stack.append(edge.to_id)

    return heads
