from __future__ import annotations

import math
from typing import Optional

from src.scene.layout import ResolvedBounds, resolve_scene_layout
from src.scene.models import NodeType, SceneDocument, SceneNode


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


def hit_test_node(
    node: SceneNode,
    px: float,
    py: float,
    bounds: Optional[ResolvedBounds] = None,
) -> bool:
    """Geometry-based hit test that ignores pixel alpha so transparent shapes remain selectable."""
    if bounds is not None:
        if not bounds.effective_visible or bounds.effective_locked:
            return False
        x, y, w, h = bounds.x, bounds.y, bounds.width, bounds.height
    else:
        if not node.visible or node.locked:
            return False
        x, y, w, h = node.x, node.y, node.width, node.height

    if node.type in {NodeType.RECTANGLE, NodeType.CONTAINER, NodeType.TEXT, NodeType.SVG}:
        return _point_in_rounded_rect(px, py, x, y, w, h, node.corner_radius)
    if node.type == NodeType.ELLIPSE:
        return _point_in_ellipse(px, py, x, y, w, h)
    if node.type in {NodeType.LINE, NodeType.ARROW}:
        x2 = node.x2 if node.x2 is not None else x + w
        y2 = node.y2 if node.y2 is not None else y + h
        tolerance = max(8.0, node.style.stroke_width / 2.0 + 5.0)
        return _point_to_segment_distance(px, py, x, y, x2, y2) <= tolerance
    if node.type == NodeType.FREEHAND:
        tolerance = max(8.0, node.style.stroke_width / 2.0 + 5.0)
        return _point_near_polyline(px, py, node.points, tolerance)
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
    """Hit test a SceneDocument in reverse (layer_order, z_index) order."""
    bounds_map = resolved if resolved is not None else resolve_scene_layout(doc)
    ordered = sorted(
        doc.nodes.values(),
        key=lambda n: (
            bounds_map[n.id].layer_order if n.id in bounds_map else 0,
            n.z_index,
        ),
        reverse=True,
    )
    for node in ordered:
        b = bounds_map.get(node.id)
        if hit_test_node(node, px, py, bounds=b):
            return node
    return None


def hit_test_resize_handle(
    node: SceneNode,
    px: float,
    py: float,
    tolerance: float = 12.0,
    bounds: Optional[ResolvedBounds] = None,
) -> Optional[str]:
    """Return 'nw', 'ne', 'sw', or 'se' if (px, py) is over a corner resize handle."""
    if node.type in {NodeType.LINE, NodeType.ARROW}:
        return None
    if bounds is not None:
        if not bounds.effective_visible or bounds.effective_locked:
            return None
        x, y, w, h = bounds.x, bounds.y, bounds.width, bounds.height
    else:
        if not node.visible or node.locked:
            return None
        x, y, w, h = node.x, node.y, node.width, node.height

    margin = 5.0
    corners = {
        "nw": (x - margin, y - margin),
        "ne": (x + w + margin, y - margin),
        "sw": (x - margin, y + h + margin),
        "se": (x + w + margin, y + h + margin),
    }
    for handle, (hx, hy) in corners.items():
        if abs(px - hx) <= tolerance and abs(py - hy) <= tolerance:
            return handle
    return None


def hit_test_rotation_handle(
    node: SceneNode,
    px: float,
    py: float,
    tolerance: float = 12.0,
    bounds: Optional[ResolvedBounds] = None,
) -> bool:
    """Return True if (px, py) is over the top-center rotation handle."""
    if node.type in {NodeType.LINE, NodeType.ARROW}:
        return False
    if bounds is not None:
        if not bounds.effective_visible or bounds.effective_locked:
            return False
        x, y, w = bounds.x, bounds.y, bounds.width
    else:
        if not node.visible or node.locked:
            return False
        x, y, w = node.x, node.y, node.width

    hx = x + w / 2.0
    hy = y - 26.0
    return math.hypot(px - hx, py - hy) <= tolerance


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
