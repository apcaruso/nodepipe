from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine.model import Edge, Network, Node


def load(path: str | Path) -> Network:
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    if not isinstance(payload, dict):
        raise ValueError("Invalid JSON: expected a root object.")

    raw_nodes = payload.get("nodes", [])
    raw_edges = payload.get("edges", [])
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise ValueError("Invalid JSON: 'nodes' and 'edges' must be lists.")

    nodes: list[Node] = []
    edges: list[Edge] = []

    for idx, raw in enumerate(raw_nodes):
        if not isinstance(raw, dict):
            raise ValueError(f"Node at position {idx} is invalid.")
        try:
            source_head = raw.get("source_head_m")
            node = Node(
                id=str(raw["id"]),
                name=str(raw.get("name", raw["id"])),
                x=float(raw.get("x", 0.0)),
                y=float(raw.get("y", 0.0)),
                demand_Lps=float(raw.get("demand_Lps", 0.0)),
                is_source=bool(raw.get("is_source", False)),
                source_head_m=None if source_head is None else float(source_head),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Node at position {idx} is invalid: {exc}") from exc
        nodes.append(node)

    for idx, raw in enumerate(raw_edges):
        if not isinstance(raw, dict):
            raise ValueError(f"Edge at position {idx} is invalid.")
        try:
            edge = Edge(
                id=str(raw["id"]),
                from_id=str(raw["from_id"]),
                to_id=str(raw["to_id"]),
                length_m=float(raw.get("length_m", 100.0)),
                diameter_mm=float(raw.get("diameter_mm", 100.0)),
                status=str(raw.get("status", "open")),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Edge at position {idx} is invalid: {exc}") from exc
        edges.append(edge)

    return Network(nodes=nodes, edges=edges)


def save(network: Network, path: str | Path) -> None:
    network.rebuild_indexes()
    file_path = Path(path)

    payload: dict[str, Any] = {
        "nodes": [
            {
                "id": node.id,
                "name": node.name,
                "x": node.x,
                "y": node.y,
                "demand_Lps": node.demand_Lps,
                "is_source": node.is_source,
                "source_head_m": node.source_head_m,
            }
            for node in network.nodes
        ],
        "edges": [
            {
                "id": edge.id,
                "from_id": edge.from_id,
                "to_id": edge.to_id,
                "length_m": edge.length_m,
                "diameter_mm": edge.diameter_mm,
                "status": edge.status,
            }
            for edge in network.edges
        ],
    }

    with file_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
