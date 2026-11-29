from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QGuiApplication, QScreen, QWindow

from src.core.config import AppConfig
from src.core.logging import get_logger
from src.core.state import AppState

logger = get_logger("display_manager")


class DisplayManager(QObject):
    """Detects displays, computes virtual-desktop & composer geometry, and handles hotplug."""

    layoutUpdated = Signal(QRect, QRect)

    def __init__(
        self,
        app: QGuiApplication,
        config: AppConfig,
        state: AppState,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._app = app
        self._config = config
        self._state = state
        self._overlay_window: Optional[QWindow] = None
        self._composer_window: Optional[QWindow] = None

    def compute_virtual_geometry(self) -> QRect:
        screens = self._app.screens()
        if not screens:
            return QRect(0, 0, 1920, 1080)
        combined = QRect(screens[0].geometry())
        for screen in screens[1:]:
            combined = combined.united(screen.geometry())
        return combined

    def compute_composer_geometry(self, composer_height: int) -> QRect:
        avail_geom = self._app.primaryScreen().availableGeometry()
        comp_w = min(
            self._config.composer_max_width,
            max(self._config.composer_min_width, avail_geom.width() - 32),
        )
        comp_h = composer_height or self._config.composer_height
        comp_x = avail_geom.x() + (avail_geom.width() - comp_w) // 2
        comp_y = avail_geom.y() + avail_geom.height() - comp_h - self._config.composer_bottom_margin
        return QRect(comp_x, comp_y, comp_w, comp_h)

    def primary_offset_in_virtual(self) -> tuple[float, float, float, float]:
        primary_geom = self._app.primaryScreen().geometry()
        virtual_geom = self.compute_virtual_geometry()
        return (
            float(primary_geom.width()),
            float(primary_geom.height()),
            float(primary_geom.x() - virtual_geom.x()),
            float(primary_geom.y() - virtual_geom.y()),
        )

    def bind_windows(self, overlay_window: QWindow, composer_window: QWindow) -> None:
        self._overlay_window = overlay_window
        self._composer_window = composer_window

        self._app.screenAdded.connect(self._on_screens_changed)
        self._app.screenRemoved.connect(self._on_screens_changed)
        primary = self._app.primaryScreen()
        if primary is not None:
            primary.virtualGeometryChanged.connect(self._on_geometry_changed)

        self.sync_layout()

    def _on_screens_changed(self, _screen: QScreen) -> None:
        logger.info("Display configuration changed (screen count=%d)", len(self._app.screens()))
        self.sync_layout()

    def _on_geometry_changed(self, _rect: QRect) -> None:
        logger.info("Primary virtual geometry changed")
        self.sync_layout()

    def sync_layout(self) -> None:
        v_geom = self.compute_virtual_geometry()
        comp_h = (
            self._composer_window.height()
            if self._composer_window is not None and self._composer_window.height() > 0
            else self._config.composer_height
        )
        c_geom = self.compute_composer_geometry(comp_h)

        if self._overlay_window is not None:
            self._overlay_window.setGeometry(v_geom)
        if self._composer_window is not None:
            self._composer_window.setGeometry(c_geom)

        screen_count = len(self._app.screens())
        plural = "display" if screen_count == 1 else "displays"
        summary = f"{screen_count} {plural} · {v_geom.width()}x{v_geom.height()}"
        self._state.set_monitor_summary(summary)
        logger.debug("Synced layout: overlay=%s composer=%s", v_geom, c_geom)
        self.layoutUpdated.emit(v_geom, c_geom)
