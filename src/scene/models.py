from __future__ import annotations

from enum import Enum
import json
from typing import Any, Optional, Type, TypeVar
import uuid

from pydantic import BaseModel, Field, validator

SCHEMA_VERSION = "1.0.0"

TModel = TypeVar("TModel", bound=BaseModel)


def model_to_dict(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def model_from_dict(cls: Type[TModel], data: dict[str, Any]) -> TModel:
    if hasattr(cls, "model_validate"):
        return cls.model_validate(data)
    return cls.parse_obj(data)


def new_id(prefix: str = "node") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


class InteractionMode(str, Enum):
    SELECT = "select"
    FREEHAND = "freehand"
    PASSTHROUGH = "passthrough"


class NodeType(str, Enum):
    RECTANGLE = "rectangle"
    ELLIPSE = "ellipse"
    LINE = "line"
    ARROW = "arrow"
    TEXT = "text"
    SVG = "svg"
    CONTAINER = "container"
    FREEHAND = "freehand"


class ConnectorStyle(str, Enum):
    STRAIGHT = "straight"
    CURVED = "curved"
    ORTHOGONAL = "orthogonal"


class Transform(BaseModel):
    tx: float = 0.0
    ty: float = 0.0
    rotation: float = 0.0
    scale_x: float = 1.0
    scale_y: float = 1.0


class Style(BaseModel):
    fill_color: str = "transparent"
    stroke_color: str = "#38BDF8"
    stroke_width: float = 3.0
    opacity: float = 1.0
    dashed: bool = False
    font_size: float = 16.0
    font_family: str = "Segoe UI"
    text_color: str = "#F8FAFC"
    text_align: str = "center"

    @validator("stroke_width")
    def _validate_stroke_width(cls, v: float) -> float:
        if v < 0.0:
            raise ValueError("stroke_width must be >= 0")
        return v

    @validator("opacity")
    def _validate_opacity(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError("opacity must be between 0.0 and 1.0")
        return v


class LayoutConfig(BaseModel):
    direction: str = "row"
    justify: str = "start"
    align: str = "start"
    gap: float = 12.0
    padding: float = 12.0

    @validator("direction")
    def _validate_direction(cls, v: str) -> str:
        if v not in {"row", "column"}:
            raise ValueError("direction must be 'row' or 'column'")
        return v

    @validator("justify")
    def _validate_justify(cls, v: str) -> str:
        if v not in {"start", "center", "end", "space-between"}:
            raise ValueError("justify must be 'start', 'center', 'end', or 'space-between'")
        return v

    @validator("align")
    def _validate_align(cls, v: str) -> str:
        if v not in {"start", "center", "end", "stretch"}:
            raise ValueError("align must be 'start', 'center', 'end', or 'stretch'")
        return v

    @validator("gap", "padding")
    def _validate_non_negative(cls, v: float) -> float:
        if v < 0.0:
            raise ValueError("gap and padding must be >= 0")
        return v


class SceneNode(BaseModel):
    id: str = Field(default_factory=lambda: new_id("node"))
    type: NodeType
    label: str = ""
    parent_id: Optional[str] = None
    layer_id: str = "content"
    x: float = 0.0
    y: float = 0.0
    width: float = 120.0
    height: float = 80.0
    corner_radius: float = 0.0
    z_index: int = 0
    visible: bool = True
    locked: bool = False
    transform: Transform = Field(default_factory=Transform)
    style: Style = Field(default_factory=Style)
    children: list[str] = Field(default_factory=list)

    x2: Optional[float] = None
    y2: Optional[float] = None
    text: str = ""
    svg_content: str = ""
    points: list[tuple[float, float]] = Field(default_factory=list)
    layout: Optional[LayoutConfig] = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @validator("id")
    def _validate_id(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("node id must be non-empty")
        return v

    @validator("width", "height", "corner_radius")
    def _validate_dims(cls, v: float) -> float:
        if v < 0.0:
            raise ValueError("dimensions and corner_radius must be >= 0")
        return v


class Connector(BaseModel):
    id: str = Field(default_factory=lambda: new_id("conn"))
    source_id: str
    target_id: str
    connector_style: ConnectorStyle = ConnectorStyle.STRAIGHT
    arrowhead: bool = True
    dashed: bool = False
    stroke_color: str = "#94A3B8"
    stroke_width: float = 2.5
    opacity: float = 1.0
    label: str = ""
    layer_id: str = "content"
    z_index: int = 10

    @validator("source_id", "target_id")
    def _validate_endpoints(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("connector endpoint id must be non-empty")
        return v

    @validator("stroke_width")
    def _validate_conn_stroke(cls, v: float) -> float:
        if v < 0.0:
            raise ValueError("stroke_width must be >= 0")
        return v


class Layer(BaseModel):
    id: str
    name: str
    order: int = 0
    visible: bool = True
    locked: bool = False


def default_layers() -> list[Layer]:
    return [
        Layer(id="background", name="Background", order=0),
        Layer(id="content", name="Content", order=1),
        Layer(id="annotations", name="Annotations", order=2),
    ]


class SceneDocument(BaseModel):
    schema_version: str = SCHEMA_VERSION
    scene_id: str = Field(default_factory=lambda: new_id("scene"))
    metadata: dict[str, Any] = Field(default_factory=dict)
    layers: list[Layer] = Field(default_factory=default_layers)
    nodes: dict[str, SceneNode] = Field(default_factory=dict)
    connectors: dict[str, Connector] = Field(default_factory=dict)
    selected_node_id: Optional[str] = None
    selected_node_ids: list[str] = Field(default_factory=list)
    selected_connector_id: Optional[str] = None
    selected_connector_ids: list[str] = Field(default_factory=list)

    def get_layer(self, layer_id: str) -> Optional[Layer]:
        for layer in self.layers:
            if layer.id == layer_id:
                return layer
        return None

    def get_node(self, node_id: Optional[str]) -> Optional[SceneNode]:
        if not node_id:
            return None
        return self.nodes.get(node_id)

    def set_selection(self, node_ids: list[str], keep_connectors: bool = False) -> None:
        valid = [nid for nid in node_ids if nid in self.nodes]
        self.selected_node_ids = valid
        self.selected_node_id = valid[0] if valid else None
        if valid and not keep_connectors:
            self.selected_connector_id = None
            self.selected_connector_ids = []

    def set_connector_selection(self, connector_id: Optional[str]) -> None:
        if connector_id and connector_id in self.connectors:
            self.selected_connector_id = connector_id
            self.selected_connector_ids = [connector_id]
            self.selected_node_ids = []
            self.selected_node_id = None
        else:
            self.selected_connector_id = None
            self.selected_connector_ids = []

    def set_connector_selections(self, connector_ids: list[str]) -> None:
        valid = [cid for cid in connector_ids if cid in self.connectors]
        self.selected_connector_ids = valid
        self.selected_connector_id = valid[0] if valid else None

    def next_z_index(self) -> int:
        if not self.nodes:
            return 1
        return max(n.z_index for n in self.nodes.values()) + 1

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(model_to_dict(self), indent=indent)

    @classmethod
    def from_json(cls, raw: str) -> SceneDocument:
        data = json.loads(raw)
        return model_from_dict(cls, data)


_SAMPLE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<polygon points="16,2 20,11 30,12 22,19 24,29 16,24 8,29 10,19 2,12 12,11" '
    'fill="none" stroke="#38BDF8" stroke-width="2.2" stroke-linejoin="round"/>'
    "</svg>"
)


def create_default_demo_scene(
    screen_width: float,
    screen_height: float,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
) -> SceneDocument:
    cx = offset_x + screen_width / 2.0
    cy = offset_y + max(240.0, (screen_height - 140.0) / 2.0)

    rect1 = SceneNode(
        id="rect-transparent-1",
        type=NodeType.RECTANGLE,
        label="Transparent Rectangle",
        layer_id="content",
        x=max(offset_x + 60.0, cx - 360.0),
        y=max(offset_y + 80.0, cy - 130.0),
        width=240.0,
        height=160.0,
        z_index=1,
        style=Style(stroke_color="#38BDF8", stroke_width=3.0, fill_color="transparent"),
    )
    rect2 = SceneNode(
        id="rounded-transparent-2",
        type=NodeType.RECTANGLE,
        label="Transparent Rounded Box",
        layer_id="content",
        x=max(offset_x + 120.0, cx - 90.0),
        y=max(offset_y + 110.0, cy - 40.0),
        width=220.0,
        height=140.0,
        corner_radius=24.0,
        z_index=2,
        style=Style(stroke_color="#34D399", stroke_width=3.0, fill_color="transparent"),
    )
    ellipse1 = SceneNode(
        id="ellipse-transparent-3",
        type=NodeType.ELLIPSE,
        label="Transparent Ellipse",
        layer_id="content",
        x=max(offset_x + 200.0, cx + 160.0),
        y=max(offset_y + 80.0, cy - 120.0),
        width=200.0,
        height=200.0,
        z_index=3,
        style=Style(stroke_color="#F472B6", stroke_width=3.0, fill_color="transparent"),
    )

    container = SceneNode(
        id="container-demo-1",
        type=NodeType.CONTAINER,
        label="Layout Container",
        layer_id="annotations",
        x=max(offset_x + 60.0, cx - 180.0),
        y=max(offset_y + 280.0, cy + 120.0),
        width=360.0,
        height=64.0,
        corner_radius=12.0,
        z_index=4,
        style=Style(stroke_color="#818CF8", stroke_width=2.0, fill_color="#1A0F172A"),
        layout=LayoutConfig(direction="row", justify="start", align="center", gap=12.0, padding=12.0),
        children=["svg-badge-1", "text-label-1"],
    )
    svg_child = SceneNode(
        id="svg-badge-1",
        type=NodeType.SVG,
        label="SVG Star",
        parent_id="container-demo-1",
        layer_id="annotations",
        width=34.0,
        height=34.0,
        z_index=5,
        svg_content=_SAMPLE_SVG,
    )
    text_child = SceneNode(
        id="text-label-1",
        type=NodeType.TEXT,
        label="Header Text",
        parent_id="container-demo-1",
        layer_id="annotations",
        width=280.0,
        height=34.0,
        z_index=6,
        text="Declarative Scene · Drag Shapes",
        style=Style(
            fill_color="transparent",
            stroke_color="transparent",
            stroke_width=0.0,
            font_size=14.0,
            text_color="#E2E8F0",
            text_align="left",
        ),
    )

    connector = Connector(
        id="conn-demo-1",
        source_id="rect-transparent-1",
        target_id="ellipse-transparent-3",
        connector_style=ConnectorStyle.CURVED,
        arrowhead=True,
        stroke_color="#94A3B8",
        stroke_width=2.5,
        label="links",
        layer_id="content",
        z_index=10,
    )

    nodes = {n.id: n for n in (rect1, rect2, ellipse1, container, svg_child, text_child)}
    return SceneDocument(
        scene_id="demo-scene",
        metadata={"title": "Milestone 4 Demo Scene"},
        layers=default_layers(),
        nodes=nodes,
        connectors={connector.id: connector},
    )
