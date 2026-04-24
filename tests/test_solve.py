import pytest

from engine.model import Edge, Network, Node
from engine.solve import solve_tree_flows


def test_simple_tree_flows() -> None:
    network = Network(
        nodes=[
            Node(id="S", name="Source", x=0, y=0, demand_Lps=0.0, is_source=True, source_head_m=100.0),
            Node(id="A", name="A", x=100, y=0, demand_Lps=2.0),
            Node(id="B", name="B", x=100, y=100, demand_Lps=3.5),
        ],
        edges=[
            Edge(id="E1", from_id="S", to_id="A", length_m=100.0, diameter_mm=100.0, status="open"),
            Edge(id="E2", from_id="S", to_id="B", length_m=100.0, diameter_mm=100.0, status="open"),
        ],
    )

    result = solve_tree_flows(network)

    assert result.flows_by_edge_id["E1"] == pytest.approx(2.0)
    assert result.flows_by_edge_id["E2"] == pytest.approx(3.5)
    assert result.unserved_nodes == set()
    assert result.served_nodes == {"S", "A", "B"}


def test_closed_branch_marks_unserved_nodes() -> None:
    network = Network(
        nodes=[
            Node(id="S", name="Source", x=0, y=0, demand_Lps=0.0, is_source=True),
            Node(id="A", name="A", x=100, y=0, demand_Lps=1.0),
            Node(id="C", name="C", x=200, y=0, demand_Lps=2.0),
            Node(id="B", name="B", x=100, y=100, demand_Lps=3.0),
        ],
        edges=[
            Edge(id="E1", from_id="S", to_id="A", length_m=100.0, diameter_mm=100.0, status="closed"),
            Edge(id="E2", from_id="A", to_id="C", length_m=100.0, diameter_mm=100.0, status="open"),
            Edge(id="E3", from_id="S", to_id="B", length_m=100.0, diameter_mm=100.0, status="open"),
        ],
    )

    result = solve_tree_flows(network)

    assert result.flows_by_edge_id["E1"] == pytest.approx(0.0)
    assert result.flows_by_edge_id["E2"] == pytest.approx(0.0)
    assert result.flows_by_edge_id["E3"] == pytest.approx(3.0)
    assert result.unserved_nodes == {"A", "C"}
    assert "S" in result.served_nodes and "B" in result.served_nodes
    assert result.warnings


def test_multi_branch_aggregation() -> None:
    network = Network(
        nodes=[
            Node(id="S", name="Source", x=0, y=0, demand_Lps=0.0, is_source=True),
            Node(id="A", name="A", x=100, y=0, demand_Lps=1.0),
            Node(id="B", name="B", x=200, y=-50, demand_Lps=2.0),
            Node(id="C", name="C", x=200, y=50, demand_Lps=3.0),
            Node(id="D", name="D", x=100, y=100, demand_Lps=4.0),
        ],
        edges=[
            Edge(id="E1", from_id="S", to_id="A", length_m=120.0, diameter_mm=110.0, status="open"),
            Edge(id="E2", from_id="A", to_id="B", length_m=80.0, diameter_mm=90.0, status="open"),
            Edge(id="E3", from_id="A", to_id="C", length_m=90.0, diameter_mm=90.0, status="open"),
            Edge(id="E4", from_id="S", to_id="D", length_m=140.0, diameter_mm=100.0, status="open"),
        ],
    )

    result = solve_tree_flows(network)

    assert result.flows_by_edge_id["E2"] == pytest.approx(2.0)
    assert result.flows_by_edge_id["E3"] == pytest.approx(3.0)
    assert result.flows_by_edge_id["E1"] == pytest.approx(6.0)
    assert result.flows_by_edge_id["E4"] == pytest.approx(4.0)
    assert result.unserved_nodes == set()
