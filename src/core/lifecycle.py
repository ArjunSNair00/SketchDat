from __future__ import annotations

from pathlib import Path
import sys
from typing import Optional

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QIcon, QWindow
try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = QGuiApplication  # type: ignore[misc,assignment]
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

from src.core.config import AppConfig
from src.core.paths import APP_VERSION, get_assets_dir, get_qml_dir
from src.core.preferences import PreferencesStore
from src.core.logging import get_logger, setup_logging
from src.core.state import AppState
from src.platform.perf_monitor import PerformanceMonitor
from src.scene.controller import SceneController
from src.scene.models import create_default_demo_scene
from src.windowing.display_manager import DisplayManager
from src.windowing.overlay_manager import OverlayManager


def _graphics_api_name(api: QSGRendererInterface.GraphicsApi) -> str:
    mapping = {
        QSGRendererInterface.GraphicsApi.Direct3D11: "Direct3D 11",
        QSGRendererInterface.GraphicsApi.Direct3D12: "Direct3D 12",
        QSGRendererInterface.GraphicsApi.Vulkan: "Vulkan",
        QSGRendererInterface.GraphicsApi.OpenGL: "OpenGL",
        QSGRendererInterface.GraphicsApi.Metal: "Metal",
        QSGRendererInterface.GraphicsApi.Software: "Software",
    }
    return mapping.get(api, str(api))


class ApplicationLifecycle:
    """Coordinates startup, subsystem wiring, runtime events, and clean shutdown."""

    def __init__(self, config: Optional[AppConfig] = None) -> None:
        self._config = config or AppConfig()
        self._logger = setup_logging(self._config.log_level)
        self._app: Optional[QGuiApplication] = None
        self._engine: Optional[QQmlApplicationEngine] = None

    def run(self) -> int:
        self._logger.info("Starting %s", self._config.app_name)
        self._app = QApplication(sys.argv)
        self._scene_controller: Optional[SceneController] = None
        self._app.setApplicationName(self._config.app_name)
        self._app.setApplicationVersion(APP_VERSION)
        icon_file = get_assets_dir() / "app_icon.ico"
        if icon_file.exists():
            self._app.setWindowIcon(QIcon(str(icon_file)))
        self._app.aboutToQuit.connect(self._on_about_to_quit)

        prefs = PreferencesStore().load()
        state = AppState(default_mode=prefs.startup_mode or self._config.default_mode)
        state.set_overlay_visible(self._config.overlay_visible_on_start)

        display_manager = DisplayManager(self._app, self._config, state)
        overlay_manager = OverlayManager(state)

        p_w, p_h, off_x, off_y = display_manager.primary_offset_in_virtual()
        scene = create_default_demo_scene(
            screen_width=p_w,
            screen_height=p_h,
            offset_x=off_x,
            offset_y=off_y,
        )
        scene_controller = SceneController(scene, state, overlay_manager)
        self._scene_controller = scene_controller

        self._engine = QQmlApplicationEngine()
        ctx = self._engine.rootContext()
        ctx.setContextProperty("appState", state)
        ctx.setContextProperty("overlayManager", overlay_manager)
        ctx.setContextProperty("displayManager", display_manager)
        ctx.setContextProperty("sceneController", scene_controller)

        qml_dir = get_qml_dir()
        self._engine.load(QUrl.fromLocalFile(str(qml_dir / "OverlayWindow.qml")))
        self._engine.load(QUrl.fromLocalFile(str(qml_dir / "ComposerWindow.qml")))

        if len(self._engine.rootObjects()) < 2:
            self._logger.error("Failed to load QML root windows")
            return 1

        overlay_window = self._engine.rootObjects()[0]
        composer_window = self._engine.rootObjects()[1]

        perf_monitor = PerformanceMonitor(
            lambda fps, frame_ms, hit_ms: state.set_perf_summary(
                f"{fps:.1f} FPS ({frame_ms:.1f} ms) · Hit: {hit_ms:.2f} ms"
            ),
            parent=state,
        )
        scene_controller.attach_perf_monitor(perf_monitor)

        if isinstance(overlay_window, QQuickWindow):
            def _on_sg_init() -> None:
                api = overlay_window.rendererInterface().graphicsApi()
                api_name = _graphics_api_name(api)
                state.set_graphics_backend(api_name)
                self._logger.info("Qt Quick RHI backend initialized: %s", api_name)

            overlay_window.sceneGraphInitialized.connect(_on_sg_init)
            overlay_window.frameSwapped.connect(perf_monitor.on_frame_swapped)

        if isinstance(overlay_window, QWindow) and isinstance(composer_window, QWindow):
            def _on_layout(v_geom, _c_geom):
                scene_controller.set_overlay_bounds(float(v_geom.width()), float(v_geom.height()))
                overlay_manager.ensure_z_order()
            display_manager.layoutUpdated.connect(_on_layout)
            display_manager.bind_windows(overlay_window, composer_window)
            overlay_manager.bind_windows(overlay_window, composer_window)

        scene_controller.checkForRecovery()
        self._logger.info("Application ready; entering event loop")
        return self._app.exec()

    def _on_about_to_quit(self) -> None:
        if self._scene_controller is not None:
            self._scene_controller.shutdownServices()
        self._logger.info("Shutting down %s cleanly", self._config.app_name)
