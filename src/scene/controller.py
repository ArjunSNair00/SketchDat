from __future__ import annotations

import math
import time
from typing import Any, Optional
from urllib.parse import quote

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication

from src.core.logging import get_logger
from src.core.state import AppState
from src.platform.perf_monitor import PerformanceMonitor
from src.scene.connectors import resolve_connector_geometry
from src.scene.history import HistoryManager
from src.scene.hit_test import (
    hit_test_document,
    hit_test_endpoint_handle,
    hit_test_resize_handle,
    hit_test_rotation_handle,
)
from src.scene.interaction import InteractionStateMachine, PointerState
from src.scene.layout import ResolvedBounds, resolve_scene_layout
from src.scene.models import (
    NodeType,
    SceneDocument,
    SceneNode,
    Style,
    new_id,
)
from src.scene.operations import (
    CreateNodeOp,
    DeleteNodeOp,
    OperationError,
    SceneOperation,
    UpdateNodeOp,
    apply_operation,
)
from src.windowing.overlay_manager import OverlayManager

MIN_SHAPE_SIZE = 24.0
logger = get_logger("scene_controller")


def _svg_data_uri(svg_content: str) -> str:
    if not svg_content:
        return ""
    stripped = svg_content.strip()
    if stripped.startswith("<"):
        return "data:image/svg+xml;utf8," + quote(stripped)
    return stripped


class SceneController(QObject):
    """Coordinates interaction state machine, undo/redo history, scene ops, and QML updates."""

    nodesChanged = Signal()
    connectorsChanged = Signal()
    nodeGeometryChanged = Signal(str, float, float, float, float, float, float, float, "QVariantList")

    def __init__(
        self,
        doc: SceneDocument,
        state: AppState,
        overlay_manager: OverlayManager,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._doc = doc
        self._state = state
        self._overlay_manager = overlay_manager
        self._perf_monitor: Optional[PerformanceMonitor] = None
        self._history = HistoryManager()
        self._ism = InteractionStateMachine(initial_tool=state.activeTool)
        self._resolved: dict[str, ResolvedBounds] = resolve_scene_layout(self._doc)

        # Keep ISM aligned with toolbar tool changes
        self._state.activeToolChanged.connect(self._on_active_tool_changed)

        # Active gesture state
        self._tx_label: str = ""
        self._tx_before: Optional[dict[str, Any]] = None
        self._gesture_handle: Optional[str] = None
        self._gesture_start_x: float = 0.0
        self._gesture_start_y: float = 0.0
        self._gesture_orig_geoms: dict[str, tuple[float, float, float, float, float, Optional[float], Optional[float], list[tuple[float, float]]]] = {}
        self._rotate_center: tuple[float, float] = (0.0, 0.0)
        self._rotate_start_angle: float = 0.0
        self._rotate_orig_deg: float = 0.0

    def _on_active_tool_changed(self) -> None:
        self._ism.set_tool(self._state.activeTool)

    def attach_perf_monitor(self, monitor: PerformanceMonitor) -> None:
        self._perf_monitor = monitor

    def _sync_selection_state(self) -> None:
        ids = [nid for nid in self._doc.selected_node_ids if nid in self._doc.nodes]
        if not ids and self._doc.selected_node_id and self._doc.selected_node_id in self._doc.nodes:
            ids = [self._doc.selected_node_id]
        self._doc.set_selection(ids)
        if not ids:
            self._state.set_selection("", "None", 0)
        elif len(ids) == 1:
            n = self._doc.nodes[ids[0]]
            self._state.set_selection(n.id, n.label or n.type.value.capitalize(), 1)
        else:
            self._state.set_selection(ids[0], f"{len(ids)} items", len(ids))

    def _sync_history_state(self) -> None:
        self._state.set_history_flags(self._history.can_undo, self._history.can_redo)

    def _refresh_all(self) -> None:
        self._resolved = resolve_scene_layout(self._doc)
        self._sync_selection_state()
        self._sync_history_state()
        self.nodesChanged.emit()
        self.connectorsChanged.emit()

    def apply_op(self, operation: SceneOperation, record_history: bool = True, label: str = "Edit") -> bool:
        before = self._history.snapshot(self._doc) if record_history else None
        try:
            apply_operation(self._doc, operation)
            if record_history and before is not None:
                after = self._history.snapshot(self._doc)
                self._history.record(label, before, after)
            self._refresh_all()
            return True
        except (OperationError, ValueError) as exc:
            logger.warning("Rejected scene operation %s: %s", type(operation).__name__, exc)
            self._state.set_status_message(f"Invalid operation: {exc}")
            return False

    @Property("QVariantList", notify=nodesChanged)
    def nodes(self) -> list[dict]:
        selected_set = set(self._doc.selected_node_ids)
        if self._doc.selected_node_id:
            selected_set.add(self._doc.selected_node_id)
        resolved = self._resolved
        ordered = sorted(
            self._doc.nodes.values(),
            key=lambda n: (
                resolved[n.id].layer_order if n.id in resolved else 0,
                n.z_index,
            ),
        )
        result: list[dict] = []
        for node in ordered:
            b = resolved.get(node.id)
            wx = b.x if b else node.x
            wy = b.y if b else node.y
            ww = b.width if b else node.width
            wh = b.height if b else node.height
            vis = b.effective_visible if b else node.visible
            op = b.effective_opacity if b else node.style.opacity
            layer_ord = b.layer_order if b else 0
            x2 = node.x2 if node.x2 is not None else wx + ww
            y2 = node.y2 if node.y2 is not None else wy + wh

            result.append(
                {
                    "id": node.id,
                    "label": node.label or node.type.value.capitalize(),
                    "kind": node.type.value,
                    "x": wx,
                    "y": wy,
                    "width": ww,
                    "height": wh,
                    "x2": x2,
                    "y2": y2,
                    "rotation": node.transform.rotation,
                    "cornerRadius": node.corner_radius,
                    "zIndex": layer_ord * 1000 + node.z_index,
                    "visible": vis,
                    "locked": node.locked,
                    "strokeColor": node.style.stroke_color,
                    "strokeWidth": node.style.stroke_width,
                    "fillColor": node.style.fill_color,
                    "opacity": op,
                    "text": node.text,
                    "fontSize": node.style.font_size,
                    "textColor": node.style.text_color,
                    "textAlign": node.style.text_align,
                    "svgSource": _svg_data_uri(node.svg_content),
                    "points": [[px, py] for (px, py) in node.points],
                    "selected": node.id in selected_set,
                }
            )
        return result

    @Property("QVariantList", notify=connectorsChanged)
    def connectors(self) -> list[dict]:
        layer_map = {layer.id: layer for layer in self._doc.layers}
        result: list[dict] = []
        for conn in self._doc.connectors.values():
            layer = layer_map.get(conn.layer_id)
            geom = resolve_connector_geometry(
                conn,
                self._resolved,
                layer_order=layer.order if layer else 1,
                layer_visible=layer.visible if layer else True,
            )
            if geom is None:
                continue
            result.append(
                {
                    "id": geom.id,
                    "style": geom.style,
                    "points": [[px, py] for (px, py) in geom.points],
                    "arrowPoints": [[px, py] for (px, py) in geom.arrow_points],
                    "strokeColor": geom.stroke_color,
                    "strokeWidth": geom.stroke_width,
                    "opacity": geom.opacity,
                    "arrowhead": geom.arrowhead,
                    "zIndex": geom.layer_order * 1000 + geom.z_index,
                    "visible": geom.visible,
                }
            )
        return result

    def _capture_orig_geoms(self, node_ids: list[str]) -> None:
        self._gesture_orig_geoms.clear()
        for nid in node_ids:
            n = self._doc.nodes.get(nid)
            if n is not None and not n.locked:
                self._gesture_orig_geoms[nid] = (
                    n.x,
                    n.y,
                    n.width,
                    n.height,
                    n.transform.rotation,
                    n.x2,
                    n.y2,
                    list(n.points),
                )

    @Slot(float, float, bool)
    def beginOverlayPointer(self, x: float, y: float, shift_pressed: bool = False) -> None:
        if self._state.activeTool != "select" or self._ism.is_busy:
            return

        t0 = time.perf_counter_ns()
        primary_node = self._doc.get_node(self._doc.selected_node_id)

        if primary_node is not None and len(self._doc.selected_node_ids) <= 1 and not shift_pressed:
            b = self._resolved.get(primary_node.id)
            ep_handle = hit_test_endpoint_handle(primary_node, x, y, bounds=b)
            if ep_handle is not None and self._ism.begin_gesture(PointerState.EDITING_ENDPOINT):
                self._tx_label = f"Edit {primary_node.type.value} endpoint"
                self._tx_before = self._history.snapshot(self._doc)
                self._gesture_handle = ep_handle
                self._gesture_start_x, self._gesture_start_y = x, y
                self._capture_orig_geoms([primary_node.id])
                return

            if hit_test_rotation_handle(primary_node, x, y, bounds=b) and self._ism.begin_gesture(PointerState.ROTATING):
                self._tx_label = f"Rotate {primary_node.label or primary_node.type.value}"
                self._tx_before = self._history.snapshot(self._doc)
                bx = b.x if b else primary_node.x
                by = b.y if b else primary_node.y
                bw = b.width if b else primary_node.width
                bh = b.height if b else primary_node.height
                self._rotate_center = (bx + bw / 2.0, by + bh / 2.0)
                self._rotate_start_angle = math.degrees(
                    math.atan2(y - self._rotate_center[1], x - self._rotate_center[0])
                )
                self._rotate_orig_deg = primary_node.transform.rotation
                self._capture_orig_geoms([primary_node.id])
                return

            handle = hit_test_resize_handle(primary_node, x, y, bounds=b)
            if handle is not None and self._ism.begin_gesture(PointerState.RESIZING):
                self._tx_label = f"Resize {primary_node.label or primary_node.type.value}"
                self._tx_before = self._history.snapshot(self._doc)
                self._gesture_handle = handle
                self._gesture_start_x, self._gesture_start_y = x, y
                self._capture_orig_geoms([primary_node.id])
                return

        hit = hit_test_document(self._doc, x, y, resolved=self._resolved)
        elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        if self._perf_monitor is not None:
            self._perf_monitor.record_interaction_ms(elapsed_ms)

        if hit is not None:
            current_ids = list(self._doc.selected_node_ids)
            if shift_pressed:
                if hit.id in current_ids:
                    current_ids.remove(hit.id)
                else:
                    current_ids.append(hit.id)
                self._doc.set_selection(current_ids)
            elif hit.id not in current_ids:
                self._doc.set_selection([hit.id])

            self._sync_selection_state()
            self.nodesChanged.emit()

            if self._doc.selected_node_ids and self._ism.begin_gesture(PointerState.MOVING):
                self._tx_label = (
                    f"Move {len(self._doc.selected_node_ids)} items"
                    if len(self._doc.selected_node_ids) > 1
                    else f"Move {hit.label or hit.type.value}"
                )
                self._tx_before = self._history.snapshot(self._doc)
                self._gesture_start_x, self._gesture_start_y = x, y
                self._capture_orig_geoms(self._doc.selected_node_ids)
                self._state.set_status_message(
                    f"Selected {self._state.selectedNodeLabel}. Drag to move or Shift+click for multi-select."
                )
        else:
            if not shift_pressed and self._doc.selected_node_ids:
                self._doc.set_selection([])
                self._sync_selection_state()
                self.nodesChanged.emit()
                self._state.set_status_message("Selection cleared.")

        self._overlay_manager.ensure_z_order()

    def _emit_node_geometry(self, node: SceneNode) -> None:
        b = self._resolved.get(node.id)
        wx = b.x if b else node.x
        wy = b.y if b else node.y
        ww = b.width if b else node.width
        wh = b.height if b else node.height
        x2 = node.x2 if node.x2 is not None else wx + ww
        y2 = node.y2 if node.y2 is not None else wy + wh
        self.nodeGeometryChanged.emit(
            node.id,
            wx,
            wy,
            ww,
            wh,
            x2,
            y2,
            node.transform.rotation,
            [[px, py] for (px, py) in node.points],
        )

    @Slot(float, float)
    def updateOverlayPointer(self, x: float, y: float) -> None:
        pstate = self._ism.pointer_state
        if pstate == PointerState.IDLE:
            return

        dx = x - self._gesture_start_x
        dy = y - self._gesture_start_y

        if pstate == PointerState.MOVING:
            for nid, (ox, oy, ow, oh, _rot, ox2, oy2, opt_pts) in self._gesture_orig_geoms.items():
                node = self._doc.nodes.get(nid)
                if node is None:
                    continue
                node.x = ox + dx
                node.y = oy + dy
                if ox2 is not None:
                    node.x2 = ox2 + dx
                if oy2 is not None:
                    node.y2 = oy2 + dy
                if node.type == NodeType.FREEHAND and opt_pts:
                    node.points = [(px + dx, py + dy) for (px, py) in opt_pts]

        elif pstate == PointerState.RESIZING and self._gesture_handle is not None:
            for nid, (ox, oy, ow, oh, _rot, _ox2, _oy2, opt_pts) in self._gesture_orig_geoms.items():
                node = self._doc.nodes.get(nid)
                if node is None:
                    continue
                nx, ny, nw, nh = ox, oy, ow, oh
                handle = self._gesture_handle
                if "e" in handle:
                    nw = max(MIN_SHAPE_SIZE, ow + dx)
                if "s" in handle:
                    nh = max(MIN_SHAPE_SIZE, oh + dy)
                if "w" in handle:
                    new_w = max(MIN_SHAPE_SIZE, ow - dx)
                    nx = ox + (ow - new_w)
                    nw = new_w
                if "n" in handle:
                    new_h = max(MIN_SHAPE_SIZE, oh - dy)
                    ny = oy + (oh - new_h)
                    nh = new_h
                node.x, node.y, node.width, node.height = nx, ny, nw, nh
                if node.type == NodeType.FREEHAND and opt_pts:
                    sx = nw / ow if ow > 0 else 1.0
                    sy = nh / oh if oh > 0 else 1.0
                    node.points = [
                        (nx + (px - ox) * sx, ny + (py - oy) * sy)
                        for (px, py) in opt_pts
                    ]

        elif pstate == PointerState.ROTATING:
            cur_angle = math.degrees(
                math.atan2(y - self._rotate_center[1], x - self._rotate_center[0])
            )
            delta = cur_angle - self._rotate_start_angle
            for nid in self._gesture_orig_geoms:
                node = self._doc.nodes.get(nid)
                if node is not None:
                    node.transform.rotation = (self._rotate_orig_deg + delta) % 360.0

        elif pstate == PointerState.EDITING_ENDPOINT and self._gesture_handle is not None:
            for nid, (ox, oy, ow, oh, _rot, ox2, oy2, _pts) in self._gesture_orig_geoms.items():
                node = self._doc.nodes.get(nid)
                if node is None:
                    continue
                cur_x2 = ox2 if ox2 is not None else ox + ow
                cur_y2 = oy2 if oy2 is not None else oy + oh
                if self._gesture_handle == "p1":
                    node.x = x
                    node.y = y
                    node.x2 = cur_x2
                    node.y2 = cur_y2
                else:
                    node.x2 = x
                    node.y2 = y
                node.width = abs((node.x2 or node.x) - node.x)
                node.height = abs((node.y2 or node.y) - node.y)

        self._resolved = resolve_scene_layout(self._doc)
        for nid in self._gesture_orig_geoms:
            node = self._doc.nodes.get(nid)
            if node is not None:
                self._emit_node_geometry(node)
                for cid in node.children:
                    child = self._doc.nodes.get(cid)
                    if child is not None:
                        self._emit_node_geometry(child)
        self.connectorsChanged.emit()

    @Slot(float, float)
    def endOverlayPointer(self, x: float, y: float) -> None:
        if not self._ism.is_busy:
            return
        self._ism.end_gesture()
        if self._tx_before is not None:
            after = self._history.snapshot(self._doc)
            self._history.record(self._tx_label, self._tx_before, after)
            self._tx_before = None
            self._sync_history_state()
        self._gesture_handle = None
        self._gesture_orig_geoms.clear()
        self._state.set_status_message(f"Completed: {self._tx_label}.")

    @Slot(str, float, float, float, float)
    def commitStructuredShape(
        self, tool: str, x1: float, y1: float, x2: float, y2: float
    ) -> None:
        if tool not in {"rectangle", "ellipse", "line", "arrow"}:
            return

        is_click_only = math.hypot(x2 - x1, y2 - y1) < 6.0
        if tool in {"line", "arrow"}:
            if is_click_only:
                x2, y2 = x1 + 160.0, y1 + 60.0
            node = SceneNode(
                id=new_id(tool),
                type=NodeType(tool),
                label=tool.capitalize(),
                layer_id="content",
                x=x1,
                y=y1,
                width=abs(x2 - x1),
                height=abs(y2 - y1),
                x2=x2,
                y2=y2,
                z_index=self._doc.next_z_index(),
                style=Style(stroke_color="#38BDF8", stroke_width=3.0, fill_color="transparent"),
            )
        else:
            if is_click_only:
                nx, ny, nw, nh = x1 - 70.0, y1 - 45.0, 140.0, 90.0
            else:
                nx, ny = min(x1, x2), min(y1, y2)
                nw = max(MIN_SHAPE_SIZE, abs(x2 - x1))
                nh = max(MIN_SHAPE_SIZE, abs(y2 - y1))
            color = "#38BDF8" if tool == "rectangle" else "#F472B6"
            node = SceneNode(
                id=new_id(tool),
                type=NodeType(tool),
                label=f"Transparent {tool.capitalize()}",
                layer_id="content",
                x=nx,
                y=ny,
                width=nw,
                height=nh,
                z_index=self._doc.next_z_index(),
                style=Style(stroke_color=color, stroke_width=3.0, fill_color="transparent"),
            )

        if self.apply_op(CreateNodeOp(node=node), record_history=True, label=f"Create {tool}"):
            self._doc.set_selection([node.id])
            self._sync_selection_state()
            self.nodesChanged.emit()
            self._state.set_status_message(f"Created '{node.label}'.")
            self._overlay_manager.ensure_z_order()

    @Slot("QVariantList")
    def commitFreehandStroke(self, raw_points: list) -> None:
        pts: list[tuple[float, float]] = []
        for item in raw_points:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                pts.append((float(item[0]), float(item[1])))
        if len(pts) < 2:
            return

        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        stroke = SceneNode(
            id=new_id("freehand"),
            type=NodeType.FREEHAND,
            label="Freehand Stroke",
            layer_id="content",
            x=min_x,
            y=min_y,
            width=max(8.0, max_x - min_x),
            height=max(8.0, max_y - min_y),
            z_index=self._doc.next_z_index(),
            style=Style(
                stroke_color="#FBBF24",
                stroke_width=3.5,
                fill_color="transparent",
                opacity=1.0,
            ),
            points=pts,
        )
        if self.apply_op(CreateNodeOp(node=stroke), record_history=True, label="Freehand stroke"):
            self._doc.set_selection([stroke.id])
            self._sync_selection_state()
            self.nodesChanged.emit()
            self._state.set_status_message(f"Created '{stroke.label}' ({len(pts)} points).")
            self._overlay_manager.ensure_z_order()

    @Slot()
    def undo(self) -> None:
        if not self._history.can_undo:
            return
        self._ism.cancel_gesture()
        restored, label = self._history.undo()
        self._doc = restored
        self._refresh_all()
        self._state.set_status_message(f"Undid: {label}.")

    @Slot()
    def redo(self) -> None:
        if not self._history.can_redo:
            return
        self._ism.cancel_gesture()
        restored, label = self._history.redo()
        self._doc = restored
        self._refresh_all()
        self._state.set_status_message(f"Redid: {label}.")

    @Slot()
    def clearSelection(self) -> None:
        self._ism.cancel_gesture()
        if self._doc.selected_node_ids or self._doc.selected_node_id is not None:
            self._doc.set_selection([])
            self._sync_selection_state()
            self.nodesChanged.emit()
            self._state.set_status_message("Selection cleared.")

    @Slot()
    def deleteSelected(self) -> None:
        ids = list(self._doc.selected_node_ids)
        if not ids and self._doc.selected_node_id:
            ids = [self._doc.selected_node_id]
        if not ids:
            return

        before = self._history.snapshot(self._doc)
        deleted_count = 0
        for nid in ids:
            if nid in self._doc.nodes:
                try:
                    apply_operation(self._doc, DeleteNodeOp(node_id=nid))
                    deleted_count += 1
                except OperationError as exc:
                    logger.warning("Could not delete %s: %s", nid, exc)

        if deleted_count > 0:
            self._doc.set_selection([])
            after = self._history.snapshot(self._doc)
            self._history.record(f"Delete {deleted_count} item(s)", before, after)
            self._refresh_all()
            self._state.set_status_message(f"Deleted {deleted_count} item(s).")

    @Slot(str)
    def submitComposerText(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return

        lowered = cleaned.lower()
        if lowered in {"clear", "deselect", "none"}:
            self.clearSelection()
        elif lowered in {"delete", "remove"}:
            self.deleteSelected()
        elif lowered == "undo":
            self.undo()
        elif lowered == "redo":
            self.redo()
        elif lowered in {"pass", "passthrough", "pass-through"}:
            self._overlay_manager.selectTool("passthrough")
        elif lowered in {"draw", "freehand", "pen"}:
            self._overlay_manager.selectTool("freehand")
        elif lowered in {"rect", "rectangle", "box"}:
            self._overlay_manager.selectTool("rectangle")
        elif lowered in {"ellipse", "circle"}:
            self._overlay_manager.selectTool("ellipse")
        elif lowered == "line":
            self._overlay_manager.selectTool("line")
        elif lowered == "arrow":
            self._overlay_manager.selectTool("arrow")
        elif lowered in {"select", "selection"}:
            self._overlay_manager.selectTool("select")
        elif lowered in {"hide", "show", "toggle"}:
            self._overlay_manager.toggleOverlayVisibility()
        else:
            self._state.set_status_message(f'Composer received: "{cleaned}"')

    @Slot()
    def quitApp(self) -> None:
        logger.info("Quit requested from composer")
        QGuiApplication.quit()
