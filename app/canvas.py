from __future__ import annotations

import math
from typing import Callable, Optional

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsSceneMouseEvent,
    QGraphicsSimpleTextItem,
)

from engine.model import Edge, Network, Node


class NodeItem(QGraphicsEllipseItem):
    RADIUS = 18.0

    def __init__(self, node: Node, on_position_changed: Callable[[NodeItem], None]) -> None:
        super().__init__(-self.RADIUS, -self.RADIUS, 2 * self.RADIUS, 2 * self.RADIUS)
        self.node = node
        self._on_position_changed = on_position_changed

        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setZValue(2)

        self.label = QGraphicsSimpleTextItem(self)
        self.label.setBrush(QColor("#1f1f1f"))
        self.refresh_label()
        self.setPos(node.x, node.y)
        self.setToolTip(f"{node.id} ({node.name})")

    def refresh_label(self) -> None:
        self.label.setText(self.node.id)
        rect = self.label.boundingRect()
        self.label.setPos(-rect.width() / 2.0, -rect.height() / 2.0)
        self.setToolTip(f"{self.node.id} ({self.node.name})")

    def paint(self, painter: QPainter, option, widget=None) -> None:  # type: ignore[override]
        fill = QColor("#ffd784") if self.node.is_source else QColor("#cbe8ff")
        border = QColor("#1f1f1f")
        if self.isSelected():
            border = QColor("#0068b5")

        painter.setPen(QPen(border, 2))
        painter.setBrush(fill)
        painter.drawEllipse(self.rect())

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value):  # type: ignore[override]
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            if isinstance(value, QPointF):
                self.node.x = float(value.x())
                self.node.y = float(value.y())
                self._on_position_changed(self)
        return super().itemChange(change, value)


class EdgeItem(QGraphicsLineItem):
    def __init__(self, edge: Edge, source_item: NodeItem, target_item: NodeItem) -> None:
        super().__init__()
        self.edge = edge
        self.source_item = source_item
        self.target_item = target_item
        self._flow_value: Optional[float] = None

        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setZValue(1)

        self.label = QGraphicsSimpleTextItem(self)
        self.label.setBrush(QColor("#dcdcdc"))
        self.refresh_label()
        self.update_geometry()

    def set_flow(self, flow_lps: Optional[float]) -> None:
        self._flow_value = flow_lps
        self.refresh_label()

    def refresh_label(self) -> None:
        if self._flow_value is None:
            text = self.edge.id
            self.label.setBrush(QColor("#dcdcdc"))
        else:
            text = f"{self.edge.id}: {self._flow_value:.3f} L/s"
            self.label.setBrush(QColor("#ffffff"))
        self.label.setText(text)
        self._update_label_position()

    def update_geometry(self) -> None:
        src = self.source_item.scenePos()
        dst = self.target_item.scenePos()
        self.setLine(src.x(), src.y(), dst.x(), dst.y())
        self._update_label_position()

    def _update_label_position(self) -> None:
        line = self.line()
        mx = (line.x1() + line.x2()) / 2.0
        my = (line.y1() + line.y2()) / 2.0
        rect = self.label.boundingRect()
        self.label.setPos(mx - rect.width() / 2.0, my - rect.height() / 2.0 - 12.0)

    def paint(self, painter: QPainter, option, widget=None) -> None:  # type: ignore[override]
        line = self.line()
        pen = QPen(QColor("#333333"), 2)
        if self.edge.status.lower() == "closed":
            pen.setColor(QColor("#a50000"))
            pen.setStyle(Qt.PenStyle.DashLine)
        if self.isSelected():
            pen.setColor(QColor("#0068b5"))
            pen.setWidth(3)

        painter.setPen(pen)
        painter.drawLine(line)

        dx = line.x2() - line.x1()
        dy = line.y2() - line.y1()
        length = math.hypot(dx, dy)
        if length < 1e-9:
            return

        angle = math.atan2(dy, dx)
        arrow_size = 10.0
        tip = QPointF(line.x2(), line.y2())
        left = QPointF(
            tip.x() - arrow_size * math.cos(angle - math.pi / 7.0),
            tip.y() - arrow_size * math.sin(angle - math.pi / 7.0),
        )
        right = QPointF(
            tip.x() - arrow_size * math.cos(angle + math.pi / 7.0),
            tip.y() - arrow_size * math.sin(angle + math.pi / 7.0),
        )

        painter.setBrush(pen.color())
        painter.drawPolygon(QPolygonF([tip, left, right]))


class NetworkScene(QGraphicsScene):
    log_message = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.network = Network()
        self.node_items: dict[str, NodeItem] = {}
        self.edge_items: dict[str, EdgeItem] = {}
        self.mode = "select"
        self._edge_start: Optional[NodeItem] = None
        self.setSceneRect(-2500, -2500, 5000, 5000)

    def set_mode(self, mode: str) -> None:
        if mode not in {"select", "add_node", "add_edge"}:
            return
        self.mode = mode
        self._edge_start = None

    def set_network(self, network: Network) -> None:
        self.clear()
        self.network = network
        self.network.rebuild_indexes()
        self.node_items = {}
        self.edge_items = {}
        self._edge_start = None

        for node in self.network.nodes:
            self._add_node_item(node)
        for edge in self.network.edges:
            self._add_edge_item(edge)

    def create_node(self, position: QPointF) -> NodeItem:
        node_id = self._next_id("N", set(self.network.node_by_id.keys()))
        node = Node(
            id=node_id,
            name=node_id,
            x=float(position.x()),
            y=float(position.y()),
            demand_Lps=0.0,
            is_source=False,
            source_head_m=None,
        )
        self.network.nodes.append(node)
        self.network.rebuild_indexes()
        item = self._add_node_item(node)
        self.log_message.emit(f"Node created: {node.id}")
        return item

    def create_edge(self, source_item: NodeItem, target_item: NodeItem) -> Optional[EdgeItem]:
        if source_item.node.id == target_item.node.id:
            self.log_message.emit("Edge not created: source and target are the same.")
            return None

        for edge in self.network.edges:
            if edge.from_id == source_item.node.id and edge.to_id == target_item.node.id:
                self.log_message.emit("Edge not created: connection already exists.")
                return None

        edge_id = self._next_id("E", set(self.network.edge_by_id.keys()))
        edge = Edge(
            id=edge_id,
            from_id=source_item.node.id,
            to_id=target_item.node.id,
            length_m=100.0,
            diameter_mm=100.0,
            status="open",
        )
        self.network.edges.append(edge)
        self.network.rebuild_indexes()
        edge_item = self._add_edge_item(edge)
        self.log_message.emit(f"Edge created: {edge.id} ({edge.from_id} -> {edge.to_id})")
        return edge_item

    def remove_selected(self) -> None:
        selected = self.selectedItems()
        if not selected:
            return

        node_ids: set[str] = set()
        edge_ids: set[str] = set()

        for item in selected:
            if isinstance(item, NodeItem):
                node_ids.add(item.node.id)
            elif isinstance(item, EdgeItem):
                edge_ids.add(item.edge.id)

        for node_id in list(node_ids):
            for edge in self.network.outgoing_edges.get(node_id, []):
                edge_ids.add(edge.id)
            for edge in self.network.incoming_edges.get(node_id, []):
                edge_ids.add(edge.id)

        for edge_id in edge_ids:
            edge_item = self.edge_items.pop(edge_id, None)
            if edge_item is not None:
                self.removeItem(edge_item)

        for node_id in node_ids:
            node_item = self.node_items.pop(node_id, None)
            if node_item is not None:
                self.removeItem(node_item)

        self.network.edges = [edge for edge in self.network.edges if edge.id not in edge_ids]
        self.network.nodes = [node for node in self.network.nodes if node.id not in node_ids]
        self.network.rebuild_indexes()

        removed = []
        if node_ids:
            removed.append(f"nodes={len(node_ids)}")
        if edge_ids:
            removed.append(f"edges={len(edge_ids)}")
        if removed:
            self.log_message.emit("Removed items: " + ", ".join(removed))

    def rename_node(self, old_id: str, new_id: str) -> tuple[bool, str]:
        new_id = new_id.strip()
        if not new_id:
            return False, "Invalid node ID."
        if old_id == new_id:
            return True, "Node ID unchanged."
        if new_id in self.network.node_by_id:
            return False, f"Node ID '{new_id}' already exists."

        node_item = self.node_items.get(old_id)
        if node_item is None:
            return False, f"Node '{old_id}' not found."

        node_item.node.id = new_id
        for edge in self.network.edges:
            if edge.from_id == old_id:
                edge.from_id = new_id
            if edge.to_id == old_id:
                edge.to_id = new_id

        self.node_items.pop(old_id)
        self.node_items[new_id] = node_item
        node_item.refresh_label()
        self.network.rebuild_indexes()
        for edge_item in self.edge_items.values():
            edge_item.refresh_label()
        self.log_message.emit(f"Node renamed: {old_id} -> {new_id}")
        return True, "OK"

    def rename_edge(self, old_id: str, new_id: str) -> tuple[bool, str]:
        new_id = new_id.strip()
        if not new_id:
            return False, "Invalid edge ID."
        if old_id == new_id:
            return True, "Edge ID unchanged."
        if new_id in self.network.edge_by_id:
            return False, f"Edge ID '{new_id}' already exists."

        edge_item = self.edge_items.get(old_id)
        if edge_item is None:
            return False, f"Edge '{old_id}' not found."

        edge_item.edge.id = new_id
        self.edge_items.pop(old_id)
        self.edge_items[new_id] = edge_item
        edge_item.refresh_label()
        self.network.rebuild_indexes()
        self.log_message.emit(f"Edge renamed: {old_id} -> {new_id}")
        return True, "OK"

    def clear_flow_labels(self) -> None:
        for edge_item in self.edge_items.values():
            edge_item.set_flow(None)

    def apply_flows(self, flows_by_edge_id: dict[str, float]) -> None:
        for edge_id, edge_item in self.edge_items.items():
            edge_item.set_flow(flows_by_edge_id.get(edge_id, 0.0))

    def refresh_node_style(self, node_id: str) -> None:
        item = self.node_items.get(node_id)
        if item is not None:
            item.update()

    def refresh_edge_style(self, edge_id: str) -> None:
        item = self.edge_items.get(edge_id)
        if item is not None:
            item.update()
            item.refresh_label()

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:  # type: ignore[override]
        if self.mode == "add_node" and event.button() == Qt.MouseButton.LeftButton:
            clicked_item = self.itemAt(event.scenePos(), QTransform())
            if clicked_item is None:
                self.create_node(event.scenePos())
            event.accept()
            return

        if self.mode == "add_edge" and event.button() == Qt.MouseButton.LeftButton:
            clicked_item = self.itemAt(event.scenePos(), QTransform())
            node_item = self._extract_node_item(clicked_item)
            if node_item is None:
                self._edge_start = None
                self.log_message.emit("Edge mode: select a source node.")
                event.accept()
                return

            if self._edge_start is None:
                self._edge_start = node_item
                node_item.setSelected(True)
                self.log_message.emit("Source node selected. Select the target node.")
            else:
                source_item = self._edge_start
                self._edge_start = None
                self.create_edge(source_item, node_item)
            event.accept()
            return

        super().mousePressEvent(event)

    def _on_node_moved(self, node_item: NodeItem) -> None:
        node_id = node_item.node.id
        for edge in self.network.outgoing_edges.get(node_id, []):
            item = self.edge_items.get(edge.id)
            if item is not None:
                item.update_geometry()
        for edge in self.network.incoming_edges.get(node_id, []):
            item = self.edge_items.get(edge.id)
            if item is not None:
                item.update_geometry()

    def _add_node_item(self, node: Node) -> NodeItem:
        node_item = NodeItem(node=node, on_position_changed=self._on_node_moved)
        self.addItem(node_item)
        self.node_items[node.id] = node_item
        return node_item

    def _add_edge_item(self, edge: Edge) -> Optional[EdgeItem]:
        source_item = self.node_items.get(edge.from_id)
        target_item = self.node_items.get(edge.to_id)
        if source_item is None or target_item is None:
            self.log_message.emit(
                f"Edge '{edge.id}' not drawn: missing source or target node."
            )
            return None

        edge_item = EdgeItem(edge=edge, source_item=source_item, target_item=target_item)
        self.addItem(edge_item)
        self.edge_items[edge.id] = edge_item
        return edge_item

    @staticmethod
    def _next_id(prefix: str, existing: set[str]) -> str:
        index = 1
        while f"{prefix}{index}" in existing:
            index += 1
        return f"{prefix}{index}"

    @staticmethod
    def _extract_node_item(item: Optional[QGraphicsItem]) -> Optional[NodeItem]:
        current = item
        while current is not None:
            if isinstance(current, NodeItem):
                return current
            current = current.parentItem()
        return None
