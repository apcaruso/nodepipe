from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGraphicsView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.canvas import EdgeItem, NetworkScene, NodeItem
from engine.model import Network
from engine.solve import SolveResult, solve_tree_flows
from engine.validate import validate


def _load_project_io_module() -> Any:
    # Avoid a conflict with the stdlib "io" module.
    module_name = "nodepipe_project_io"
    if module_name in sys.modules:
        return sys.modules[module_name]

    module_path = Path(__file__).resolve().parents[1] / "io" / "project.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load I/O module from: {module_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules[module_name] = module
    return module


_project_io = _load_project_io_module()
load_network_file = _project_io.load
save_network_file = _project_io.save


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Nodepipe MVP - Tree Hydraulic Network")
        self.resize(1300, 800)

        self.current_path: Optional[str] = None
        self._block_prop_events = False

        self.scene = NetworkScene()
        self.scene.log_message.connect(self.append_log)

        self.view = QGraphicsView(self.scene)
        self.view.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.view.setDragMode(QGraphicsView.DragMode.RubberBandDrag)

        self._build_toolbar()
        self._build_ui()
        self._connect_signals()
        self.new_project()

    def _build_toolbar(self) -> None:
        toolbar = self.addToolBar("Main")
        toolbar.setMovable(False)

        self.act_new = QAction("New", self)
        self.act_open = QAction("Open", self)
        self.act_save = QAction("Save", self)
        self.act_calculate = QAction("Calculate", self)
        self.act_delete = QAction("Delete", self)

        self.act_select = QAction("Select", self)
        self.act_add_node = QAction("Add Node", self)
        self.act_add_edge = QAction("Add Edge", self)
        self.act_select.setCheckable(True)
        self.act_add_node.setCheckable(True)
        self.act_add_edge.setCheckable(True)
        self.act_select.setChecked(True)

        mode_group = QActionGroup(self)
        mode_group.setExclusive(True)
        mode_group.addAction(self.act_select)
        mode_group.addAction(self.act_add_node)
        mode_group.addAction(self.act_add_edge)

        toolbar.addAction(self.act_new)
        toolbar.addAction(self.act_open)
        toolbar.addAction(self.act_save)
        toolbar.addSeparator()
        toolbar.addAction(self.act_calculate)
        toolbar.addSeparator()
        toolbar.addAction(self.act_select)
        toolbar.addAction(self.act_add_node)
        toolbar.addAction(self.act_add_edge)
        toolbar.addAction(self.act_delete)

    def _build_ui(self) -> None:
        self.results_table = QTableWidget(0, 5)
        self.results_table.setHorizontalHeaderLabels(["Edge", "From", "To", "Status", "Flow L/s"])
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.results_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setPlaceholderText("Validation/calculation log...")

        bottom_widget = QWidget()
        bottom_layout = QVBoxLayout(bottom_widget)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.addWidget(QLabel("Results"))
        bottom_layout.addWidget(self.results_table, 3)
        bottom_layout.addWidget(QLabel("Log"))
        bottom_layout.addWidget(self.log_text, 2)

        self._build_property_panel()

        top_splitter = QSplitter(Qt.Orientation.Horizontal)
        top_splitter.addWidget(self.view)
        top_splitter.addWidget(self.prop_panel)
        top_splitter.setStretchFactor(0, 4)
        top_splitter.setStretchFactor(1, 1)
        top_splitter.setSizes([1000, 300])

        main_splitter = QSplitter(Qt.Orientation.Vertical)
        main_splitter.addWidget(top_splitter)
        main_splitter.addWidget(bottom_widget)
        main_splitter.setStretchFactor(0, 3)
        main_splitter.setStretchFactor(1, 2)
        main_splitter.setSizes([520, 280])

        self.setCentralWidget(main_splitter)

    def _build_property_panel(self) -> None:
        self.prop_panel = QWidget()
        panel_layout = QVBoxLayout(self.prop_panel)
        panel_layout.setContentsMargins(8, 8, 8, 8)

        panel_layout.addWidget(QLabel("Properties"))

        self.prop_stack = QStackedWidget()
        panel_layout.addWidget(self.prop_stack, 1)

        empty_page = QWidget()
        empty_layout = QVBoxLayout(empty_page)
        empty_layout.addWidget(QLabel("Select a node or an edge."))
        empty_layout.addStretch(1)
        self.prop_stack.addWidget(empty_page)

        node_page = QWidget()
        node_form = QFormLayout(node_page)

        self.node_id_edit = QLineEdit()
        self.node_name_edit = QLineEdit()
        self.node_x_spin = self._make_spin(-1_000_000, 1_000_000, 2)
        self.node_y_spin = self._make_spin(-1_000_000, 1_000_000, 2)
        self.node_demand_spin = self._make_spin(0.0, 1_000_000_000.0, 3)
        self.node_source_check = QCheckBox()
        self.node_head_spin = self._make_spin(-1_000_000.0, 1_000_000.0, 3)

        node_form.addRow("id", self.node_id_edit)
        node_form.addRow("name", self.node_name_edit)
        node_form.addRow("x", self.node_x_spin)
        node_form.addRow("y", self.node_y_spin)
        node_form.addRow("demand_Lps", self.node_demand_spin)
        node_form.addRow("is_source", self.node_source_check)
        node_form.addRow("source_head_m", self.node_head_spin)
        self.prop_stack.addWidget(node_page)

        edge_page = QWidget()
        edge_form = QFormLayout(edge_page)
        self.edge_id_edit = QLineEdit()
        self.edge_from_label = QLabel("-")
        self.edge_to_label = QLabel("-")
        self.edge_length_spin = self._make_spin(0.001, 1_000_000_000.0, 3)
        self.edge_diameter_spin = self._make_spin(0.001, 1_000_000_000.0, 3)
        self.edge_status_combo = QComboBox()
        self.edge_status_combo.addItems(["open", "closed"])

        edge_form.addRow("id", self.edge_id_edit)
        edge_form.addRow("from_id", self.edge_from_label)
        edge_form.addRow("to_id", self.edge_to_label)
        edge_form.addRow("length_m", self.edge_length_spin)
        edge_form.addRow("diameter_mm", self.edge_diameter_spin)
        edge_form.addRow("status", self.edge_status_combo)
        self.prop_stack.addWidget(edge_page)

        clear_btn = QPushButton("Clear Selection")
        clear_btn.clicked.connect(self.scene.clearSelection)
        panel_layout.addWidget(clear_btn)

    @staticmethod
    def _make_spin(min_value: float, max_value: float, decimals: int) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(min_value, max_value)
        spin.setDecimals(decimals)
        spin.setSingleStep(0.1)
        return spin

    def _connect_signals(self) -> None:
        self.act_new.triggered.connect(self.new_project)
        self.act_open.triggered.connect(self.open_project)
        self.act_save.triggered.connect(self.save_project)
        self.act_calculate.triggered.connect(self.calculate)
        self.act_delete.triggered.connect(self.scene.remove_selected)

        self.act_select.triggered.connect(lambda: self._set_mode("select"))
        self.act_add_node.triggered.connect(lambda: self._set_mode("add_node"))
        self.act_add_edge.triggered.connect(lambda: self._set_mode("add_edge"))

        self.scene.selectionChanged.connect(self._on_selection_changed)

        self.node_id_edit.editingFinished.connect(self._apply_node_id)
        self.node_name_edit.editingFinished.connect(self._apply_node_name)
        self.node_x_spin.valueChanged.connect(self._apply_node_position)
        self.node_y_spin.valueChanged.connect(self._apply_node_position)
        self.node_demand_spin.valueChanged.connect(self._apply_node_demand)
        self.node_source_check.toggled.connect(self._apply_node_source)
        self.node_head_spin.valueChanged.connect(self._apply_node_head)

        self.edge_id_edit.editingFinished.connect(self._apply_edge_id)
        self.edge_length_spin.valueChanged.connect(self._apply_edge_length)
        self.edge_diameter_spin.valueChanged.connect(self._apply_edge_diameter)
        self.edge_status_combo.currentTextChanged.connect(self._apply_edge_status)

    def _set_mode(self, mode: str) -> None:
        self.scene.set_mode(mode)
        self.append_log(f"Canvas mode: {mode}")

    def new_project(self) -> None:
        self.current_path = None
        self.scene.set_network(Network())
        self.scene.set_mode("select")
        self.act_select.setChecked(True)
        self.results_table.setRowCount(0)
        self.log_text.clear()
        self.prop_stack.setCurrentIndex(0)
        self.append_log("New project created.")

    def open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open project",
            "",
            "JSON (*.json);;All files (*.*)",
        )
        if not path:
            return
        try:
            network = load_network_file(path)
        except Exception as exc:
            self._show_error("Could not open project", str(exc))
            return

        self.current_path = path
        self.scene.set_network(network)
        self.results_table.setRowCount(0)
        self.prop_stack.setCurrentIndex(0)
        self.append_log(f"Project opened: {path}")

    def save_project(self) -> None:
        path = self.current_path
        if not path:
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Save project",
                "",
                "JSON (*.json);;All files (*.*)",
            )
            if not path:
                return

        try:
            save_network_file(self.scene.network, path)
        except Exception as exc:
            self._show_error("Could not save project", str(exc))
            return

        self.current_path = path
        self.append_log(f"Project saved: {path}")

    def calculate(self) -> None:
        network = self.scene.network
        network.rebuild_indexes()
        self.scene.clear_flow_labels()
        self.results_table.setRowCount(0)

        errors, warnings = validate(network)
        for warning in warnings:
            self.append_log(f"WARN: {warning}")
        if errors:
            for err in errors:
                self.append_log(f"ERROR: {err}")
            self._show_error("Validation failed", "\n".join(errors))
            return

        try:
            result = solve_tree_flows(network)
        except Exception as exc:
            self._show_error("Calculation error", str(exc))
            return

        self.scene.apply_flows(result.flows_by_edge_id)
        self._fill_results_table(result)

        for warning in result.warnings:
            self.append_log(f"WARN: {warning}")

        served = ", ".join(sorted(result.served_nodes)) if result.served_nodes else "-"
        unserved = ", ".join(sorted(result.unserved_nodes)) if result.unserved_nodes else "-"
        self.append_log(f"Served nodes: {served}")
        self.append_log(f"Unserved nodes: {unserved}")

        if result.node_heads_m is not None:
            heads = ", ".join(
                f"{node_id}={head:.3f} m"
                for node_id, head in sorted(result.node_heads_m.items())
            )
            self.append_log(f"Heads: {heads}")

        self.append_log("Calculation completed.")

    def _fill_results_table(self, result: SolveResult) -> None:
        edges = self.scene.network.edges
        self.results_table.setRowCount(len(edges))
        for row, edge in enumerate(edges):
            flow = result.flows_by_edge_id.get(edge.id, 0.0)
            self.results_table.setItem(row, 0, QTableWidgetItem(edge.id))
            self.results_table.setItem(row, 1, QTableWidgetItem(edge.from_id))
            self.results_table.setItem(row, 2, QTableWidgetItem(edge.to_id))
            self.results_table.setItem(row, 3, QTableWidgetItem(edge.status))
            self.results_table.setItem(row, 4, QTableWidgetItem(f"{flow:.3f}"))

    def _on_selection_changed(self) -> None:
        selected = self.scene.selectedItems()
        node_item = next((item for item in selected if isinstance(item, NodeItem)), None)
        edge_item = next((item for item in selected if isinstance(item, EdgeItem)), None)

        if node_item is not None:
            self._load_node_properties(node_item)
            self.prop_stack.setCurrentIndex(1)
            return
        if edge_item is not None:
            self._load_edge_properties(edge_item)
            self.prop_stack.setCurrentIndex(2)
            return
        self.prop_stack.setCurrentIndex(0)

    def _load_node_properties(self, node_item: NodeItem) -> None:
        node = node_item.node
        self._block_prop_events = True
        self.node_id_edit.setText(node.id)
        self.node_name_edit.setText(node.name)
        self.node_x_spin.setValue(node.x)
        self.node_y_spin.setValue(node.y)
        self.node_demand_spin.setValue(node.demand_Lps)
        self.node_source_check.setChecked(node.is_source)
        self.node_head_spin.setEnabled(node.is_source)
        self.node_head_spin.setValue(node.source_head_m if node.source_head_m is not None else 0.0)
        self._block_prop_events = False

    def _load_edge_properties(self, edge_item: EdgeItem) -> None:
        edge = edge_item.edge
        self._block_prop_events = True
        self.edge_id_edit.setText(edge.id)
        self.edge_from_label.setText(edge.from_id)
        self.edge_to_label.setText(edge.to_id)
        self.edge_length_spin.setValue(edge.length_m)
        self.edge_diameter_spin.setValue(edge.diameter_mm)
        self.edge_status_combo.setCurrentText(edge.status.lower())
        self._block_prop_events = False

    def _selected_node_item(self) -> Optional[NodeItem]:
        selected = self.scene.selectedItems()
        for item in selected:
            if isinstance(item, NodeItem):
                return item
        return None

    def _selected_edge_item(self) -> Optional[EdgeItem]:
        selected = self.scene.selectedItems()
        for item in selected:
            if isinstance(item, EdgeItem):
                return item
        return None

    def _apply_node_id(self) -> None:
        if self._block_prop_events:
            return
        node_item = self._selected_node_item()
        if node_item is None:
            return
        old_id = node_item.node.id
        new_id = self.node_id_edit.text().strip()
        ok, message = self.scene.rename_node(old_id, new_id)
        if not ok:
            self.append_log(f"ERROR: {message}")
        self._load_node_properties(node_item)

    def _apply_node_name(self) -> None:
        if self._block_prop_events:
            return
        node_item = self._selected_node_item()
        if node_item is None:
            return
        node_item.node.name = self.node_name_edit.text().strip()
        node_item.refresh_label()

    def _apply_node_position(self) -> None:
        if self._block_prop_events:
            return
        node_item = self._selected_node_item()
        if node_item is None:
            return
        x = self.node_x_spin.value()
        y = self.node_y_spin.value()
        node_item.setPos(x, y)

    def _apply_node_demand(self, value: float) -> None:
        if self._block_prop_events:
            return
        node_item = self._selected_node_item()
        if node_item is None:
            return
        node_item.node.demand_Lps = float(value)

    def _apply_node_source(self, checked: bool) -> None:
        if self._block_prop_events:
            return
        node_item = self._selected_node_item()
        if node_item is None:
            return

        if checked:
            for other in self.scene.network.nodes:
                if other.id != node_item.node.id and other.is_source:
                    other.is_source = False
                    other.source_head_m = None
                    self.scene.refresh_node_style(other.id)
            node_item.node.is_source = True
            if node_item.node.source_head_m is None:
                node_item.node.source_head_m = 0.0
        else:
            node_item.node.is_source = False
            node_item.node.source_head_m = None

        self.node_head_spin.setEnabled(node_item.node.is_source)
        if not node_item.node.is_source:
            self._block_prop_events = True
            self.node_head_spin.setValue(0.0)
            self._block_prop_events = False
        self.scene.refresh_node_style(node_item.node.id)

    def _apply_node_head(self, value: float) -> None:
        if self._block_prop_events:
            return
        node_item = self._selected_node_item()
        if node_item is None or not node_item.node.is_source:
            return
        node_item.node.source_head_m = float(value)

    def _apply_edge_id(self) -> None:
        if self._block_prop_events:
            return
        edge_item = self._selected_edge_item()
        if edge_item is None:
            return
        old_id = edge_item.edge.id
        new_id = self.edge_id_edit.text().strip()
        ok, message = self.scene.rename_edge(old_id, new_id)
        if not ok:
            self.append_log(f"ERROR: {message}")
        self._load_edge_properties(edge_item)

    def _apply_edge_length(self, value: float) -> None:
        if self._block_prop_events:
            return
        edge_item = self._selected_edge_item()
        if edge_item is None:
            return
        edge_item.edge.length_m = float(value)

    def _apply_edge_diameter(self, value: float) -> None:
        if self._block_prop_events:
            return
        edge_item = self._selected_edge_item()
        if edge_item is None:
            return
        edge_item.edge.diameter_mm = float(value)

    def _apply_edge_status(self, value: str) -> None:
        if self._block_prop_events:
            return
        edge_item = self._selected_edge_item()
        if edge_item is None:
            return
        edge_item.edge.status = value.strip().lower()
        self.scene.refresh_edge_style(edge_item.edge.id)

    def append_log(self, message: str) -> None:
        self.log_text.append(message)

    def _show_error(self, title: str, message: str) -> None:
        self.append_log(f"ERROR: {title} - {message}")
        QMessageBox.critical(self, title, message)
