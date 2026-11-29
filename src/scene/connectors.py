from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Optional

from src.scene.layout import ResolvedBounds
from src.scene.models import Connector, ConnectorStyle


@dataclass(frozen=True)
class ConnectorGeometry:
    id: str
    style: str
    points: list[tuple[float, float]]
    arrow_points: list[tuple[float, float]]
    stroke_color: str
    stroke_width: float
    opacity: float
    arrowhead: bool
    z_index: int
    layer_order: int
    visible: bool


def _anchor_on_bounds(
    src: ResolvedBounds,
    dst: ResolvedBounds,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Compute edge-port attachment points facing each other between two node bounds."""
    scx = src.x + src.width / 2.0
    scy = src.y + src.height / 2.0
    dcx = dst.x + dst.width / 2.0
    dcy = dst.y + dst.height / 2.0

    dx = dcx - scx
    dy = dcy - scy

    if abs(dx) >= abs(dy):
        if dx >= 0:
            return (src.x + src.width, scy), (dst.x, dcy)
        return (src.x, scy), (dst.x + dst.width, dcy)
    else:
        if dy >= 0:
            return (scx, src.y + src.height), (dcx, dst.y)
        return (scx, src.y), (dcx, dst.y + dst.height)


def _compute_arrowhead(
    tip: tuple[float, float],
    prev: tuple[float, float],
    size: float = 11.0,
) -> list[tuple[float, float]]:
    dx = tip[0] - prev[0]
    dy = tip[1] - prev[1]
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return []
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    base_x = tip[0] - ux * size
    base_y = tip[1] - uy * size
    half_w = size * 0.45
    left = (base_x + px * half_w, base_y + py * half_w)
    right = (base_x - px * half_w, base_y - py * half_w)
    return [left, tip, right]


def resolve_connector_geometry(
    conn: Connector,
    resolved_nodes: dict[str, ResolvedBounds],
    layer_order: int = 1,
    layer_visible: bool = True,
) -> Optional[ConnectorGeometry]:
    src = resolved_nodes.get(conn.source_id)
    dst = resolved_nodes.get(conn.target_id)
    if src is None or dst is None:
        return None

    visible = layer_visible and src.effective_visible and dst.effective_visible
    start, end = _anchor_on_bounds(src, dst)

    if conn.connector_style == ConnectorStyle.ORTHOGONAL:
        mid_x = (start[0] + end[0]) / 2.0
        pts = [start, (mid_x, start[1]), (mid_x, end[1]), end]
        arrow_prev = pts[-2]
    elif conn.connector_style == ConnectorStyle.CURVED:
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        if abs(dx) >= abs(dy):
            c1 = (start[0] + dx * 0.5, start[1])
            c2 = (end[0] - dx * 0.5, end[1])
        else:
            c1 = (start[0], start[1] + dy * 0.5)
            c2 = (end[0], end[1] - dy * 0.5)
        pts = [start, c1, c2, end]
        arrow_prev = c2
    else:
        pts = [start, end]
        arrow_prev = start

    arrow_pts = _compute_arrowhead(end, arrow_prev) if conn.arrowhead else []
    return ConnectorGeometry(
        id=conn.id,
        style=conn.connector_style.value,
        points=pts,
        arrow_points=arrow_pts,
        stroke_color=conn.stroke_color,
        stroke_width=conn.stroke_width,
        opacity=conn.opacity,
        arrowhead=conn.arrowhead,
        z_index=conn.z_index,
        layer_order=layer_order,
        visible=visible,
    )
