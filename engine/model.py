from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(slots=True)
class Node:
    id: str
    name: str
    x: float
    y: float
    demand_Lps: float = 0.0
    is_source: bool = False
    source_head_m: Optional[float] = None


@dataclass(slots=True)
class Edge:
    id: str
    from_id: str
    to_id: str
    length_m: float
    diameter_mm: float
    status: str = "open"

    def is_open(self) -> bool:
        return self.status.lower() == "open"


@dataclass(slots=True)
class Network:
    nodes: List[Node] = field(default_factory=list)
    edges: List[Edge] = field(default_factory=list)
    node_by_id: Dict[str, Node] = field(init=False, default_factory=dict)
    edge_by_id: Dict[str, Edge] = field(init=False, default_factory=dict)
    outgoing_edges: Dict[str, List[Edge]] = field(init=False, default_factory=dict)
    incoming_edges: Dict[str, List[Edge]] = field(init=False, default_factory=dict)

    def __post_init__(self) -> None:
        self.rebuild_indexes()

    def rebuild_indexes(self) -> None:
        self.node_by_id = {node.id: node for node in self.nodes}
        self.edge_by_id = {edge.id: edge for edge in self.edges}

        self.outgoing_edges = {node_id: [] for node_id in self.node_by_id}
        self.incoming_edges = {node_id: [] for node_id in self.node_by_id}

        for edge in self.edges:
            self.outgoing_edges.setdefault(edge.from_id, []).append(edge)
            self.incoming_edges.setdefault(edge.to_id, []).append(edge)

    def get_source(self) -> Optional[Node]:
        sources = [node for node in self.nodes if node.is_source]
        if len(sources) == 1:
            return sources[0]
        return None
