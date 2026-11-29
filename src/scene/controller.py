from __future__ import annotations

import math
import random
import time
from typing import Any, Optional
from urllib.parse import quote

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

from pathlib import Path
import re
from src.commands.context import ContextManager
from src.commands.executor import CommandExecutor
from src.animation.manager import AnimationManager
from src.animation.models import AnimationFrameState, AnimationSpec
from src.audio.sound_fx import SoundEffectsManager
from src.commands.interpreter import CompositeInterpreter
from src.core.close_machine import CloseDecision, CloseStateMachine
from src.core.logging import get_logger
from src.core.preferences import AppPreferences, PreferencesStore
from src.persistence.autosave import AutosaveService, RecoveryInfo
from src.persistence.schema import (
    PersistenceError,
    ProjectDocumentSettings,
    ProjectFile,
    ProjectMetadata,
    compute_scene_content_hash,
)
from src.persistence.service import PersistenceService
from src.core.state import AppState
from src.platform.perf_monitor import PerformanceMonitor
from src.scene.connectors import (
    ConnectorGeometry,
    compute_connector_pairs,
    hit_test_connector,
    hit_test_connector_endpoint,
    hit_test_connectors_lasso,
    hit_test_connectors_marquee,
    resolve_connector_geometry,
)
from src.scene.history import HistoryManager
from src.scene.hit_test import (
    hit_test_document,
    hit_test_lasso,
    hit_test_marquee,
    hit_test_endpoint_handle,
    hit_test_resize_handle,
    hit_test_rotation_handle,
)
from src.scene.interaction import InteractionStateMachine, PointerState
from src.scene.layout import ResolvedBounds, resolve_scene_layout
from src.scene.models import (
    Connector,
    ConnectorStyle,
    NodeType,
    SceneDocument,
    SceneNode,
    Style,
    model_from_dict,
    model_to_dict,
    new_id,
)
from src.scene.operations import (
    CreateConnectorOp,
    CreateNodeOp,
    DeleteConnectorOp,
    DeleteNodeOp,
    OperationError,
    SceneOperation,
    UpdateConnectorOp,
    UpdateNodeOp,
    UpdateStyleOp,
    apply_operation,
)
from src.windowing.overlay_manager import OverlayManager

MIN_SHAPE_SIZE = 24.0

_RANDOM_COLORS = [
    "#38BDF8",
    "#F472B6",
    "#34D399",
    "#FBBF24",
    "#A78BFA",
    "#FB7185",
    "#F97316",
    "#2DD4BF",
]


def _pick_color(state: AppState) -> str:
    if state.randomizeShapeColor:
        return random.choice(_RANDOM_COLORS)
    return state.shapeColor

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
    connectorsLiveUpdated = Signal("QVariantList")
    nodeGeometryChanged = Signal(str, float, float, float, float, float, float, float, "QVariantList")
    nodeAnimationUpdated = Signal(str, float, float, float, float, float, float, str)
    connectorAnimationUpdated = Signal("QVariantMap")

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
        self._context = ContextManager()
        self._interpreter = CompositeInterpreter()
        self._executor = CommandExecutor()
        self._sound_fx = SoundEffectsManager(
            enabled=state.soundEnabled,
            volume=state.soundVolume,
        )
        self._anim_manager = AnimationManager(
            on_started=self._on_anim_started,
        )
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._tick_animations)
        self._last_anim_tick_ns: int = 0
        self._persistence = PersistenceService()
        self._autosave = AutosaveService(interval_sec=15.0)
        self._project_path: Optional[Path] = None
        self._project_meta = ProjectMetadata(
            title=str(doc.metadata.get("title") or "Untitled Project")
        )
        self._clean_hash: str = compute_scene_content_hash(self._doc)
        self._pending_recovery: Optional[RecoveryInfo] = None
        self._close_sm = CloseStateMachine()
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setInterval(int(self._autosave.interval_sec * 1000))
        self._autosave_timer.timeout.connect(self._on_autosave_tick)
        self._autosave_timer.start()
        self._prefs_store = PreferencesStore()
        self._prefs = self._prefs_store.load()
        self._apply_preferences_to_runtime(persist=False)
        self._sync_project_state()
        self._ism = InteractionStateMachine(initial_tool=state.activeTool)
        self._resolved: dict[str, ResolvedBounds] = resolve_scene_layout(self._doc)

        self._state.activeToolChanged.connect(self._on_active_tool_changed)

        self._tx_label: str = ""
        self._tx_before: Optional[dict[str, Any]] = None
        self._gesture_handle: Optional[str] = None
        self._gesture_start_x: float = 0.0
        self._gesture_start_y: float = 0.0
        self._gesture_orig_geoms: dict[str, tuple[float, float, float, float, float, Optional[float], Optional[float], list[tuple[float, float]]]] = {}
        self._rotate_center: tuple[float, float] = (0.0, 0.0)
        self._rotate_start_angle: float = 0.0
        self._rotate_orig_deg: float = 0.0

        # Cable-pull state for disconnecting/reconnecting connectors
        self._pull_conn_id: Optional[str] = None
        self._pull_end: Optional[str] = None
        self._pull_fixed_pt: tuple[float, float] = (0.0, 0.0)
        self._clipboard_nodes: list[dict[str, Any]] = []
        self._overlay_width: float = 1920.0
        self._overlay_height: float = 1080.0
        self._marquee_base_ids: list[str] = []
        self._marquee_base_conn_ids: list[str] = []

    def _on_active_tool_changed(self) -> None:
        self._ism.set_tool(self._state.activeTool)

    def attach_perf_monitor(self, monitor: PerformanceMonitor) -> None:
        self._perf_monitor = monitor

    def _on_anim_started(self, spec: AnimationSpec) -> None:
        if spec.sound_cue:
            self._sound_fx.trigger(spec.sound_cue)

    def _emit_animation_frames(self, frames: list[AnimationFrameState]) -> None:
        conn_updates: dict[str, float] = {}
        for f in frames:
            if f.target_kind == "connector":
                conn_updates[f.target_id] = 1.0 if not f.active else f.progress
            else:
                self.nodeAnimationUpdated.emit(
                    f.target_id,
                    1.0 if not f.active else f.progress,
                    1.0 if not f.active else f.opacity_mul,
                    0.0 if not f.active else f.dx,
                    0.0 if not f.active else f.dy,
                    1.0 if not f.active else f.scale,
                    0.0 if not f.active else f.rotation_deg,
                    f.animation_type,
                )
        if conn_updates:
            self.connectorAnimationUpdated.emit(conn_updates)

    def _tick_animations(self) -> None:
        now_ns = time.perf_counter_ns()
        if self._last_anim_tick_ns == 0:
            dt_ms = 16.0
        else:
            dt_ms = max(1.0, min(50.0, (now_ns - self._last_anim_tick_ns) / 1_000_000.0))
        self._last_anim_tick_ns = now_ns

        changed = self._anim_manager.step(dt_ms * self._state.animationSpeed)
        if changed:
            self._emit_animation_frames(changed)
        self._state.set_active_animation_count(self._anim_manager.active_count)
        if not self._anim_manager.is_running:
            self._anim_timer.stop()
            self._last_anim_tick_ns = 0

    def _start_animation_loop(self) -> None:
        self._state.set_active_animation_count(self._anim_manager.active_count)
        if self._anim_manager.is_running and not self._anim_timer.isActive():
            self._last_anim_tick_ns = time.perf_counter_ns()
            self._anim_timer.start()

    @Slot()
    def skipAnimations(self) -> None:
        flushed = self._anim_manager.skip_all()
        self._anim_timer.stop()
        self._last_anim_tick_ns = 0
        if flushed:
            self._emit_animation_frames(flushed)
        self._state.set_active_animation_count(0)
        self._state.set_status_message("Animations skipped.")

    @Slot()
    def cancelAnimations(self) -> None:
        cancelled = self._anim_manager.cancel_all()
        self._anim_timer.stop()
        self._last_anim_tick_ns = 0
        if cancelled:
            self._emit_animation_frames(cancelled)
        self._state.set_active_animation_count(0)


    def _apply_preferences_to_runtime(self, persist: bool = True) -> None:
        p = self._prefs
        self._state.set_shape_color(p.default_stroke_color)
        self._state.set_randomize_shape_color(p.randomize_shape_color)
        self._state.set_animations_enabled(p.animations_enabled)
        self._sound_fx.enabled = p.sound_enabled
        self._sound_fx.volume = p.sound_volume
        self._state.set_sound_enabled(p.sound_enabled)
        self._state.set_sound_volume(p.sound_volume)
        self._autosave_timer.setInterval(int(p.autosave_interval_sec * 1000))
        self._state.set_preferences(
            default_fill_color=p.default_fill_color,
            default_stroke_width=p.default_stroke_width,
            grid_size=p.grid_size,
            animation_speed=p.animation_speed,
            autosave_interval_sec=p.autosave_interval_sec,
            startup_mode=p.startup_mode,
            show_diagnostics=p.show_diagnostics,
        )
        if persist:
            self._prefs_store.save(p)

    @Slot(str)
    def setDefaultFillColor(self, color: str) -> None:
        self._prefs.default_fill_color = color.strip() or "transparent"
        self._apply_preferences_to_runtime()

    @Slot(float)
    def setDefaultStrokeWidth(self, width: float) -> None:
        self._prefs.default_stroke_width = max(0.5, min(20.0, float(width)))
        self._apply_preferences_to_runtime()

    @Slot(float)
    def setGridSize(self, size: float) -> None:
        self._prefs.grid_size = max(10.0, min(200.0, float(size)))
        self._apply_preferences_to_runtime()

    @Slot(float)
    def setAnimationSpeed(self, speed: float) -> None:
        self._prefs.animation_speed = max(0.25, min(3.0, float(speed)))
        self._apply_preferences_to_runtime()

    @Slot(float)
    def setAutosaveInterval(self, seconds: float) -> None:
        self._prefs.autosave_interval_sec = max(5.0, min(300.0, float(seconds)))
        self._apply_preferences_to_runtime()

    @Slot(str)
    def setStartupMode(self, mode: str) -> None:
        if mode in {"passthrough", "select"}:
            self._prefs.startup_mode = mode
            self._apply_preferences_to_runtime()

    @Slot(bool)
    def setShowDiagnostics(self, enabled: bool) -> None:
        self._prefs.show_diagnostics = bool(enabled)
        self._apply_preferences_to_runtime()

    @Slot()
    def resetPreferences(self) -> None:
        self._prefs = AppPreferences()
        self._apply_preferences_to_runtime()
        self._state.set_status_message("Preferences reset to defaults.")

    @Slot(bool)
    def setAnimationsEnabled(self, enabled: bool) -> None:
        self._prefs.animations_enabled = bool(enabled)
        self._prefs_store.save(self._prefs)
        self._state.set_animations_enabled(enabled)
        if not enabled:
            self.skipAnimations()
        self._state.set_status_message(f"Animations {'enabled' if enabled else 'disabled'}.")

    @Slot(bool)
    def setSoundEnabled(self, enabled: bool) -> None:
        self._prefs.sound_enabled = bool(enabled)
        self._prefs_store.save(self._prefs)
        self._sound_fx.enabled = enabled
        self._state.set_sound_enabled(enabled)
        self._state.set_status_message(f"Sound effects {'enabled' if enabled else 'muted'}.")

    @Slot(float)
    def setSoundVolume(self, volume: float) -> None:
        self._sound_fx.volume = volume
        self._prefs.sound_volume = self._sound_fx.volume
        self._prefs_store.save(self._prefs)
        self._state.set_sound_volume(self._sound_fx.volume)

    def _sync_selection_state(self) -> None:
        node_ids = [nid for nid in self._doc.selected_node_ids if nid in self._doc.nodes]
        if not node_ids and self._doc.selected_node_id and self._doc.selected_node_id in self._doc.nodes:
            node_ids = [self._doc.selected_node_id]
        conn_ids = [cid for cid in self._doc.selected_connector_ids if cid in self._doc.connectors]
        if not conn_ids and self._doc.selected_connector_id and self._doc.selected_connector_id in self._doc.connectors:
            conn_ids = [self._doc.selected_connector_id]

        self._doc.set_selection(node_ids, keep_connectors=True)
        self._doc.set_connector_selections(conn_ids)

        if node_ids:
            self._context.record_referenced(node_ids)

        total = len(node_ids) + len(conn_ids)
        if total == 0:
            self._state.set_selection("", "None", 0, connector_id="")
        elif len(node_ids) == 1 and not conn_ids:
            n = self._doc.nodes[node_ids[0]]
            self._state.set_selection(n.id, n.label or n.type.value.capitalize(), 1, connector_id="")
        elif len(conn_ids) == 1 and not node_ids:
            conn = self._doc.connectors[conn_ids[0]]
            label = "Arrow Connector" if conn.arrowhead else ("Dotted Connector" if conn.dashed else "Line Connector")
            self._state.set_selection("", label, 0, connector_id=conn.id)
        else:
            self._state.set_selection(
                node_ids[0] if node_ids else "",
                f"{total} items",
                len(node_ids),
                connector_id=conn_ids[0] if conn_ids else "",
            )

    def _sync_history_state(self) -> None:
        self._state.set_history_flags(self._history.can_undo, self._history.can_redo)

    def _refresh_all(self) -> None:
        self._resolved = resolve_scene_layout(self._doc)
        self._sync_selection_state()
        self._sync_history_state()
        self._sync_project_state()
        self.nodesChanged.emit()
        for node in self._doc.nodes.values():
            self._emit_node_geometry(node)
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

    def _resolved_connector_geoms(self) -> list[ConnectorGeometry]:
        layer_map = {layer.id: layer for layer in self._doc.layers}
        geoms: list[ConnectorGeometry] = []
        for conn in self._doc.connectors.values():
            layer = layer_map.get(conn.layer_id)
            geom = resolve_connector_geometry(
                conn,
                self._resolved,
                layer_order=layer.order if layer else 1,
                layer_visible=layer.visible if layer else True,
                nodes_map=self._doc.nodes,
            )
            if geom is not None:
                geoms.append(geom)
        return geoms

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
            rot = b.effective_rotation if b else node.transform.rotation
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
                    "rotation": rot,
                    "cornerRadius": node.corner_radius,
                    "zIndex": layer_ord * 1000 + node.z_index,
                    "visible": vis,
                    "locked": node.locked,
                    "strokeColor": node.style.stroke_color,
                    "strokeWidth": node.style.stroke_width,
                    "fillColor": node.style.fill_color,
                    "opacity": op,
                    "dashed": node.style.dashed,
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
        selected_conn_set = set(self._doc.selected_connector_ids)
        if self._doc.selected_connector_id:
            selected_conn_set.add(self._doc.selected_connector_id)
        result: list[dict] = []
        for geom in self._resolved_connector_geoms():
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
                    "dashed": geom.dashed,
                    "zIndex": geom.layer_order * 1000 + geom.z_index,
                    "visible": geom.visible,
                    "selected": geom.id in selected_conn_set,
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

    @Slot(float, float, result="QVariantList")
    def tryBeginConnectorPull(self, x: float, y: float) -> list:
        """If (x, y) hits an endpoint of the selected connector, start cable-pull and return [fx, fy, arrowhead, dashed]."""
        if not self._doc.selected_connector_id or self._ism.is_busy:
            return []
        for geom in self._resolved_connector_geoms():
            if geom.id != self._doc.selected_connector_id:
                continue
            end_hit = hit_test_connector_endpoint(geom, x, y)
            if end_hit is not None and self._ism.begin_gesture(PointerState.DISCONNECTING_CONNECTOR):
                self._pull_conn_id = geom.id
                self._pull_end = end_hit
                self._pull_fixed_pt = geom.points[-1] if end_hit == "source" else geom.points[0]
                return [self._pull_fixed_pt[0], self._pull_fixed_pt[1], geom.arrowhead, geom.dashed]
        return []

    @Slot(float, float)
    def endConnectorPull(self, x: float, y: float) -> None:
        if self._ism.pointer_state != PointerState.DISCONNECTING_CONNECTOR:
            return
        self._ism.end_gesture()
        conn_id = self._pull_conn_id
        end_hit = self._pull_end
        fixed_pt = self._pull_fixed_pt
        self._pull_conn_id = None
        self._pull_end = None

        conn = self._doc.connectors.get(conn_id) if conn_id else None
        if conn is None or end_hit is None:
            return

        target_node = hit_test_document(self._doc, x, y, resolved=self._resolved)
        other_id = conn.target_id if end_hit == "source" else conn.source_id

        if target_node is not None and target_node.id != other_id:
            field = "source_id" if end_hit == "source" else "target_id"
            self.apply_op(
                UpdateConnectorOp(connector_id=conn.id, updates={field: target_node.id}),
                record_history=True,
                label="Reconnect cable",
            )
            self._state.set_status_message(f"Reconnected to '{target_node.label or target_node.type.value}'.")
            return

        # Pulled off into empty space: disconnect into a standalone line/arrow!
        before = self._history.snapshot(self._doc)
        try:
            apply_operation(self._doc, DeleteConnectorOp(connector_id=conn.id))
            p1 = (x, y) if end_hit == "source" else fixed_pt
            p2 = fixed_pt if end_hit == "source" else (x, y)
            ntype = NodeType.ARROW if conn.arrowhead else NodeType.LINE
            standalone = SceneNode(
                id=new_id(ntype.value),
                type=ntype,
                label="Disconnected " + ntype.value.capitalize(),
                layer_id=conn.layer_id,
                x=p1[0],
                y=p1[1],
                width=abs(p2[0] - p1[0]),
                height=abs(p2[1] - p1[1]),
                x2=p2[0],
                y2=p2[1],
                z_index=self._doc.next_z_index(),
                style=Style(
                    stroke_color=conn.stroke_color,
                    stroke_width=conn.stroke_width,
                    fill_color="transparent",
                    dashed=conn.dashed,
                ),
            )
            apply_operation(self._doc, CreateNodeOp(node=standalone))
            self._doc.set_selection([standalone.id])
            self._history.record("Disconnect cable", before, self._history.snapshot(self._doc))
            self._refresh_all()
            self._state.set_status_message("Disconnected connector into standalone line/arrow.")
        except (OperationError, ValueError) as exc:
            logger.warning("Failed to disconnect connector: %s", exc)

    @Slot(float, float, bool, result=bool)
    def trySelectOrEditAt(self, x: float, y: float, ctrl_pressed: bool = False) -> bool:
        """Attempt to select or start editing an existing shape, connector, or handle."""
        if self._state.activeTool == "passthrough" or self._ism.is_busy:
            return False

        t0 = time.perf_counter_ns()
        primary_node = self._doc.get_node(self._doc.selected_node_id)

        if primary_node is not None and len(self._doc.selected_node_ids) <= 1 and not ctrl_pressed:
            b = self._resolved.get(primary_node.id)
            ep_handle = hit_test_endpoint_handle(primary_node, x, y, bounds=b)
            if ep_handle is not None and self._ism.begin_gesture(PointerState.EDITING_ENDPOINT):
                self._tx_label = f"Edit {primary_node.type.value} endpoint"
                self._tx_before = self._history.snapshot(self._doc)
                self._gesture_handle = ep_handle
                self._gesture_start_x, self._gesture_start_y = x, y
                self._capture_orig_geoms([primary_node.id])
                return True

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
                return True

            handle = hit_test_resize_handle(primary_node, x, y, bounds=b)
            if handle is not None and self._ism.begin_gesture(PointerState.RESIZING):
                self._tx_label = f"Resize {primary_node.label or primary_node.type.value}"
                self._tx_before = self._history.snapshot(self._doc)
                self._gesture_handle = handle
                self._gesture_start_x, self._gesture_start_y = x, y
                self._capture_orig_geoms([primary_node.id])
                return True

        hit = hit_test_document(self._doc, x, y, resolved=self._resolved)
        elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        if self._perf_monitor is not None:
            self._perf_monitor.record_interaction_ms(elapsed_ms)

        if hit is not None:
            cancelled_f = self._anim_manager.cancel_target(hit.id)
            if cancelled_f is not None:
                self._emit_animation_frames([cancelled_f])
                self._state.set_active_animation_count(self._anim_manager.active_count)
            current_ids = list(self._doc.selected_node_ids)
            if ctrl_pressed:
                if hit.id in current_ids:
                    current_ids.remove(hit.id)
                else:
                    current_ids.append(hit.id)
                self._doc.set_selection(current_ids)
            elif hit.id not in current_ids:
                self._doc.set_selection([hit.id])

            self._sync_selection_state()
            self.nodesChanged.emit()
            self.connectorsChanged.emit()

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
                    f"Selected {self._state.selectedNodeLabel}. Drag to move or Ctrl+click for multi-select."
                )
            self._overlay_manager.ensure_z_order()
            return True

        # Check connectors if no node was hit
        for geom in reversed(self._resolved_connector_geoms()):
            if hit_test_connector(geom, x, y):
                self._doc.set_connector_selection(geom.id)
                self._sync_selection_state()
                self.nodesChanged.emit()
                self.connectorsChanged.emit()
                self._state.set_status_message(
                    "Connector selected: drag either endpoint to reconnect or pull off to disconnect."
                )
                self._overlay_manager.ensure_z_order()
                return True

        return False

    @Slot(float, float, bool)
    def beginOverlayPointer(self, x: float, y: float, ctrl_pressed: bool = False) -> None:
        if self._state.activeTool == "passthrough" or self._ism.is_busy:
            return

        if self.tryBeginConnectorPull(x, y):
            return

        if self.trySelectOrEditAt(x, y, ctrl_pressed):
            return

        if not ctrl_pressed and (self._doc.selected_node_ids or self._doc.selected_connector_id):
            self._doc.set_selection([])
            self._doc.set_connector_selection(None)
            self._sync_selection_state()
            self.nodesChanged.emit()
            self.connectorsChanged.emit()
            self._state.set_status_message("Selection cleared.")

        self._overlay_manager.ensure_z_order()

    def _emit_node_geometry(self, node: SceneNode) -> None:
        b = self._resolved.get(node.id)
        wx = b.x if b else node.x
        wy = b.y if b else node.y
        ww = b.width if b else node.width
        wh = b.height if b else node.height
        rot = b.effective_rotation if b else node.transform.rotation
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
            rot,
            [[px, py] for (px, py) in node.points],
        )

    @Slot(float, float)
    @Slot(float, float, bool)
    def updateOverlayPointer(self, x: float, y: float, shift_pressed: bool = False) -> None:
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
            for nid, (ox, oy, ow, oh, orig_rot, _ox2, _oy2, opt_pts) in self._gesture_orig_geoms.items():
                node = self._doc.nodes.get(nid)
                if node is None:
                    continue

                rad_neg = math.radians(-orig_rot)
                ldx = dx * math.cos(rad_neg) - dy * math.sin(rad_neg)
                ldy = dx * math.sin(rad_neg) + dy * math.cos(rad_neg)

                handle = self._gesture_handle
                nw = ow
                nh = oh
                if "e" in handle:
                    nw = max(MIN_SHAPE_SIZE, ow + ldx)
                elif "w" in handle:
                    nw = max(MIN_SHAPE_SIZE, ow - ldx)
                if "s" in handle:
                    nh = max(MIN_SHAPE_SIZE, oh + ldy)
                elif "n" in handle:
                    nh = max(MIN_SHAPE_SIZE, oh - ldy)

                if shift_pressed and ow > 0 and oh > 0:
                    if handle in {"e", "w"}:
                        scale = max(nw / ow, MIN_SHAPE_SIZE / ow, MIN_SHAPE_SIZE / oh)
                    elif handle in {"n", "s"}:
                        scale = max(nh / oh, MIN_SHAPE_SIZE / ow, MIN_SHAPE_SIZE / oh)
                    else:
                        scale = max(nw / ow, nh / oh, MIN_SHAPE_SIZE / ow, MIN_SHAPE_SIZE / oh)
                    nw = ow * scale
                    nh = oh * scale

                orig_cx = ox + ow / 2.0
                orig_cy = oy + oh / 2.0
                ax_local = (-ow / 2.0 if "e" in handle else (ow / 2.0 if "w" in handle else 0.0))
                ay_local = (-oh / 2.0 if "s" in handle else (oh / 2.0 if "n" in handle else 0.0))

                rad_pos = math.radians(orig_rot)
                cos_p, sin_p = math.cos(rad_pos), math.sin(rad_pos)
                anchor_wx = orig_cx + ax_local * cos_p - ay_local * sin_p
                anchor_wy = orig_cy + ax_local * sin_p + ay_local * cos_p

                ocx_local = (nw / 2.0 if "e" in handle else (-nw / 2.0 if "w" in handle else 0.0))
                ocy_local = (nh / 2.0 if "s" in handle else (-nh / 2.0 if "n" in handle else 0.0))
                new_cx = anchor_wx + ocx_local * cos_p - ocy_local * sin_p
                new_cy = anchor_wy + ocx_local * sin_p + ocy_local * cos_p

                nx = new_cx - nw / 2.0
                ny = new_cy - nh / 2.0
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
        self.connectorsLiveUpdated.emit(self.connectors)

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
        if tool not in {"rectangle", "ellipse", "line", "arrow", "dotted"}:
            return

        if math.hypot(x2 - x1, y2 - y1) < 6.0:
            if not self.trySelectOrEditAt(x2, y2, False):
                self.clearSelection()
            else:
                self.endOverlayPointer(x2, y2)
            return

        if tool in {"line", "arrow", "dotted"}:
            src_hit = hit_test_document(self._doc, x1, y1, resolved=self._resolved)
            dst_hit = hit_test_document(self._doc, x2, y2, resolved=self._resolved)
            if src_hit is not None and dst_hit is not None and src_hit.id != dst_hit.id:
                conn = Connector(
                    id=new_id("conn"),
                    source_id=src_hit.id,
                    target_id=dst_hit.id,
                    connector_style=ConnectorStyle.STRAIGHT,
                    arrowhead=(tool == "arrow"),
                    dashed=(tool == "dotted"),
                    stroke_color=_pick_color(self._state),
                    stroke_width=2.5,
                    z_index=self._doc.next_z_index(),
                )
                if self.apply_op(CreateConnectorOp(connector=conn), record_history=True, label=f"Connect {tool}"):
                    self._doc.set_connector_selection(conn.id)
                    self._sync_selection_state()
                    self.nodesChanged.emit()
                    self.connectorsChanged.emit()
                    self._state.set_status_message(
                        f"Connected '{src_hit.label}' to '{dst_hit.label}'."
                    )
                    self._overlay_manager.ensure_z_order()
                return

            ntype = NodeType.ARROW if tool == "arrow" else NodeType.LINE
            label = "Dotted Line" if tool == "dotted" else tool.capitalize()
            node = SceneNode(
                id=new_id(tool),
                type=ntype,
                label=label,
                layer_id="content",
                x=x1,
                y=y1,
                width=abs(x2 - x1),
                height=abs(y2 - y1),
                x2=x2,
                y2=y2,
                z_index=self._doc.next_z_index(),
                style=Style(
                    stroke_color="#38BDF8",
                    stroke_width=3.0,
                    fill_color="transparent",
                    dashed=(tool == "dotted"),
                ),
            )
        else:
            nx, ny = min(x1, x2), min(y1, y2)
            nw = max(MIN_SHAPE_SIZE, abs(x2 - x1))
            nh = max(MIN_SHAPE_SIZE, abs(y2 - y1))
            color = _pick_color(self._state)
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
                stroke_color=_pick_color(self._state),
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
        self.cancelAnimations()
        self._ism.cancel_gesture()
        self._sound_fx.trigger('undo')
        restored, label = self._history.undo()
        self._doc = restored
        self._refresh_all()
        self._state.set_status_message(f"Undid: {label}.")

    @Slot()
    def redo(self) -> None:
        if not self._history.can_redo:
            return
        self.cancelAnimations()
        self._ism.cancel_gesture()
        restored, label = self._history.redo()
        self._doc = restored
        self._refresh_all()
        self._state.set_status_message(f"Redid: {label}.")




    @Slot(float, float, result=str)
    def getResizeCursorAt(self, x: float, y: float) -> str:
        if self._state.isPassThrough or self._ism.is_busy:
            return ""
        primary = self._doc.get_node(self._doc.selected_node_id)
        if primary is None or len(self._doc.selected_node_ids) > 1:
            return ""
        b = self._resolved.get(primary.id)
        h = hit_test_resize_handle(primary, x, y, bounds=b)
        if h is None:
            return ""
        if h in {"n", "s"}:
            return "ns"
        if h in {"e", "w"}:
            return "ew"
        if h in {"nw", "se"}:
            return "nwse"
        return "nesw"

    @Slot(float, float, result=bool)
    def isRotationZoneAt(self, x: float, y: float) -> bool:
        if self._state.isPassThrough or self._ism.is_busy:
            return False
        primary = self._doc.get_node(self._doc.selected_node_id)
        if primary is None or len(self._doc.selected_node_ids) > 1:
            return False
        b = self._resolved.get(primary.id)
        if hit_test_resize_handle(primary, x, y, bounds=b) is not None:
            return False
        return hit_test_rotation_handle(primary, x, y, bounds=b)

    @Slot(bool)
    def beginMarqueeSelection(self, add_to_selection: bool = False) -> None:
        if add_to_selection:
            self._marquee_base_ids = list(self._doc.selected_node_ids)
            self._marquee_base_conn_ids = list(self._doc.selected_connector_ids)
        else:
            self._marquee_base_ids = []
            self._marquee_base_conn_ids = []
            if self._doc.selected_node_ids or self._doc.selected_connector_ids or self._doc.selected_connector_id:
                self._doc.set_selection([])
                self._doc.set_connector_selection(None)
                self._sync_selection_state()
                self.nodesChanged.emit()
                self.connectorsChanged.emit()

    def _apply_ordered_marquee_hits(
        self,
        matched_ids: list[str],
        add_to_selection: bool,
        matched_conn_ids: Optional[list[str]] = None,
    ) -> None:
        matched_set = set(matched_ids)
        base = list(self._marquee_base_ids) if add_to_selection else []
        ordered = list(base)
        for nid in self._doc.selected_node_ids:
            if nid in matched_set and nid not in ordered:
                ordered.append(nid)
        for nid in matched_ids:
            if nid not in ordered:
                ordered.append(nid)

        conn_ids_in = matched_conn_ids or []
        conn_set = set(conn_ids_in)
        base_c = list(self._marquee_base_conn_ids) if add_to_selection else []
        ordered_c = list(base_c)
        for cid in self._doc.selected_connector_ids:
            if cid in conn_set and cid not in ordered_c:
                ordered_c.append(cid)
        for cid in conn_ids_in:
            if cid not in ordered_c:
                ordered_c.append(cid)

        if ordered != self._doc.selected_node_ids or ordered_c != self._doc.selected_connector_ids:
            self._doc.set_selection(ordered, keep_connectors=True)
            self._doc.set_connector_selections(ordered_c)
            self._sync_selection_state()
            self.nodesChanged.emit()
            self.connectorsChanged.emit()

    @Slot(float, float, float, float, bool)
    def updateMarqueeSelection(
        self, x1: float, y1: float, x2: float, y2: float, add_to_selection: bool = False
    ) -> None:
        if math.hypot(x2 - x1, y2 - y1) < 6.0:
            return
        include_lines = self._state.selectConnectorsInMarquee
        matched = [
            n for n in hit_test_marquee(self._doc, x1, y1, x2, y2, resolved=self._resolved)
            if include_lines or n.type not in {NodeType.LINE, NodeType.ARROW}
        ]
        matched_c = (
            hit_test_connectors_marquee(self._resolved_connector_geoms(), x1, y1, x2, y2)
            if include_lines
            else []
        )
        self._apply_ordered_marquee_hits(
            [n.id for n in matched],
            add_to_selection,
            [c.id for c in matched_c],
        )

    @Slot("QVariantList", bool)
    def updateLassoSelection(self, raw_points: list, add_to_selection: bool = False) -> None:
        pts: list[tuple[float, float]] = []
        for item in raw_points:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                pts.append((float(item[0]), float(item[1])))
        if len(pts) < 3:
            return
        include_lines = self._state.selectConnectorsInMarquee
        matched = [
            n for n in hit_test_lasso(self._doc, pts, resolved=self._resolved)
            if include_lines or n.type not in {NodeType.LINE, NodeType.ARROW}
        ]
        matched_c = (
            hit_test_connectors_lasso(self._resolved_connector_geoms(), pts)
            if include_lines
            else []
        )
        self._apply_ordered_marquee_hits(
            [n.id for n in matched],
            add_to_selection,
            [c.id for c in matched_c],
        )

    @Slot(float, float, float, float, bool, bool)
    def commitMarqueeSelection(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        add_to_selection: bool = False,
        toggle_on_click: bool = False,
    ) -> None:
        if math.hypot(x2 - x1, y2 - y1) < 6.0:
            if not self.trySelectOrEditAt(x2, y2, toggle_on_click):
                if not add_to_selection and not toggle_on_click:
                    self.clearSelection()
            else:
                self.endOverlayPointer(x2, y2)
            return

        include_lines = self._state.selectConnectorsInMarquee
        matched = [
            n for n in hit_test_marquee(self._doc, x1, y1, x2, y2, resolved=self._resolved)
            if include_lines or n.type not in {NodeType.LINE, NodeType.ARROW}
        ]
        matched_c = (
            hit_test_connectors_marquee(self._resolved_connector_geoms(), x1, y1, x2, y2)
            if include_lines
            else []
        )
        self._apply_ordered_marquee_hits([n.id for n in matched], add_to_selection, [c.id for c in matched_c])

        self._sync_selection_state()
        self.nodesChanged.emit()
        self.connectorsChanged.emit()
        count = len(self._doc.selected_node_ids)
        self._state.set_status_message(
            f"Marquee selected {count} item(s)." if count > 0 else "Marquee selected 0 items."
        )
        self._overlay_manager.ensure_z_order()


    @Slot(str)
    def applyShapeColor(self, color: str) -> None:
        self._overlay_manager.setShapeColor(color)
        ids = list(self._doc.selected_node_ids)
        if not ids and self._doc.selected_node_id:
            ids = [self._doc.selected_node_id]
        if ids:
            before = self._history.snapshot(self._doc)
            for nid in ids:
                if nid in self._doc.nodes:
                    try:
                        apply_operation(self._doc, UpdateStyleOp(node_id=nid, style_updates={"stroke_color": color}))
                    except OperationError:
                        pass
            self._history.record("Change shape color", before, self._history.snapshot(self._doc))
            self._refresh_all()

    @Slot("QVariantList", bool, bool)
    def commitLassoSelection(
        self,
        raw_points: list,
        add_to_selection: bool = False,
        toggle_on_click: bool = False,
    ) -> None:
        pts: list[tuple[float, float]] = []
        for item in raw_points:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                pts.append((float(item[0]), float(item[1])))

        if len(pts) < 3:
            if pts:
                px, py = pts[-1]
                if not self.trySelectOrEditAt(px, py, toggle_on_click):
                    if not add_to_selection and not toggle_on_click:
                        self.clearSelection()
                else:
                    self.endOverlayPointer(px, py)
            return

        include_lines = self._state.selectConnectorsInMarquee
        matched = [
            n for n in hit_test_lasso(self._doc, pts, resolved=self._resolved)
            if include_lines or n.type not in {NodeType.LINE, NodeType.ARROW}
        ]
        matched_c = (
            hit_test_connectors_lasso(self._resolved_connector_geoms(), pts)
            if include_lines
            else []
        )
        self._apply_ordered_marquee_hits([n.id for n in matched], add_to_selection, [c.id for c in matched_c])

        self._sync_selection_state()
        self.nodesChanged.emit()
        self.connectorsChanged.emit()
        count = len(self._doc.selected_node_ids)
        self._state.set_status_message(
            f"Lasso selected {count} item(s)." if count > 0 else "Lasso selected 0 items."
        )
        self._overlay_manager.ensure_z_order()


    def set_overlay_bounds(self, width: float, height: float) -> None:
        if width > 0 and height > 0:
            self._overlay_width = width
            self._overlay_height = height

    def _clone_node_trees(
        self,
        source_ids: list[str],
        dx: float = 0.0,
        dy: float = 0.0,
    ) -> list[SceneNode]:
        """Clone selected nodes (and their descendants) with fresh IDs and optional offset."""
        root_ids: list[str] = []
        id_set = set(source_ids)
        for nid in source_ids:
            n = self._doc.nodes.get(nid)
            if n is not None and (not n.parent_id or n.parent_id not in id_set):
                root_ids.append(nid)

        to_clone: list[str] = []
        stack = list(root_ids)
        while stack:
            cur = stack.pop(0)
            if cur in self._doc.nodes and cur not in to_clone:
                to_clone.append(cur)
                stack.extend(self._doc.nodes[cur].children)

        id_map = {old_id: new_id(self._doc.nodes[old_id].type.value) for old_id in to_clone}
        clones: list[SceneNode] = []
        z_cursor = self._doc.next_z_index()

        for old_id in to_clone:
            orig = self._doc.nodes[old_id]
            data = model_to_dict(orig)
            data["id"] = id_map[old_id]
            data["z_index"] = z_cursor
            z_cursor += 1
            if orig.parent_id and orig.parent_id in id_map:
                data["parent_id"] = id_map[orig.parent_id]
            else:
                data["parent_id"] = None
                data["x"] = orig.x + dx
                data["y"] = orig.y + dy
                if orig.x2 is not None:
                    data["x2"] = orig.x2 + dx
                if orig.y2 is not None:
                    data["y2"] = orig.y2 + dy
                if orig.type == NodeType.FREEHAND and orig.points:
                    data["points"] = [(px + dx, py + dy) for (px, py) in orig.points]
            data["children"] = [id_map[cid] for cid in orig.children if cid in id_map]
            clones.append(model_from_dict(SceneNode, data))
        return clones

    def _find_figma_duplicate_offset(self, root_nodes: list[SceneNode]) -> tuple[float, float]:
        if not root_nodes:
            return 24.0, 24.0

        min_x = min(self._resolved[n.id].x if n.id in self._resolved else n.x for n in root_nodes)
        min_y = min(self._resolved[n.id].y if n.id in self._resolved else n.y for n in root_nodes)
        max_x = max(
            (self._resolved[n.id].x + self._resolved[n.id].width) if n.id in self._resolved else (n.x + n.width)
            for n in root_nodes
        )
        max_y = max(
            (self._resolved[n.id].y + self._resolved[n.id].height) if n.id in self._resolved else (n.y + n.height)
            for n in root_nodes
        )
        group_w = max(24.0, max_x - min_x)
        group_h = max(24.0, max_y - min_y)
        gap = 20.0
        margin = 16.0

        cand_x = max_x + gap
        cand_y = min_y

        # Skip past any existing visible root shapes that overlap the candidate box
        other_boxes = []
        for nid, n in self._doc.nodes.items():
            if not n.parent_id and n.visible:
                b = self._resolved.get(nid)
                ox = b.x if b else n.x
                oy = b.y if b else n.y
                ow = b.width if b else n.width
                oh = b.height if b else n.height
                other_boxes.append((ox, oy, ox + ow, oy + oh))

        for _ in range(len(other_boxes) + 1):
            collided = False
            for ox1, oy1, ox2, oy2 in other_boxes:
                if (
                    cand_x < ox2
                    and cand_x + group_w > ox1
                    and cand_y < oy2
                    and cand_y + group_h > oy1
                ):
                    cand_x = ox2 + gap
                    collided = True
                    break
            if not collided:
                break

        # Keep within screen bounds
        max_allowed_x = max(margin, self._overlay_width - group_w - margin)
        max_allowed_y = max(margin, self._overlay_height - group_h - margin)
        if cand_x > max_allowed_x:
            cand_x = max(margin, min(min_x, max_allowed_x))
            cand_y = min(max_allowed_y, max_y + gap)

        return cand_x - min_x, cand_y - min_y

    @Slot(float, float, result=bool)
    def isSelectedOrHandleAt(self, x: float, y: float) -> bool:
        """Return True if (x, y) hits an already-selected shape, its handles, or a selected connector."""
        if self._doc.selected_connector_id:
            for geom in self._resolved_connector_geoms():
                if geom.id == self._doc.selected_connector_id:
                    if hit_test_connector_endpoint(geom, x, y) is not None or hit_test_connector(geom, x, y):
                        return True

        primary = self._doc.get_node(self._doc.selected_node_id)
        if primary is not None and len(self._doc.selected_node_ids) <= 1:
            b = self._resolved.get(primary.id)
            if hit_test_endpoint_handle(primary, x, y, bounds=b) is not None:
                return True
            if hit_test_rotation_handle(primary, x, y, bounds=b):
                return True
            if hit_test_resize_handle(primary, x, y, bounds=b) is not None:
                return True

        hit = hit_test_document(self._doc, x, y, resolved=self._resolved)
        if hit is not None and hit.id in set(self._doc.selected_node_ids):
            return True
        return False

    @Slot(float, float, result=bool)
    def beginAltDuplicateDrag(self, x: float, y: float) -> bool:
        """Alt+Drag duplicates the hit/selected shape(s) and starts dragging the duplicate."""
        if self._state.activeTool == "passthrough" or self._ism.is_busy:
            return False

        hit = hit_test_document(self._doc, x, y, resolved=self._resolved)
        if hit is None:
            return False

        source_ids = (
            list(self._doc.selected_node_ids)
            if hit.id in set(self._doc.selected_node_ids)
            else [hit.id]
        )
        before = self._history.snapshot(self._doc)
        clones = self._clone_node_trees(source_ids, dx=0.0, dy=0.0)
        if not clones:
            return False

        for c in clones:
            apply_operation(self._doc, CreateNodeOp(node=c))

        clone_root_ids = [c.id for c in clones if not c.parent_id]
        self._doc.set_selection(clone_root_ids or [clones[0].id])
        self._refresh_all()

        if self._ism.begin_gesture(PointerState.MOVING):
            self._tx_label = "Alt+drag duplicate"
            self._tx_before = before
            self._gesture_start_x, self._gesture_start_y = x, y
            self._capture_orig_geoms(self._doc.selected_node_ids)
            self._state.set_status_message("Duplicated selection — drag to position.")
            return True
        return False


    @Slot()
    def cutSelected(self) -> None:
        if not self._doc.selected_node_ids and not self._doc.selected_connector_id:
            return
        if self._doc.selected_node_ids:
            self.copySelected()
        self.deleteSelected()

    @Slot()
    def clearAll(self) -> None:
        self._context.clear()
        if not self._doc.nodes and not self._doc.connectors:
            return
        before = self._history.snapshot(self._doc)
        self._doc.nodes.clear()
        self._doc.connectors.clear()
        self._doc.set_selection([])
        self._doc.set_connector_selection(None)
        self._history.record("Clear all", before, self._history.snapshot(self._doc))
        self._refresh_all()
        self._state.set_status_message("Cleared all shapes and connectors.")

    @Slot()
    def copySelected(self) -> None:
        ids = list(self._doc.selected_node_ids)
        if not ids:
            return
        clones = self._clone_node_trees(ids, dx=0.0, dy=0.0)
        self._clipboard_nodes = [model_to_dict(c) for c in clones]
        self._state.set_status_message(f"Copied {len(ids)} item(s).")

    @Slot()
    def pasteClipboard(self) -> None:
        if not self._clipboard_nodes:
            return
        before = self._history.snapshot(self._doc)
        id_map = {item["id"]: new_id(item["type"]) for item in self._clipboard_nodes}
        z_cursor = self._doc.next_z_index()
        pasted_roots: list[str] = []

        for item in self._clipboard_nodes:
            data = dict(item)
            old_id = data["id"]
            data["id"] = id_map[old_id]
            data["z_index"] = z_cursor
            z_cursor += 1
            if data.get("parent_id") and data["parent_id"] in id_map:
                data["parent_id"] = id_map[data["parent_id"]]
            else:
                data["parent_id"] = None
                data["x"] = float(data.get("x", 0.0)) + 24.0
                data["y"] = float(data.get("y", 0.0)) + 24.0
                if data.get("x2") is not None:
                    data["x2"] = float(data["x2"]) + 24.0
                if data.get("y2") is not None:
                    data["y2"] = float(data["y2"]) + 24.0
                if data.get("type") == "freehand" and data.get("points"):
                    data["points"] = [(px + 24.0, py + 24.0) for (px, py) in data["points"]]
                pasted_roots.append(data["id"])
            data["children"] = [id_map[cid] for cid in data.get("children", []) if cid in id_map]
            apply_operation(self._doc, CreateNodeOp(node=model_from_dict(SceneNode, data)))

        if pasted_roots:
            self._doc.set_selection(pasted_roots)
        self._history.record("Paste", before, self._history.snapshot(self._doc))
        # Shift clipboard slightly so repeated Ctrl+V cascades cleanly
        self._clipboard_nodes = [model_to_dict(self._doc.nodes[nid]) for nid in id_map.values() if nid in self._doc.nodes]
        self._refresh_all()
        self._state.set_status_message(f"Pasted {len(pasted_roots)} item(s).")

    @Slot()
    def duplicateSelected(self) -> None:
        ids = list(self._doc.selected_node_ids)
        if not ids:
            return
        root_nodes = [
            self._doc.nodes[nid]
            for nid in ids
            if nid in self._doc.nodes and (not self._doc.nodes[nid].parent_id or self._doc.nodes[nid].parent_id not in set(ids))
        ]
        dx, dy = self._find_figma_duplicate_offset(root_nodes)
        before = self._history.snapshot(self._doc)
        clones = self._clone_node_trees(ids, dx=dx, dy=dy)
        for c in clones:
            apply_operation(self._doc, CreateNodeOp(node=c))
        dup_roots = [c.id for c in clones if not c.parent_id]
        if dup_roots:
            self._doc.set_selection(dup_roots)
        self._history.record("Duplicate", before, self._history.snapshot(self._doc))
        self._refresh_all()
        self._state.set_status_message(f"Duplicated {len(dup_roots)} item(s).")

    @Slot(bool)
    def connectSelected(self, arrowhead: bool = True) -> None:
        ids = [nid for nid in self._doc.selected_node_ids if nid in self._doc.nodes]
        if len(ids) < 2:
            self._state.set_status_message("Select at least 2 shapes to connect (Ctrl+E / Ctrl+Shift+E).")
            return

        pairs = compute_connector_pairs(ids, self._resolved, self._doc.nodes)
        if not pairs:
            return

        before = self._history.snapshot(self._doc)
        created_ids: list[str] = []
        z_cursor = self._doc.next_z_index()
        kind_label = "arrow" if arrowhead else "line"

        for src_id, dst_id in pairs:
            if src_id == dst_id:
                continue
            conn = Connector(
                id=new_id("conn"),
                source_id=src_id,
                target_id=dst_id,
                connector_style=ConnectorStyle.STRAIGHT,
                arrowhead=arrowhead,
                stroke_color=_pick_color(self._state),
                stroke_width=2.5,
                z_index=z_cursor,
            )
            z_cursor += 1
            apply_operation(self._doc, CreateConnectorOp(connector=conn))
            created_ids.append(conn.id)

        if created_ids:
            self._doc.set_selection([])
            self._doc.set_connector_selections(created_ids)
            self._history.record(f"Connect {len(created_ids)} {kind_label}(s)", before, self._history.snapshot(self._doc))
            self._refresh_all()
            self._state.set_status_message(f"Connected {len(created_ids)} {kind_label}(s).")

    @Slot()
    def arrangeToGrid(self, grid_size: Optional[float] = None) -> None:
        if grid_size is None:
            grid_size = self._state.gridSize
        """Snap root shapes & overlapping/container clusters to the nearest grid as coherent units."""
        roots = [n for n in self._doc.nodes.values() if not n.parent_id and n.visible and not n.locked]
        if not roots:
            return

        boxes: dict[str, tuple[float, float, float, float]] = {}
        for n in roots:
            b = self._resolved.get(n.id)
            bx = b.x if b else n.x
            by = b.y if b else n.y
            bw = b.width if b else n.width
            bh = b.height if b else n.height
            boxes[n.id] = (bx, by, bx + bw, by + bh)

        # Union-Find to treat overlapping root shapes as one unit (containers already own their children)
        parent = {n.id: n.id for n in roots}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: str, b: str) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        root_ids = [n.id for n in roots]
        for i in range(len(root_ids)):
            ax1, ay1, ax2, ay2 = boxes[root_ids[i]]
            for j in range(i + 1, len(root_ids)):
                bx1, by1, bx2, by2 = boxes[root_ids[j]]
                if ax1 <= bx2 and ax2 >= bx1 and ay1 <= by2 and ay2 >= by1:
                    union(root_ids[i], root_ids[j])

        clusters: dict[str, list[SceneNode]] = {}
        for n in roots:
            clusters.setdefault(find(n.id), []).append(n)

        before = self._history.snapshot(self._doc)
        moved = False
        for members in clusters.values():
            c_min_x = min(boxes[m.id][0] for m in members)
            c_min_y = min(boxes[m.id][1] for m in members)
            snapped_x = round(c_min_x / grid_size) * grid_size
            snapped_y = round(c_min_y / grid_size) * grid_size
            dx = snapped_x - c_min_x
            dy = snapped_y - c_min_y
            if abs(dx) > 1e-3 or abs(dy) > 1e-3:
                moved = True
                for m in members:
                    updates: dict[str, Any] = {"x": m.x + dx, "y": m.y + dy}
                    if m.x2 is not None:
                        updates["x2"] = m.x2 + dx
                    if m.y2 is not None:
                        updates["y2"] = m.y2 + dy
                    if m.type == NodeType.FREEHAND and m.points:
                        updates["points"] = [(px + dx, py + dy) for (px, py) in m.points]
                    apply_operation(self._doc, UpdateNodeOp(node_id=m.id, updates=updates))

        if moved:
            self._history.record("Arrange to grid", before, self._history.snapshot(self._doc))
            self._refresh_all()
            self._state.set_status_message("Arranged shapes to nearest grid (overlapping & container groups preserved).")
        else:
            self._state.set_status_message("Shapes are already aligned to the grid.")

    @Slot()
    def clearSelection(self) -> None:
        self._ism.cancel_gesture()
        if self._doc.selected_node_ids or self._doc.selected_node_id is not None or self._doc.selected_connector_id:
            self._doc.set_selection([])
            self._doc.set_connector_selection(None)
            self._sync_selection_state()
            self.nodesChanged.emit()
            self.connectorsChanged.emit()
            self._state.set_status_message("Selection cleared.")

    @Slot()
    def handleEscape(self) -> None:
        self.clearSelection()
        self._overlay_manager.selectTool("passthrough")

    @Slot()
    def deleteSelected(self) -> None:
        node_ids = list(self._doc.selected_node_ids)
        if not node_ids and self._doc.selected_node_id:
            node_ids = [self._doc.selected_node_id]
        conn_ids = list(self._doc.selected_connector_ids)
        if not conn_ids and self._doc.selected_connector_id:
            conn_ids = [self._doc.selected_connector_id]
        if not node_ids and not conn_ids:
            return
        for nid in node_ids:
            self._anim_manager.cancel_target(nid)
        for cid in conn_ids:
            self._anim_manager.cancel_target(cid)

        before = self._history.snapshot(self._doc)
        deleted_count = 0
        for cid in conn_ids:
            if cid in self._doc.connectors:
                try:
                    apply_operation(self._doc, DeleteConnectorOp(connector_id=cid))
                    deleted_count += 1
                except OperationError as exc:
                    logger.warning("Could not delete connector %s: %s", cid, exc)
        for nid in node_ids:
            if nid in self._doc.nodes:
                try:
                    apply_operation(self._doc, DeleteNodeOp(node_id=nid))
                    deleted_count += 1
                except OperationError as exc:
                    logger.warning("Could not delete %s: %s", nid, exc)

        if deleted_count > 0:
            self._doc.set_selection([])
            self._doc.set_connector_selection(None)
            after = self._history.snapshot(self._doc)
            self._history.record(f"Delete {deleted_count} item(s)", before, after)
            self._refresh_all()
            self._state.set_status_message(f"Deleted {deleted_count} item(s).")

    @Slot(str)
    def submitComposerText(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return

        batch = self._interpreter.interpret(cleaned, self._context.summary(self._doc))
        res = self._executor.execute_batch(
            batch=batch,
            doc=self._doc,
            history=self._history,
            context=self._context,
            overlay_width=self._overlay_width,
            overlay_height=self._overlay_height,
            default_color=_pick_color(self._state),
        )
        if res.doc is not None:
            self._doc = res.doc

        if res.tool_switch:
            self._state.clear_clarification()
            ts = res.tool_switch
            if ts == "clear_all":
                self.cancelAnimations()
                self.clearAll()
            elif ts == "clear":
                self.clearSelection()
            elif ts == "undo":
                self.undo()
            elif ts == "redo":
                self.redo()
            elif ts == "sound_on":
                self.setSoundEnabled(True)
            elif ts == "sound_off":
                self.setSoundEnabled(False)
            elif ts == "animations_on":
                self.setAnimationsEnabled(True)
            elif ts == "animations_off":
                self.setAnimationsEnabled(False)
            elif ts == "skip_animation":
                self.skipAnimations()
            elif ts == "cancel_animation":
                self.cancelAnimations()
            elif ts in {"hide", "show", "toggle"}:
                self._overlay_manager.toggleOverlayVisibility()
            else:
                self._overlay_manager.selectTool(ts)
            return

        if res.needs_clarification:
            self._state.set_clarification(res.clarification_prompt, res.clarification_options)
            self._state.set_status_message(res.clarification_prompt)
            return

        self._state.clear_clarification()
        if res.success:
            self._refresh_all()
            if self._state.animationsEnabled and (res.created_node_ids or res.created_connector_ids):
                seq = self._anim_manager.build_sequence_for_creation(
                    res.created_node_ids,
                    res.created_connector_ids,
                    self._doc,
                )
                if seq.steps:
                    self._anim_manager.enqueue_sequence(seq)
                    initial_frames = [
                        self._anim_manager.get_frame_state(tid)
                        for tid in (res.created_node_ids + res.created_connector_ids)
                    ]
                    self._emit_animation_frames([f for f in initial_frames if f is not None])
                    self._start_animation_loop()
                else:
                    self._sound_fx.trigger("command_ok")
            else:
                self._sound_fx.trigger("command_ok")
            self._state.set_status_message(res.message)
            self._overlay_manager.ensure_z_order()
        else:
            self._sound_fx.trigger("error")
            self._state.set_status_message(res.message)

    @Slot(str)
    def resolveClarification(self, option: str) -> None:
        m = re.search(r"\(([^)]+)\)\s*$", option.strip())
        nid = m.group(1) if m else option.strip()
        if nid in self._doc.nodes:
            self._doc.set_selection([nid])
            self._context.record_referenced([nid])
            self._sync_selection_state()
            self.nodesChanged.emit()
        pending = self._context.pending_command_text
        self._context.pending_command_text = None
        self._state.clear_clarification()
        if pending:
            self.submitComposerText(pending)

    @Slot()
    def dismissClarification(self) -> None:
        self._context.pending_command_text = None
        self._state.clear_clarification()
        self._state.set_status_message("Clarification dismissed.")

    def _current_project_file(self) -> ProjectFile:
        return ProjectFile(
            metadata=self._project_meta,
            settings=ProjectDocumentSettings(
                background_enabled=self._state.backgroundEnabled,
                background_color=self._state.backgroundColor,
                background_opacity=self._state.backgroundOpacity,
            ),
            scene=self._doc,
        )

    @property
    def is_dirty(self) -> bool:
        return compute_scene_content_hash(self._doc) != self._clean_hash

    def _sync_project_state(self) -> None:
        title = self._project_meta.title or (self._project_path.stem if self._project_path else "Untitled Project")
        path_str = str(self._project_path) if self._project_path else ""
        self._state.set_project_state(
            title=title,
            path=path_str,
            is_dirty=self.is_dirty,
            recent=self._persistence.get_recent_projects(),
        )

    def _on_autosave_tick(self) -> None:
        if self.is_dirty:
            self._autosave.enqueue_autosave(
                self._current_project_file(),
                self._project_path,
                is_dirty=True,
            )

    def _reset_transient_ui_state(self) -> None:
        self.cancelAnimations()
        self._ism.cancel_gesture()
        self._context.pending_command_text = None
        self._state.clear_clarification()
        self._state.set_unsaved_prompt("", "")

    def _apply_loaded_project(self, project: ProjectFile, path: Optional[Path]) -> None:
        self._reset_transient_ui_state()
        self._doc = project.scene
        self._history.clear()
        self._context.clear()
        self._close_sm.reset()
        self._project_path = path
        self._project_meta = project.metadata
        self._state.set_background_enabled(project.settings.background_enabled)
        self._state.set_background_color(project.settings.background_color)
        self._state.set_background_opacity(project.settings.background_opacity)
        self._clean_hash = compute_scene_content_hash(self._doc)
        self._refresh_all()
        self._overlay_manager.ensure_z_order()

    @Slot()
    def newProject(self) -> None:
        if self.is_dirty:
            self._state.set_unsaved_prompt(
                f"Save changes to '{self._project_meta.title}' before creating a new project?",
                "new",
            )
            return
        proj = self._persistence.new_project()
        self._apply_loaded_project(proj, None)
        self._state.set_status_message("Created new project.")

    @Slot()
    def openProjectDialog(self) -> None:
        try:
            from PySide6.QtWidgets import QFileDialog
        except ImportError:
            self._state.set_status_message("File dialog is unavailable in this environment.")
            return
        self._overlay_manager.temporarily_lower_for_dialog(True)
        try:
            chosen, _ = QFileDialog.getOpenFileName(
                None,
                "Open Project",
                str(self._project_path.parent) if self._project_path else str(Path.home()),
                "Overlay Project (*.doda.json *.json);;All Files (*)",
            )
        finally:
            self._overlay_manager.temporarily_lower_for_dialog(False)
        if chosen:
            self.openProject(chosen)

    @Slot(str)
    def openProject(self, path_str: str) -> None:
        if not path_str:
            return
        if self.is_dirty:
            self._state.set_unsaved_prompt(
                f"Save changes to '{self._project_meta.title}' before opening '{Path(path_str).name}'?",
                f"open:{path_str}",
            )
            return
        self._perform_open_project(path_str)

    def _perform_open_project(self, path_str: str) -> bool:
        target = Path(path_str)
        try:
            project = self._persistence.load_project(target)
        except PersistenceError as exc:
            self._state.set_status_message(f"Open failed: {exc}")
            return False
        self._apply_loaded_project(project, target)
        self._autosave.clear_recovery(target)
        self._state.set_status_message(f"Opened '{target.name}'.")
        return True

    @Slot(result=bool)
    def saveProject(self) -> bool:
        if self._project_path is None:
            return self.saveProjectAsDialog()
        return self.saveProjectTo(str(self._project_path))

    @Slot(result=bool)
    def saveProjectAsDialog(self) -> bool:
        try:
            from PySide6.QtWidgets import QFileDialog
        except ImportError:
            self._state.set_status_message("File dialog is unavailable in this environment.")
            return False
        default_dir = str(self._project_path.parent) if self._project_path else str(Path.home())
        self._overlay_manager.temporarily_lower_for_dialog(True)
        try:
            chosen, _ = QFileDialog.getSaveFileName(
                None,
                "Save Project As",
                str(Path(default_dir) / f"{self._project_meta.title or 'project'}.doda.json"),
                "Overlay Project (*.doda.json *.json);;All Files (*)",
            )
        finally:
            self._overlay_manager.temporarily_lower_for_dialog(False)
        if not chosen:
            return False
        return self.saveProjectTo(chosen)

    @Slot(str, result=bool)
    def saveProjectTo(self, path_str: str) -> bool:
        target = Path(path_str)
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".doda.json")
        try:
            saved = self._persistence.save_project(self._current_project_file(), target)
        except PersistenceError as exc:
            self._state.set_status_message(f"Save failed: {exc}")
            return False
        self._project_path = target
        self._project_meta = saved.metadata
        self._clean_hash = compute_scene_content_hash(self._doc)
        self._autosave.clear_recovery(target)
        self._sync_project_state()
        self._state.set_status_message(f"Saved '{target.name}'.")
        return True

    @Slot()
    def checkForRecovery(self) -> None:
        info = self._autosave.find_pending_recovery()
        if info is None:
            self._state.set_recovery_prompt("")
            return
        self._pending_recovery = info
        when = info.saved_at[:19].replace("T", " ") if info.saved_at else "previous session"
        newer_note = " (newer than saved file)" if info.is_newer_than_primary else ""
        self._state.set_recovery_prompt(
            f"Recover unsaved snapshot for '{info.title}' from {when}{newer_note}?"
        )

    @Slot()
    def acceptRecovery(self) -> None:
        info = self._pending_recovery
        self._pending_recovery = None
        self._state.set_recovery_prompt("")
        if info is None:
            return
        try:
            proj = self._autosave.load_recovery_project(info.recovery_path)
            self._apply_loaded_project(proj, info.primary_path)
            # Mark recovered snapshot as dirty so user remembers to save to primary file
            self._clean_hash = ""
            self._sync_project_state()
            self._state.set_status_message(f"Recovered '{proj.metadata.title}'. Save to persist changes.")
        except PersistenceError as exc:
            self._state.set_status_message(f"Recovery failed: {exc}")

    @Slot()
    def discardRecovery(self) -> None:
        info = self._pending_recovery
        self._pending_recovery = None
        self._state.set_recovery_prompt("")
        self._autosave.clear_recovery(info.primary_path if info else None)
        self._state.set_status_message("Discarded recovery snapshot.")

    @Slot(result=bool)
    def canCloseNow(self) -> bool:
        return self._close_sm.close_approved

    @Slot(str)
    def resolveUnsavedChanges(self, choice: str) -> None:
        pending = self._state.unsavedPendingAction
        self._state.set_unsaved_prompt("", "")

        if pending == "quit":
            decision = self._close_sm.resolve(choice, self.saveProject)
            if decision == CloseDecision.CLOSE_NOW:
                self._force_quit()
            return

        if choice == "cancel":
            return
        if choice == "save":
            if not self.saveProject():
                return
        if pending == "new":
            proj = self._persistence.new_project()
            self._apply_loaded_project(proj, None)
            self._state.set_status_message("Created new project.")
        elif pending.startswith("open:"):
            self._perform_open_project(pending[5:])

    @Slot()
    def requestQuit(self) -> None:
        decision = self._close_sm.request_close(self.is_dirty)
        if decision == CloseDecision.CLOSE_NOW:
            self._force_quit()
        elif decision == CloseDecision.PROMPT_USER:
            self._state.set_unsaved_prompt(
                f"Save changes to '{self._project_meta.title}' before closing?",
                "quit",
            )

    def _force_quit(self) -> None:
        logger.info("Quit requested from composer")
        self.shutdownServices()
        QGuiApplication.quit()

    def shutdownServices(self) -> None:
        self._autosave_timer.stop()
        self.cancelAnimations()
        if self._close_sm.should_clear_recovery_on_exit(self.is_dirty):
            self._autosave.clear_recovery(self._project_path)
        self._autosave.shutdown()
        self._sound_fx.shutdown()

    @Slot()
    def quitApp(self) -> None:
        self.requestQuit()

