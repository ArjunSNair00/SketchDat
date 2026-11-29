from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, validator


class IntentAction(str, Enum):
    CREATE_SHAPE = "create_shape"
    CREATE_DIAGRAM = "create_diagram"
    MOVE = "move"
    RESIZE = "resize"
    STYLE = "style"
    EDIT_TEXT = "edit_text"
    CONNECT = "connect"
    GROUP = "group"
    ALIGN = "align"
    DELETE = "delete"
    DUPLICATE = "duplicate"
    TOOL_SWITCH = "tool_switch"


class SemanticPosition(str, Enum):
    TOP_LEFT = "top-left"
    TOP_CENTER = "top-center"
    TOP_RIGHT = "top-right"
    CENTER_LEFT = "center-left"
    CENTER = "center"
    CENTER_RIGHT = "center-right"
    BOTTOM_LEFT = "bottom-left"
    BOTTOM_CENTER = "bottom-center"
    BOTTOM_RIGHT = "bottom-right"


class TargetKind(str, Enum):
    SELECTION = "selection"
    PRONOUN = "pronoun"
    ALL = "all"
    QUERY = "query"


class TargetRef(BaseModel):
    kind: TargetKind = TargetKind.PRONOUN
    node_type: Optional[str] = None
    color: Optional[str] = None
    ordinal: Optional[int] = None  # 0 = first, -1 = last, 1 = second, etc.
    node_id: Optional[str] = None
    label: Optional[str] = None


class RelativePlacement(BaseModel):
    relation: str  # "above", "below", "left_of", "right_of", "inside"
    anchor: TargetRef = Field(default_factory=TargetRef)
    gap: float = 24.0

    @validator("relation")
    def _validate_relation(cls, v: str) -> str:
        if v not in {"above", "below", "left_of", "right_of", "inside"}:
            raise ValueError(f"Unsupported relation: {v}")
        return v


class StyleParams(BaseModel):
    stroke_color: Optional[str] = None
    fill_color: Optional[str] = None
    stroke_width: Optional[float] = None
    opacity: Optional[float] = None
    dashed: Optional[bool] = None
    font_size: Optional[float] = None
    text_color: Optional[str] = None

    @validator("stroke_width")
    def _validate_sw(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and v < 0.0:
            raise ValueError("stroke_width must be >= 0")
        return v

    @validator("opacity")
    def _validate_op(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not (0.0 <= v <= 1.0):
            raise ValueError("opacity must be between 0.0 and 1.0")
        return v


class ParsedIntent(BaseModel):
    action: IntentAction
    node_type: Optional[str] = None
    target: Optional[TargetRef] = None
    secondary_target: Optional[TargetRef] = None
    x: Optional[float] = None
    y: Optional[float] = None
    dx: Optional[float] = None
    dy: Optional[float] = None
    width: Optional[float] = None
    height: Optional[float] = None
    scale_factor: Optional[float] = None
    semantic_position: Optional[SemanticPosition] = None
    relative_placement: Optional[RelativePlacement] = None
    style: StyleParams = Field(default_factory=StyleParams)
    text: Optional[str] = None
    alignment: Optional[str] = None
    labels: list[str] = Field(default_factory=list)
    arrowhead: bool = True
    tool_name: Optional[str] = None


class IntentBatch(BaseModel):
    raw_text: str
    intents: list[ParsedIntent] = Field(default_factory=list)
    confidence: float = 1.0
    needs_clarification: bool = False
    clarification_prompt: Optional[str] = None
    clarification_options: list[str] = Field(default_factory=list)
    error: Optional[str] = None
    provider: str = "deterministic"

    @validator("confidence")
    def _validate_conf(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError("confidence must be between 0.0 and 1.0")
        return v
