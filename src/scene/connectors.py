from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Optional

from src.scene.layout import ResolvedBounds
from src.scene.models import Connector, ConnectorStyle, NodeType, SceneNode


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
    dashed: bool
    z_index: int
    layer_order: int
    visible: bool


def _rotate_vec(vx: float, vy: float, degrees: float) -> tuple[float, float]:
    if abs(degrees) < 1e-6:
        return vx, vy
    rad = math.radians(degrees)
    c, s = math.cos(rad), math.sin(rad)
    return vx * c - vy * s, vx * s + vy * c


def _closest_point_on_segment(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> tuple[float, float, float]:
    dx = x2 - x1
    dy = y2 - y1
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-9:
        return x1, y1, math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / len_sq))
    cx = x1 + t * dx
    cy = y1 + t * dy
    return cx, cy, math.hypot(px - cx, py - cy)


def _snap_to_polyline_side_center(
    side_pt: tuple[float, float],
    points: list[tuple[float, float]],
) -> tuple[float, float]:
    if not points:
        return side_pt
    if len(points) == 1:
        return points[0]
    best_pt = points[0]
    best_dist = float("inf")
    for i in range(len(points) - 1):
        cx, cy, d = _closest_point_on_segment(
            side_pt[0], side_pt[1],
            points[i][0], points[i][1],
            points[i + 1][0], points[i + 1][1],
        )
        if d < best_dist:
            best_dist = d
            best_pt = (cx, cy)
    return best_pt


def _port_point_and_normal(
    bounds: ResolvedBounds,
    target_cx: float,
    target_cy: float,
    node: Optional[SceneNode] = None,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Snap to the best side-center port (snapping to stroke geometry for custom freehand shapes)."""
    cx = bounds.x + bounds.width / 2.0
    cy = bounds.y + bounds.height / 2.0
    hw = max(1.0, bounds.width / 2.0)
    hh = max(1.0, bounds.height / 2.0)

    local_ports = [
        ((hw, 0.0), (1.0, 0.0)),
        ((-hw, 0.0), (-1.0, 0.0)),
        ((0.0, hh), (0.0, 1.0)),
        ((0.0, -hh), (0.0, -1.0)),
    ]

    best_pt = (cx + hw, cy)
    best_norm = (1.0, 0.0)
    best_dist = float("inf")

    for l_pt, l_norm in local_ports:
        wx, wy = _rotate_vec(l_pt[0], l_pt[1], bounds.effective_rotation)
        nx, ny = _rotate_vec(l_norm[0], l_norm[1], bounds.effective_rotation)
        cand_pt = (cx + wx, cy + wy)

        if node is not None and node.type == NodeType.FREEHAND and node.points:
            cand_pt = _snap_to_polyline_side_center(cand_pt, node.points)

        d = math.hypot(target_cx - cand_pt[0], target_cy - cand_pt[1])
        if d < best_dist:
            best_dist = d
            best_pt = cand_pt
            best_norm = (nx, ny)

    return best_pt, best_norm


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
    nodes_map: Optional[dict[str, SceneNode]] = None,
) -> Optional[ConnectorGeometry]:
    src = resolved_nodes.get(conn.source_id)
    dst = resolved_nodes.get(conn.target_id)
    if src is None or dst is None:
        return None

    visible = layer_visible and src.effective_visible and dst.effective_visible
    scx = src.x + src.width / 2.0
    scy = src.y + src.height / 2.0
    dcx = dst.x + dst.width / 2.0
    dcy = dst.y + dst.height / 2.0

    src_node = nodes_map.get(conn.source_id) if nodes_map else None
    dst_node = nodes_map.get(conn.target_id) if nodes_map else None

    start, src_norm = _port_point_and_normal(src, dcx, dcy, node=src_node)
    end, dst_norm = _port_point_and_normal(dst, scx, scy, node=dst_node)
    dist = math.hypot(end[0] - start[0], end[1] - start[1])

    if conn.connector_style == ConnectorStyle.ORTHOGONAL:
        mid_x = (start[0] + end[0]) / 2.0
        pts = [start, (mid_x, start[1]), (mid_x, end[1]), end]
        arrow_prev = pts[-2]
    elif conn.connector_style == ConnectorStyle.CURVED:
        handle_len = max(36.0, min(160.0, dist * 0.45))
        c1 = (start[0] + src_norm[0] * handle_len, start[1] + src_norm[1] * handle_len)
        c2 = (end[0] + dst_norm[0] * handle_len, end[1] + dst_norm[1] * handle_len)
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
        dashed=conn.dashed,
        z_index=conn.z_index,
        layer_order=layer_order,
        visible=visible,
    )


def _sample_connector_polyline(geom: ConnectorGeometry) -> list[tuple[float, float]]:
    if geom.style == "curved" and len(geom.points) == 4:
        p0, p1, p2, p3 = geom.points
        samples: list[tuple[float, float]] = []
        steps = 20
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            bx = (u**3) * p0[0] + 3 * (u**2) * t * p1[0] + 3 * u * (t**2) * p2[0] + (t**3) * p3[0]
            by = (u**3) * p0[1] + 3 * (u**2) * t * p1[1] + 3 * u * (t**2) * p2[1] + (t**3) * p3[1]
            samples.append((bx, by))
        return samples
    return geom.points


def hit_test_connector(geom: ConnectorGeometry, px: float, py: float, tolerance: float = 10.0) -> bool:
    if not geom.visible or len(geom.points) < 2:
        return False
    pts = _sample_connector_polyline(geom)
    for i in range(len(pts) - 1):
        _, _, d = _closest_point_on_segment(px, py, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
        if d <= tolerance:
            return True
    return False


def hit_test_connector_endpoint(
    geom: ConnectorGeometry,
    px: float,
    py: float,
    tolerance: float = 14.0,
) -> Optional[str]:
    if not geom.visible or len(geom.points) < 2:
        return None
    start = geom.points[0]
    end = geom.points[-1]
    if math.hypot(px - start[0], py - start[1]) <= tolerance:
        return "source"
    if math.hypot(px - end[0], py - end[1]) <= tolerance:
        return "target"
    return None


def _point_in_poly(px: float, py: float, polygon: list[tuple[float, float]]) -> bool:
    if len(polygon) < 3:
        return False
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def segment_intersects_rect(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    rx1: float,
    ry1: float,
    rx2: float,
    ry2: float,
) -> bool:
    """Liang-Barsky segment-vs-AABB intersection (works even for 0px/1px thin marquees)."""
    dx = x2 - x1
    dy = y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x1 - rx1),
        (dx, rx2 - x1),
        (-dy, y1 - ry1),
        (dy, ry2 - y1),
    ):
        if abs(p) < 1e-12:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def hit_test_connectors_marquee(
    geoms: list[ConnectorGeometry],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> list[ConnectorGeometry]:
    mx1, mx2 = min(x1, x2), max(x1, x2)
    my1, my2 = min(y1, y2), max(y1, y2)
    # Pad thin marquee slightly for line thickness tolerance
    mx1 -= 2.0
    my1 -= 2.0
    mx2 += 2.0
    my2 += 2.0
    hits: list[ConnectorGeometry] = []
    for geom in geoms:
        if not geom.visible or len(geom.points) < 2:
            continue
        pts = _sample_connector_polyline(geom)
        for i in range(len(pts) - 1):
            if segment_intersects_rect(
                pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                mx1, my1, mx2, my2,
            ):
                hits.append(geom)
                break
    return hits


def hit_test_connectors_lasso(
    geoms: list[ConnectorGeometry],
    polygon: list[tuple[float, float]],
) -> list[ConnectorGeometry]:
    if len(polygon) < 3:
        return []
    hits: list[ConnectorGeometry] = []
    for geom in geoms:
        if not geom.visible or len(geom.points) < 2:
            continue
        pts = _sample_connector_polyline(geom)
        matched = False
        for i in range(len(pts)):
            px, py = pts[i]
            if _point_in_poly(px, py, polygon):
                matched = True
                break
            if i < len(pts) - 1:
                nx, ny = pts[i + 1]
                for step in range(1, 10):
                    t = step / 10.0
                    if _point_in_poly(px + (nx - px) * t, py + (ny - py) * t, polygon):
                        matched = True
                        break
            if matched:
                break
        if matched:
            hits.append(geom)
    return hits


def compute_connector_pairs(
    node_ids: list[str],
    resolved: dict[str, ResolvedBounds],
    nodes: dict[str, SceneNode],
    row_tolerance: float = 40.0,
) -> list[tuple[str, str]]:
    """Chain all selected nodes sequentially in exact selection order (past -> present)."""
    valid = [nid for nid in node_ids if nid in nodes]
    if len(valid) < 2:
        return []
    return [(valid[i], valid[i + 1]) for i in range(len(valid) - 1)]
