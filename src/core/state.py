from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Property, QObject, Signal

from src.scene.interaction import SHAPE_TOOLS


class AppState(QObject):
    """Centralized observable application and interaction state for QML and Python."""

    interactionModeChanged = Signal()
    activeToolChanged = Signal()
    overlayVisibleChanged = Signal()
    selectionChanged = Signal()
    historyChanged = Signal()
    statusMessageChanged = Signal()
    graphicsBackendChanged = Signal()
    perfSummaryChanged = Signal()
    monitorSummaryChanged = Signal()

    def __init__(self, default_mode: str = "select", parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._interaction_mode = default_mode
        self._active_tool = default_mode
        self._overlay_visible = True
        self._selected_node_id = ""
        self._selected_node_label = "None"
        self._selected_count = 0
        self._can_undo = False
        self._can_redo = False
        self._status_message = (
            "Selection mode: click/drag shapes to move, Shift+click for multi-select."
        )
        self._graphics_backend = "Detecting..."
        self._perf_summary = "0.0 FPS · 0.0 ms"
        self._monitor_summary = "1 display"

    @Property(str, notify=interactionModeChanged)
    def interactionMode(self) -> str:
        return self._interaction_mode

    @Property(bool, notify=interactionModeChanged)
    def isPassThrough(self) -> bool:
        return self._interaction_mode == "passthrough"

    @Property(bool, notify=interactionModeChanged)
    def isFreehand(self) -> bool:
        return self._interaction_mode == "freehand"

    @Property(bool, notify=interactionModeChanged)
    def isSelectMode(self) -> bool:
        return self._interaction_mode == "select"

    @Property(str, notify=activeToolChanged)
    def activeTool(self) -> str:
        return self._active_tool

    @Property(bool, notify=activeToolChanged)
    def isShapeTool(self) -> bool:
        return self._active_tool in SHAPE_TOOLS

    @Property(bool, notify=overlayVisibleChanged)
    def overlayVisible(self) -> bool:
        return self._overlay_visible

    @Property(str, notify=selectionChanged)
    def selectedNodeId(self) -> str:
        return self._selected_node_id

    @Property(str, notify=selectionChanged)
    def selectedNodeLabel(self) -> str:
        return self._selected_node_label

    @Property(int, notify=selectionChanged)
    def selectedCount(self) -> int:
        return self._selected_count

    @Property(bool, notify=historyChanged)
    def canUndo(self) -> bool:
        return self._can_undo

    @Property(bool, notify=historyChanged)
    def canRedo(self) -> bool:
        return self._can_redo

    @Property(str, notify=statusMessageChanged)
    def statusMessage(self) -> str:
        return self._status_message

    @Property(str, notify=graphicsBackendChanged)
    def graphicsBackend(self) -> str:
        return self._graphics_backend

    @Property(str, notify=perfSummaryChanged)
    def perfSummary(self) -> str:
        return self._perf_summary

    @Property(str, notify=monitorSummaryChanged)
    def monitorSummary(self) -> str:
        return self._monitor_summary

    def set_interaction_mode(self, mode: str) -> None:
        if mode != self._interaction_mode:
            self._interaction_mode = mode
            self.interactionModeChanged.emit()

    def set_active_tool(self, tool: str) -> None:
        if tool != self._active_tool:
            self._active_tool = tool
            self.activeToolChanged.emit()

    def set_overlay_visible(self, visible: bool) -> None:
        if visible != self._overlay_visible:
            self._overlay_visible = visible
            self.overlayVisibleChanged.emit()

    def set_selection(self, node_id: str, label: str, count: int = 0) -> None:
        if (
            node_id != self._selected_node_id
            or label != self._selected_node_label
            or count != self._selected_count
        ):
            self._selected_node_id = node_id
            self._selected_node_label = label
            self._selected_count = count
            self.selectionChanged.emit()

    def set_history_flags(self, can_undo: bool, can_redo: bool) -> None:
        if can_undo != self._can_undo or can_redo != self._can_redo:
            self._can_undo = can_undo
            self._can_redo = can_redo
            self.historyChanged.emit()

    def set_status_message(self, message: str) -> None:
        if message != self._status_message:
            self._status_message = message
            self.statusMessageChanged.emit()

    def set_graphics_backend(self, backend: str) -> None:
        if backend and backend != self._graphics_backend:
            self._graphics_backend = backend
            self.graphicsBackendChanged.emit()

    def set_perf_summary(self, summary: str) -> None:
        if summary != self._perf_summary:
            self._perf_summary = summary
            self.perfSummaryChanged.emit()

    def set_monitor_summary(self, summary: str) -> None:
        if summary != self._monitor_summary:
            self._monitor_summary = summary
            self.monitorSummaryChanged.emit()
