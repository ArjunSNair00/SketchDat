from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Literal, Optional
import uuid

from pydantic import BaseModel, Field, validator


def new_anim_id(prefix: str = "anim") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


class AnimationType(str, Enum):
    SHAPE_REVEAL = "shape_reveal"
    ELLIPSE_REVEAL = "ellipse_reveal"
    LINE_REVEAL = "line_reveal"
    SVG_REVEAL = "svg_reveal"
    FREEHAND_REVEAL = "freehand_reveal"
    TEXT_STREAM = "text_stream"
    CONNECTOR_REVEAL = "connector_reveal"
    FADE = "fade"
    MOVE = "move"
    SCALE = "scale"
    ROTATE = "rotate"


class EasingType(str, Enum):
    LINEAR = "linear"
    EASE_IN = "ease_in"
    EASE_OUT = "ease_out"
    EASE_IN_OUT = "ease_in_out"
    EASE_OUT_BACK = "ease_out_back"


class AnimationStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


class AnimationSpec(BaseModel):
    id: str = Field(default_factory=lambda: new_anim_id("anim"))
    target_id: str
    target_kind: Literal["node", "connector"] = "node"
    animation_type: AnimationType = AnimationType.SHAPE_REVEAL
    duration_ms: float = 360.0
    delay_ms: float = 0.0
    easing: EasingType = EasingType.EASE_OUT
    from_opacity: float = 0.0
    to_opacity: float = 1.0
    from_dx: float = 0.0
    from_dy: float = 0.0
    to_dx: float = 0.0
    to_dy: float = 0.0
    from_scale: float = 1.0
    to_scale: float = 1.0
    from_rotation: float = 0.0
    to_rotation: float = 0.0
    sound_cue: Optional[str] = None

    @validator("duration_ms", "delay_ms")
    def _validate_non_negative_time(cls, v: float) -> float:
        if v < 0.0:
            raise ValueError("duration_ms and delay_ms must be >= 0")
        return v

    @validator("from_opacity", "to_opacity")
    def _validate_opacity(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError("opacity must be between 0.0 and 1.0")
        return v


class AnimationSequence(BaseModel):
    id: str = Field(default_factory=lambda: new_anim_id("seq"))
    name: str = "Sequence"
    steps: list[list[AnimationSpec]] = Field(default_factory=list)
    auto_skip_on_edit: bool = True


@dataclass
class AnimationFrameState:
    target_id: str
    target_kind: str = "node"
    progress: float = 1.0
    opacity_mul: float = 1.0
    dx: float = 0.0
    dy: float = 0.0
    scale: float = 1.0
    rotation_deg: float = 0.0
    animation_type: str = ""
    active: bool = True
