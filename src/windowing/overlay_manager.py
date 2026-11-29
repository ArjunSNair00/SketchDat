from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QObject, Slot
from PySide6.QtGui import QWindow

from src.core.logging import get_logger
from src.core.state import AppState
from src.platform.win32_window import (
    set_overlay_no_activate,
    set_window_click_through,
    stack_overlay_below_composer,
)
from src.scene.interaction import SHAPE_TOOLS

logger = get_logger("overlay_manager")


class OverlayManager(QObject):
    """Manages overlay visibility, click-through flags, z-order stacking, and tool/mode state."""

    def __init__(self, state: AppState, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._state = state
        self._overlay_window: Optional[QWindow] = None
        self._composer_window: Optional[QWindow] = None

    def bind_windows(self, overlay_window: QWindow, composer_window: QWindow) -> None:
        self._overlay_window = overlay_window
        self._composer_window = composer_window
        set_overlay_no_activate(self._overlay_window)
        self.apply_window_state()
        logger.info("OverlayManager bound overlay and composer windows")

    def apply_window_state(self) -> None:
        if self._overlay_window is not None:
            visible = self._state.overlayVisible
            if self._overlay_window.isVisible() != visible:
                self._overlay_window.setVisible(visible)
            set_window_click_through(self._overlay_window, self._state.isPassThrough)
        self.ensure_z_order()

    def ensure_z_order(self) -> None:
        stack_overlay_below_composer(self._overlay_window, self._composer_window)

    @Slot(bool)
    def setOverlayVisible(self, visible: bool) -> None:
        if visible == self._state.overlayVisible:
            return
        self._state.set_overlay_visible(visible)
        self.apply_window_state()
        self._state.set_status_message(
            "Overlay shown." if visible else "Overlay hidden (composer remains active)."
        )
        logger.info("Overlay visibility set to %s", visible)

    @Slot()
    def toggleOverlayVisibility(self) -> None:
        self.setOverlayVisible(not self._state.overlayVisible)

    @Slot(str)
    def selectTool(self, tool_name: str) -> None:
        normalized = tool_name.strip().lower()
        if normalized in {"select", "freehand", "passthrough"}:
            self._state.set_active_tool(normalized)
            self.setInteractionMode(normalized)
            return

        if normalized in SHAPE_TOOLS:
            self._state.set_active_tool(normalized)
            if self._state.isPassThrough:
                self._state.set_interaction_mode("select")
                self.apply_window_state()
            elif self._state.interactionMode != "select":
                self._state.set_interaction_mode("select")
                self.apply_window_state()
            self._state.set_status_message(
                f"{normalized.capitalize()} tool: click or drag on the overlay to place."
            )
            logger.info("Toolbar shape tool selected: %s", normalized)
            return

        logger.warning("Unknown tool requested: %s", tool_name)

    @Slot(str)
    def setInteractionMode(self, mode: str) -> None:
        if mode not in {"select", "freehand", "passthrough"}:
            mode = "select"

        self._state.set_interaction_mode(mode)
        self.apply_window_state()
        logger.info("Interaction mode set to '%s'", mode)

        if mode == "passthrough":
            self._state.set_status_message(
                "Pass-through active: clicks go to desktop apps; composer stays interactive."
            )
        elif mode == "freehand":
            self._state.set_status_message(
                "Freehand mode: drag anywhere on the overlay to draw a smooth stroke."
            )
        else:
            self._state.set_status_message(
                "Selection mode: click/drag shapes to move, Shift+click for multi-select."
            )
