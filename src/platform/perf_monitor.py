from __future__ import annotations

from collections import deque
import time
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer, Slot


class PerformanceMonitor(QObject):
    """Tracks rolling frame rate, frame time, and interaction latency without UI churn."""

    def __init__(
        self,
        on_metrics: Callable[[float, float, float], None],
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._on_metrics = on_metrics
        self._frame_times_ms: deque[float] = deque(maxlen=60)
        self._last_swap_ns: Optional[int] = None
        self._last_interaction_ms: float = 0.0

        self._publish_timer = QTimer(self)
        self._publish_timer.setInterval(500)
        self._publish_timer.timeout.connect(self._publish)
        self._publish_timer.start()

    @Slot()
    def on_frame_swapped(self) -> None:
        now_ns = time.perf_counter_ns()
        if self._last_swap_ns is not None:
            dt_ms = (now_ns - self._last_swap_ns) / 1_000_000.0
            if 0.1 <= dt_ms <= 2000.0:
                self._frame_times_ms.append(dt_ms)
        self._last_swap_ns = now_ns

    def record_interaction_ms(self, duration_ms: float) -> None:
        self._last_interaction_ms = duration_ms
        self._publish()

    def _publish(self) -> None:
        if not self._frame_times_ms:
            self._on_metrics(0.0, 0.0, self._last_interaction_ms)
            return
        avg_ms = sum(self._frame_times_ms) / len(self._frame_times_ms)
        fps = 1000.0 / avg_ms if avg_ms > 0.0 else 0.0
        self._on_metrics(fps, avg_ms, self._last_interaction_ms)
