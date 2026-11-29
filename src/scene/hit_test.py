from __future__ import annotations

import math
from typing import Optional

from src.scene.layout import ResolvedBounds, resolve_scene_layout
from src.scene.models import NodeType, SceneDocument, SceneNode


def _to_local_unrotated(
    px: float,
    py: float,
    x: float,
    y: float,
    w: float,
    h: float,
    rotation_deg: float,
) -> tuple[float, float]:
    """Inverse-rotate world point (px, py) around the node's center into unrotated bounds space."""
    if abs(rotation_deg) < 1e-6:
        return px, py
    cx = x + w / 2.0
    cy = y + h / 2.0
    rad = math.radians(-rotation_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    dx = px - cx
    dy = py - cy
    return cx + dx * cos_a - dy * sin_a, cy + dx * sin_a + dy * cos_a


def _point_in_rounded_rect(
    px: float,
    py: float,
    x: float,
    y: float,
    width: float,
    height: float,
    radius: float,
) -> bool:
    if width <= 0.0 or height <= 0.0:
        return False
    if px < x or px > x + width or py < y or py > y + height:
        return False

    r = min(max(0.0, radius), width / 2.0, height / 2.0)
    if r == 0.0:
        return True

    left_inner = x + r
    right_inner = x + width - r
    top_inner = y + r
    bottom_inner = y + height - r

    if px < left_inner and py < top_inner:
        dx, dy = px - left_inner, py - top_inner
        return (dx * dx + dy * dy) <= (r * r)
    if px > right_inner and py < top_inner:
        dx, dy = px - right_inner, py - top_inner
        return (dx * dx + dy * dy) <= (r * r)
    if px < left_inner and py > bottom_inner:
        dx, dy = px - left_inner, py - bottom_inner
        return (dx * dx + dy * dy) <= (r * r)
    if px > right_inner and py > bottom_inner:
        dx, dy = px - right_inner, py - bottom_inner
        return (dx * dx + dy * dy) <= (r * r)

    return True


def _point_in_ellipse(
    px: float,
    py: float,
    x: float,
    y: float,
    width: float,
    height: float,
) -> bool:
    rx = width / 2.0
    ry = height / 2.0
    if rx <= 0.0 or ry <= 0.0:
        return False

    cx = x + rx
    cy = y + ry
    nx = (px - cx) / rx
    ny = (py - cy) / ry
    return (nx * nx + ny * ny) <= 1.0


def _point_to_segment_distance(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> float:
    dx = x2 - x1
    dy = y2 - y1
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / len_sq))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def _point_near_polyline(
    px: float,
    py: float,
    points: list[tuple[float, float]],
    tolerance: float,
) -> bool:
    if not points:
        return False
    if len(points) == 1:
        return math.hypot(px - points[0][0], py - points[0][1]) <= tolerance
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        if _point_to_segment_distance(px, py, x1, y1, x2, y2) <= tolerance:
            return True
    return False


def hit_test_node_border(
    node: SceneNode,
    px: float,
    py: float,
    bounds: Optional[ResolvedBounds] = None,
) -> bool:
    """Return True if (px, py) is on the shape's border/stroke within tolerance."""
    if bounds is not None:
        if not bounds.effective_visible or bounds.effective_locked:
            return False
        x, y, w, h = bounds.x, bounds.y, bounds.width, bounds.height
        rot = bounds.effective_rotation
    else:
        if not node.visible or node.locked:
            return False
        x, y, w, h = node.x, node.y, node.width, node.height
        rot = node.transform.rotation

    tol = max(6.0, node.style.stroke_width / 2.0 + 4.0)

    if node.type in {NodeType.LINE, NodeType.ARROW}:
        x2 = node.x2 if node.x2 is not None else x + w
        y2 = node.y2 if node.y2 is not None else y + h
        return _point_to_segment_distance(px, py, x, y, x2, y2) <= tol

    lpx, lpy = _to_local_unrotated(px, py, x, y, w, h, rot)

    if node.type == NodeType.FREEHAND:
        return _point_near_polyline(lpx, lpy, node.points, tol)

    if node.type == NodeType.ELLIPSE:
        rx, ry = w / 2.0, h / 2.0
        if rx <= 0.0 or ry <= 0.0:
            return False
        cx, cy = x + rx, y + ry
        r_norm = math.hypot((lpx - cx) / rx, (lpy - cy) / ry)
        return abs(r_norm - 1.0) * min(rx, ry) <= tol

    if node.type in {NodeType.RECTANGLE, NodeType.CONTAINER, NodeType.TEXT, NodeType.SVG}:
        if lpx < x - tol or lpx > x + w + tol or lpy < y - tol or lpy > y + h + tol:
            return False
        dist_edge = min(
            abs(lpx - x),
            abs(lpx - (x + w)),
            abs(lpy - y),
            abs(lpy - (y + h)),
        )
        return dist_edge <= tol

    return False


def hit_test_node(
    node: SceneNode,
    px: float,
    py: float,
    bounds: Optional[ResolvedBounds] = None,
) -> bool:
    """Geometry-based hit test accounting for rotation and ignoring pixel alpha."""
    if bounds is not None:
        if not bounds.effective_visible or bounds.effective_locked:
            return False
        x, y, w, h = bounds.x, bounds.y, bounds.width, bounds.height
        rot = bounds.effective_rotation
    else:
        if not node.visible or node.locked:
            return False
        x, y, w, h = node.x, node.y, node.width, node.height
        rot = node.transform.rotation

    if node.type in {NodeType.LINE, NodeType.ARROW}:
        x2 = node.x2 if node.x2 is not None else x + w
        y2 = node.y2 if node.y2 is not None else y + h
        tolerance = max(8.0, node.style.stroke_width / 2.0 + 5.0)
        return _point_to_segment_distance(px, py, x, y, x2, y2) <= tolerance

    lpx, lpy = _to_local_unrotated(px, py, x, y, w, h, rot)

    if node.type in {NodeType.RECTANGLE, NodeType.CONTAINER, NodeType.TEXT, NodeType.SVG}:
        return _point_in_rounded_rect(lpx, lpy, x, y, w, h, node.corner_radius)
    if node.type == NodeType.ELLIPSE:
        return _point_in_ellipse(lpx, lpy, x, y, w, h)
    if node.type == NodeType.FREEHAND:
        tolerance = max(8.0, node.style.stroke_width / 2.0 + 5.0)
        return _point_near_polyline(lpx, lpy, node.points, tolerance)
    return False


def hit_test_scene(nodes: list[SceneNode], px: float, py: float) -> Optional[SceneNode]:
    """Return the topmost visible unlocked node containing (px, py), or None."""
    ordered = sorted(
        enumerate(nodes),
        key=lambda pair: (pair[1].z_index, pair[0]),
        reverse=True,
    )
    for _, node in ordered:
        if hit_test_node(node, px, py):
            return node
    return None


def hit_test_document(
    doc: SceneDocument,
    px: float,
    py: float,
    resolved: Optional[dict[str, ResolvedBounds]] = None,
) -> Optional[SceneNode]:
    """Hit test a SceneDocument prioritizing border hits, then smallest-area / topmost interior hits."""
    bounds_map = resolved if resolved is not None else resolve_scene_layout(doc)

    # 1. Border hits win over interior-only hits so overlapping/nested borders are always clickable
    border_hits: list[tuple[int, int, SceneNode]] = []
    interior_hits: list[tuple[int, float, int, SceneNode]] = []

    for node in doc.nodes.values():
        b = bounds_map.get(node.id)
        layer_ord = b.layer_order if b else 0
        if hit_test_node_border(node, px, py, bounds=b):
            border_hits.append((layer_ord, node.z_index, node))
        elif hit_test_node(node, px, py, bounds=b):
            w = b.width if b else node.width
            h = b.height if b else node.height
            area = w * h
            interior_hits.append((layer_ord, -area, node.z_index, node))

    if border_hits:
        border_hits.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return border_hits[0][2]

    if interior_hits:
        interior_hits.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        return interior_hits[0][3]

    return None


def hit_test_resize_handle(
    node: SceneNode,
    px: float,
    py: float,
    tolerance: float = 10.0,
    bounds: Optional[ResolvedBounds] = None,
) -> Optional[str]:
    """Return corner ('nw','ne','sw','se') or side edge ('n','s','e','w') resize handle."""
    if node.type in {NodeType.LINE, NodeType.ARROW}:
        return None
    if bounds is not None:
        if not bounds.effective_visible or bounds.effective_locked:
            return None
        x, y, w, h = bounds.x, bounds.y, bounds.width, bounds.height
        rot = bounds.effective_rotation
    else:
        if not node.visible or node.locked:
            return None
        x, y, w, h = node.x, node.y, node.width, node.height
        rot = node.transform.rotation

    lpx, lpy = _to_local_unrotated(px, py, x, y, w, h, rot)
    margin = 5.0
    corners = {
        "nw": (x - margin, y - margin),
        "ne": (x + w + margin, y - margin),
        "sw": (x - margin, y + h + margin),
        "se": (x + w + margin, y + h + margin),
    }
    for handle, (hx, hy) in corners.items():
        if abs(lpx - hx) <= tolerance and abs(lpy - hy) <= tolerance:
            return handle

    edge_tol = 7.0
    pad = min(10.0, w / 4.0)
    vpad = min(10.0, h / 4.0)
    if (x + pad) <= lpx <= (x + w - pad):
        if abs(lpy - (y - margin)) <= edge_tol or abs(lpy - y) <= edge_tol:
            return "n"
        if abs(lpy - (y + h + margin)) <= edge_tol or abs(lpy - (y + h)) <= edge_tol:
            return "s"
    if (y + vpad) <= lpy <= (y + h - vpad):
        if abs(lpx - (x - margin)) <= edge_tol or abs(lpx - x) <= edge_tol:
            return "w"
        if abs(lpx - (x + w + margin)) <= edge_tol or abs(lpx - (x + w)) <= edge_tol:
            return "e"

    return None


def hit_test_rotation_handle(
    node: SceneNode,
    px: float,
    py: float,
    tolerance: float = 14.0,
    bounds: Optional[ResolvedBounds] = None,
) -> bool:
    """Return True if (px, py) is over the top-center handle or outer corner rotation zones."""
    if node.type in {NodeType.LINE, NodeType.ARROW}:
        return False
    if bounds is not None:
        if not bounds.effective_visible or bounds.effective_locked:
            return False
        x, y, w, h = bounds.x, bounds.y, bounds.width, bounds.height
        rot = bounds.effective_rotation
    else:
        if not node.visible or node.locked:
            return False
        x, y, w, h = node.x, node.y, node.width, node.height
        rot = node.transform.rotation

    lpx, lpy = _to_local_unrotated(px, py, x, y, w, h, rot)

    # Top-center rotation handle
    hx = x + w / 2.0
    hy = y - 26.0
    if math.hypot(lpx - hx, lpy - hy) <= tolerance:
        return True

    # Figma-style outer corner rotation zones (outside shape interior, 10px..28px from corner)
    outside_box = lpx < x or lpx > x + w or lpy < y or lpy > y + h
    if outside_box:
        margin = 5.0
        corners = [
            (x - margin, y - margin),
            (x + w + margin, y - margin),
            (x - margin, y + h + margin),
            (x + w + margin, y + h + margin),
        ]
        for cx, cy in corners:
            d = math.hypot(lpx - cx, lpy - cy)
            if 10.0 < d <= 28.0:
                return True

    return False


def hit_test_endpoint_handle(
    node: SceneNode,
    px: float,
    py: float,
    tolerance: float = 12.0,
    bounds: Optional[ResolvedBounds] = None,
) -> Optional[str]:
    """Return 'p1' or 'p2' if (px, py) is over an endpoint handle of a line or arrow."""
    if node.type not in {NodeType.LINE, NodeType.ARROW}:
        return None
    if bounds is not None:
        if not bounds.effective_visible or bounds.effective_locked:
            return None
        x1, y1 = bounds.x, bounds.y
        w, h = bounds.width, bounds.height
    else:
        if not node.visible or node.locked:
            return None
        x1, y1 = node.x, node.y
        w, h = node.width, node.height

    x2 = node.x2 if node.x2 is not None else x1 + w
    y2 = node.y2 if node.y2 is not None else y1 + h

    if math.hypot(px - x1, py - y1) <= tolerance:
        return "p1"
    if math.hypot(px - x2, py - y2) <= tolerance:
        return "p2"
    return None


def _rect_crosses_border(
    bx1: float, by1: float, bx2: float, by2: float,
    mx1: float, my1: float, mx2: float, my2: float,
) -> bool:
    """Return True if marquee intersects the box AND is not strictly inside its interior."""
    if not (bx2 >= mx1 and bx1 <= mx2 and by2 >= my1 and by1 <= my2):
        return False
    strictly_inside = (mx1 > bx1 and mx2 < bx2 and my1 > by1 and my2 < by2)
    return not strictly_inside


def hit_test_marquee(
    doc: SceneDocument,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    resolved: Optional[dict[str, ResolvedBounds]] = None,
) -> list[SceneNode]:
    """Return nodes intersecting the marquee; parent containers only match if their border is within bounds."""
    mx1, mx2 = min(x1, x2), max(x1, x2)
    my1, my2 = min(y1, y2), max(y1, y2)
    bounds_map = resolved if resolved is not None else resolve_scene_layout(doc)
    hits: list[SceneNode] = []

    for node in doc.nodes.values():
        b = bounds_map.get(node.id)
        if b is not None:
            if not b.effective_visible or b.effective_locked:
                continue
            nx, ny, nw, nh = b.x, b.y, b.width, b.height
        else:
            if not node.visible or node.locked:
                continue
            nx, ny, nw, nh = node.x, node.y, node.width, node.height

        if node.type in {NodeType.LINE, NodeType.ARROW}:
            lx2 = node.x2 if node.x2 is not None else nx + nw
            ly2 = node.y2 if node.y2 is not None else ny + nh
            bx1, bx2 = min(nx, lx2), max(nx, lx2)
            by1, by2 = min(ny, ly2), max(ny, ly2)
        else:
            bx1, bx2 = nx, nx + nw
            by1, by2 = ny, ny + nh

        matched = False
        is_container = (node.type == NodeType.CONTAINER or len(node.children) > 0)
        if is_container:
            matched = _rect_crosses_border(bx1, by1, bx2, by2, mx1, my1, mx2, my2)
        elif bx2 >= mx1 and bx1 <= mx2 and by2 >= my1 and by1 <= my2:
            matched = True

        if matched:
            cx, cy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
            hits.append((math.hypot(cx - x1, cy - y1), node))

    hits.sort(key=lambda pair: pair[0])
    return [node for _, node in hits]


def _point_in_polygon(px: float, py: float, polygon: list[tuple[float, float]]) -> bool:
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


def hit_test_lasso(
    doc: SceneDocument,
    polygon: list[tuple[float, float]],
    resolved: Optional[dict[str, ResolvedBounds]] = None,
) -> list[SceneNode]:
    """Return all visible, unlocked nodes whose center or corners lie inside the lasso polygon."""
    if len(polygon) < 3:
        return []
    bounds_map = resolved if resolved is not None else resolve_scene_layout(doc)
    hits: list[SceneNode] = []

    for node in doc.nodes.values():
        b = bounds_map.get(node.id)
        if b is not None:
            if not b.effective_visible or b.effective_locked:
                continue
            nx, ny, nw, nh = b.x, b.y, b.width, b.height
        else:
            if not node.visible or node.locked:
                continue
            nx, ny, nw, nh = node.x, node.y, node.width, node.height

        if node.type in {NodeType.LINE, NodeType.ARROW}:
            lx2 = node.x2 if node.x2 is not None else nx + nw
            ly2 = node.y2 if node.y2 is not None else ny + nh
            samples = [(nx, ny), ((nx + lx2) / 2.0, (ny + ly2) / 2.0), (lx2, ly2)]
        else:
            samples = [
                (nx + nw / 2.0, ny + nh / 2.0),
                (nx, ny),
                (nx + nw, ny),
                (nx, ny + nh),
                (nx + nw, ny + nh),
            ]

        if any(_point_in_polygon(sx, sy, polygon) for (sx, sy) in samples):
            cx, cy = nx + nw / 2.0, ny + nh / 2.0
            sx0, sy0 = polygon[0]
            hits.append((math.hypot(cx - sx0, cy - sy0), node))

    hits.sort(key=lambda pair: pair[0])
    return [node for _, node in hits]
