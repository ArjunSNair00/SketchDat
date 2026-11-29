from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Property, QObject, Signal

from src.scene.interaction import CONNECTOR_TOOLS, SHAPE_TOOLS


class AppState(QObject):
    """Centralized observable application and interaction state for QML and Python."""

    interactionModeChanged = Signal()
    activeToolChanged = Signal()
    lassoSelectModeChanged = Signal()
    selectConnectorsInMarqueeChanged = Signal()
    overlayVisibleChanged = Signal()
    backgroundChanged = Signal()
    shapeStyleChanged = Signal()
    selectionChanged = Signal()
    historyChanged = Signal()
    statusMessageChanged = Signal()
    graphicsBackendChanged = Signal()
    perfSummaryChanged = Signal()
    monitorSummaryChanged = Signal()
    clarificationChanged = Signal()
    animationStateChanged = Signal()
    soundSettingsChanged = Signal()
    projectStateChanged = Signal()
    recoveryStateChanged = Signal()
    unsavedPromptChanged = Signal()
    preferencesChanged = Signal()

    def __init__(self, default_mode: str = "passthrough", parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._interaction_mode = default_mode
        self._active_tool = default_mode
        self._lasso_select_mode = False
        self._select_connectors_in_marquee = False
        self._overlay_visible = True
        self._background_enabled = False
        self._background_color = "#1E293B"
        self._background_opacity = 0.90
        self._shape_color = "#38BDF8"
        self._randomize_shape_color = True
        self._selected_node_id = ""
        self._selected_connector_id = ""
        self._selected_node_label = "None"
        self._selected_count = 0
        self._can_undo = False
        self._can_redo = False
        if default_mode == "passthrough":
            self._status_message = (
                "Pass-through active: clicks go to desktop apps; use Select or Draw in composer."
            )
        else:
            self._status_message = (
                "Selection mode: click/drag shapes, Ctrl+click multi-select, Ctrl+drag marquee."
            )
        self._graphics_backend = "Detecting..."
        self._perf_summary = "0.0 FPS · 0.0 ms"
        self._monitor_summary = "1 display"
        self._clarification_prompt = ""
        self._clarification_options: list[str] = []
        self._animations_enabled = True
        self._active_animation_count = 0
        self._sound_enabled = True
        self._sound_volume = 0.45
        self._project_title = "Untitled Project"
        self._project_path = ""
        self._is_dirty = False
        self._recent_projects: list[str] = []
        self._recovery_prompt = ""
        self._unsaved_prompt = ""
        self._unsaved_pending_action = ""
        self._default_fill_color = "transparent"
        self._default_stroke_width = 3.0
        self._grid_size = 40.0
        self._animation_speed = 1.0
        self._autosave_interval_sec = 15.0
        self._startup_mode = default_mode
        self._show_diagnostics = False

    @Property(str, notify=interactionModeChanged)
    def interactionMode(self) -> str:
        return self._interaction_mode

    @Property(bool, notify=interactionModeChanged)
    def isPassThrough(self) -> bool:
        return self._interaction_mode == "passthrough"

    @Property(bool, notify=interactionModeChanged)
    def isFreehand(self) -> bool:
        return self._interaction_mode == "freehand"

    @Property(bool, notify=activeToolChanged)
    def isSelectMode(self) -> bool:
        return self._active_tool == "select" and self._interaction_mode != "passthrough"

    @Property(str, notify=activeToolChanged)
    def activeTool(self) -> str:
        return self._active_tool

    @Property(bool, notify=activeToolChanged)
    def isShapeTool(self) -> bool:
        return self._active_tool in SHAPE_TOOLS

    @Property(bool, notify=activeToolChanged)
    def isConnectorTool(self) -> bool:
        return self._active_tool in CONNECTOR_TOOLS

    @Property(bool, notify=lassoSelectModeChanged)
    def lassoSelectMode(self) -> bool:
        return self._lasso_select_mode

    @Property(bool, notify=selectConnectorsInMarqueeChanged)
    def selectConnectorsInMarquee(self) -> bool:
        return self._select_connectors_in_marquee

    @Property(bool, notify=overlayVisibleChanged)
    def overlayVisible(self) -> bool:
        return self._overlay_visible

    @Property(bool, notify=backgroundChanged)
    def backgroundEnabled(self) -> bool:
        return self._background_enabled

    @Property(str, notify=backgroundChanged)
    def backgroundColor(self) -> str:
        return self._background_color

    @Property(float, notify=backgroundChanged)
    def backgroundOpacity(self) -> float:
        return self._background_opacity

    @Property(str, notify=shapeStyleChanged)
    def shapeColor(self) -> str:
        return self._shape_color

    @Property(bool, notify=shapeStyleChanged)
    def randomizeShapeColor(self) -> bool:
        return self._randomize_shape_color

    @Property(str, notify=selectionChanged)
    def selectedNodeId(self) -> str:
        return self._selected_node_id

    @Property(str, notify=selectionChanged)
    def selectedConnectorId(self) -> str:
        return self._selected_connector_id

    @Property(bool, notify=selectionChanged)
    def hasSelection(self) -> bool:
        return self._selected_count > 0 or self._selected_connector_id != ""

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

    @Property(str, notify=clarificationChanged)
    def clarificationPrompt(self) -> str:
        return self._clarification_prompt

    @Property("QVariantList", notify=clarificationChanged)
    def clarificationOptions(self) -> list[str]:
        return list(self._clarification_options)

    @Property(bool, notify=animationStateChanged)
    def animationsEnabled(self) -> bool:
        return self._animations_enabled

    @Property(int, notify=animationStateChanged)
    def activeAnimationCount(self) -> int:
        return self._active_animation_count

    @Property(bool, notify=animationStateChanged)
    def isAnimating(self) -> bool:
        return self._active_animation_count > 0

    @Property(bool, notify=soundSettingsChanged)
    def soundEnabled(self) -> bool:
        return self._sound_enabled

    @Property(float, notify=soundSettingsChanged)
    def soundVolume(self) -> float:
        return self._sound_volume

    @Property(str, notify=projectStateChanged)
    def projectTitle(self) -> str:
        return self._project_title

    @Property(str, notify=projectStateChanged)
    def projectPath(self) -> str:
        return self._project_path

    @Property(bool, notify=projectStateChanged)
    def isDirty(self) -> bool:
        return self._is_dirty

    @Property("QVariantList", notify=projectStateChanged)
    def recentProjects(self) -> list[str]:
        return list(self._recent_projects)

    @Property(str, notify=recoveryStateChanged)
    def recoveryPrompt(self) -> str:
        return self._recovery_prompt

    @Property(bool, notify=recoveryStateChanged)
    def recoveryAvailable(self) -> bool:
        return self._recovery_prompt != ""

    @Property(str, notify=unsavedPromptChanged)
    def unsavedPrompt(self) -> str:
        return self._unsaved_prompt

    @Property(str, notify=unsavedPromptChanged)
    def unsavedPendingAction(self) -> str:
        return self._unsaved_pending_action

    @Property(str, notify=preferencesChanged)
    def defaultFillColor(self) -> str:
        return self._default_fill_color

    @Property(float, notify=preferencesChanged)
    def defaultStrokeWidth(self) -> float:
        return self._default_stroke_width

    @Property(float, notify=preferencesChanged)
    def gridSize(self) -> float:
        return self._grid_size

    @Property(float, notify=preferencesChanged)
    def animationSpeed(self) -> float:
        return self._animation_speed

    @Property(float, notify=preferencesChanged)
    def autosaveIntervalSec(self) -> float:
        return self._autosave_interval_sec

    @Property(str, notify=preferencesChanged)
    def startupMode(self) -> str:
        return self._startup_mode

    @Property(bool, notify=preferencesChanged)
    def showDiagnostics(self) -> bool:
        return self._show_diagnostics

    def set_interaction_mode(self, mode: str) -> None:
        if mode != self._interaction_mode:
            self._interaction_mode = mode
            self.interactionModeChanged.emit()

    def set_active_tool(self, tool: str) -> None:
        if tool != self._active_tool:
            self._active_tool = tool
            self.activeToolChanged.emit()

    def set_lasso_select_mode(self, enabled: bool) -> None:
        if enabled != self._lasso_select_mode:
            self._lasso_select_mode = enabled
            self.lassoSelectModeChanged.emit()

    def set_select_connectors_in_marquee(self, enabled: bool) -> None:
        if enabled != self._select_connectors_in_marquee:
            self._select_connectors_in_marquee = enabled
            self.selectConnectorsInMarqueeChanged.emit()

    def set_overlay_visible(self, visible: bool) -> None:
        if visible != self._overlay_visible:
            self._overlay_visible = visible
            self.overlayVisibleChanged.emit()

    def set_background_enabled(self, enabled: bool) -> None:
        if enabled != self._background_enabled:
            self._background_enabled = enabled
            self.backgroundChanged.emit()

    def set_background_color(self, color: str) -> None:
        if color and color != self._background_color:
            self._background_color = color
            self.backgroundChanged.emit()

    def set_background_opacity(self, opacity: float) -> None:
        clamped = max(0.05, min(1.0, float(opacity)))
        if abs(clamped - self._background_opacity) > 1e-4:
            self._background_opacity = clamped
            self.backgroundChanged.emit()

    def set_shape_color(self, color: str) -> None:
        if color and color != self._shape_color:
            self._shape_color = color
            self.shapeStyleChanged.emit()

    def set_randomize_shape_color(self, enabled: bool) -> None:
        if enabled != self._randomize_shape_color:
            self._randomize_shape_color = enabled
            self.shapeStyleChanged.emit()

    def set_selection(
        self,
        node_id: str,
        label: str,
        count: int = 0,
        connector_id: str = "",
    ) -> None:
        if (
            node_id != self._selected_node_id
            or label != self._selected_node_label
            or count != self._selected_count
            or connector_id != self._selected_connector_id
        ):
            self._selected_node_id = node_id
            self._selected_connector_id = connector_id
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

    def set_clarification(self, prompt: str, options: list[str]) -> None:
        self._clarification_prompt = prompt
        self._clarification_options = list(options)
        self.clarificationChanged.emit()

    def clear_clarification(self) -> None:
        if self._clarification_prompt or self._clarification_options:
            self._clarification_prompt = ""
            self._clarification_options = []
            self.clarificationChanged.emit()

    def set_animations_enabled(self, enabled: bool) -> None:
        if bool(enabled) != self._animations_enabled:
            self._animations_enabled = bool(enabled)
            self.animationStateChanged.emit()

    def set_active_animation_count(self, count: int) -> None:
        c = max(0, int(count))
        if c != self._active_animation_count:
            self._active_animation_count = c
            self.animationStateChanged.emit()

    def set_sound_enabled(self, enabled: bool) -> None:
        if bool(enabled) != self._sound_enabled:
            self._sound_enabled = bool(enabled)
            self.soundSettingsChanged.emit()

    def set_sound_volume(self, volume: float) -> None:
        v = max(0.0, min(1.0, float(volume)))
        if abs(v - self._sound_volume) > 1e-4:
            self._sound_volume = v
            self.soundSettingsChanged.emit()

    def set_project_state(self, title: str, path: str, is_dirty: bool, recent: list[str]) -> None:
        if (
            title != self._project_title
            or path != self._project_path
            or bool(is_dirty) != self._is_dirty
            or list(recent) != self._recent_projects
        ):
            self._project_title = title
            self._project_path = path
            self._is_dirty = bool(is_dirty)
            self._recent_projects = list(recent)
            self.projectStateChanged.emit()

    def set_recovery_prompt(self, prompt: str) -> None:
        if prompt != self._recovery_prompt:
            self._recovery_prompt = prompt
            self.recoveryStateChanged.emit()

    def set_unsaved_prompt(self, prompt: str, pending_action: str = "") -> None:
        if prompt != self._unsaved_prompt or pending_action != self._unsaved_pending_action:
            self._unsaved_prompt = prompt
            self._unsaved_pending_action = pending_action
            self.unsavedPromptChanged.emit()

    def set_preferences(
        self,
        default_fill_color: str,
        default_stroke_width: float,
        grid_size: float,
        animation_speed: float,
        autosave_interval_sec: float,
        startup_mode: str,
        show_diagnostics: bool,
    ) -> None:
        self._default_fill_color = default_fill_color
        self._default_stroke_width = float(default_stroke_width)
        self._grid_size = float(grid_size)
        self._animation_speed = float(animation_speed)
        self._autosave_interval_sec = float(autosave_interval_sec)
        self._startup_mode = startup_mode
        self._show_diagnostics = bool(show_diagnostics)
        self.preferencesChanged.emit()
