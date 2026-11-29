from __future__ import annotations

from enum import Enum
from typing import Optional


class PointerState(str, Enum):
    IDLE = "idle"
    DRAWING_SHAPE = "drawing_shape"
    DRAWING_FREEHAND = "drawing_freehand"
    MOVING = "moving"
    RESIZING = "resizing"
    ROTATING = "rotating"
    EDITING_ENDPOINT = "editing_endpoint"
    DISCONNECTING_CONNECTOR = "disconnecting_connector"


SHAPE_TOOLS = {"rectangle", "ellipse", "line", "arrow", "dotted"}
CONNECTOR_TOOLS = {"line", "arrow", "dotted"}
ALL_TOOLS = {"select", "freehand", "passthrough"} | SHAPE_TOOLS


class InteractionStateMachine:
    """Coordinates active tool and pointer gesture states to prevent conflicting interactions."""

    def __init__(self, initial_tool: str = "select") -> None:
        self._active_tool: str = initial_tool if initial_tool in ALL_TOOLS else "select"
        self._pointer_state: PointerState = PointerState.IDLE

    @property
    def active_tool(self) -> str:
        return self._active_tool

    @property
    def pointer_state(self) -> PointerState:
        return self._pointer_state

    @property
    def is_busy(self) -> bool:
        return self._pointer_state != PointerState.IDLE

    def set_tool(self, tool: str) -> bool:
        if tool not in ALL_TOOLS:
            return False
        if self.is_busy:
            self.cancel_gesture()
        self._active_tool = tool
        return True

    def begin_gesture(self, target_state: PointerState) -> bool:
        if self.is_busy or target_state == PointerState.IDLE:
            return False
        if target_state == PointerState.DRAWING_FREEHAND and self._active_tool != "freehand":
            return False
        if target_state == PointerState.DRAWING_SHAPE and self._active_tool not in SHAPE_TOOLS:
            return False
        if target_state in {
            PointerState.MOVING,
            PointerState.RESIZING,
            PointerState.ROTATING,
            PointerState.EDITING_ENDPOINT,
            PointerState.DISCONNECTING_CONNECTOR,
        } and self._active_tool == "passthrough":
            return False
        self._pointer_state = target_state
        return True

    def end_gesture(self) -> PointerState:
        prev = self._pointer_state
        self._pointer_state = PointerState.IDLE
        return prev

    def cancel_gesture(self) -> Optional[PointerState]:
        if not self.is_busy:
            return None
        prev = self._pointer_state
        self._pointer_state = PointerState.IDLE
        return prev
