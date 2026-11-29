from __future__ import annotations

from dataclasses import dataclass

from src.scene.models import LayoutConfig, NodeType, SceneDocument, SceneNode


@dataclass(frozen=True)
class ResolvedBounds:
    x: float
    y: float
    width: float
    height: float
    effective_visible: bool
    effective_locked: bool
    effective_opacity: float
    layer_order: int


def compute_container_children_positions(
    doc: SceneDocument,
    container: SceneNode,
    parent_x: float,
    parent_y: float,
) -> dict[str, tuple[float, float, float, float]]:
    """Compute Flexbox-inspired (x, y, width, height) for direct children of a container."""
    layout = container.layout or LayoutConfig()
    pad = layout.padding
    gap = layout.gap
    inner_x = parent_x + pad
    inner_y = parent_y + pad
    inner_w = max(0.0, container.width - 2.0 * pad)
    inner_h = max(0.0, container.height - 2.0 * pad)

    children = [doc.nodes[cid] for cid in container.children if cid in doc.nodes]
    if not children:
        return {}

    is_row = layout.direction == "row"
    main_avail = inner_w if is_row else inner_h
    cross_avail = inner_h if is_row else inner_w

    total_main = sum(c.width if is_row else c.height for c in children)
    total_gaps = gap * max(0, len(children) - 1)
    free_main = max(0.0, main_avail - total_main - total_gaps)

    cursor = 0.0
    effective_gap = gap
    if layout.justify == "center":
        cursor = free_main / 2.0
    elif layout.justify == "end":
        cursor = free_main
    elif layout.justify == "space-between" and len(children) > 1:
        effective_gap = gap + free_main / (len(children) - 1)

    result: dict[str, tuple[float, float, float, float]] = {}
    for child in children:
        cw = child.width
        ch = child.height
        if layout.align == "stretch":
            if is_row:
                ch = cross_avail
            else:
                cw = cross_avail

        child_main = cw if is_row else ch
        child_cross = ch if is_row else cw
        cross_offset = 0.0
        if layout.align == "center":
            cross_offset = max(0.0, (cross_avail - child_cross) / 2.0)
        elif layout.align == "end":
            cross_offset = max(0.0, cross_avail - child_cross)

        if is_row:
            cx = inner_x + cursor
            cy = inner_y + cross_offset
        else:
            cx = inner_x + cross_offset
            cy = inner_y + cursor

        result[child.id] = (cx, cy, cw, ch)
        cursor += child_main + effective_gap

    return result


def resolve_scene_layout(doc: SceneDocument) -> dict[str, ResolvedBounds]:
    """Resolve world coordinates, visibility, locking, and layer order for all nodes."""
    layer_map = {layer.id: layer for layer in doc.layers}
    resolved: dict[str, ResolvedBounds] = {}
    layout_overrides: dict[str, tuple[float, float, float, float]] = {}

    def _visit(
        node: SceneNode,
        parent_x: float,
        parent_y: float,
        parent_visible: bool,
        parent_locked: bool,
        parent_opacity: float,
    ) -> None:
        layer = layer_map.get(node.layer_id)
        layer_order = layer.order if layer else 0
        layer_visible = layer.visible if layer else True
        layer_locked = layer.locked if layer else False

        if node.id in layout_overrides:
            lx, ly, lw, lh = layout_overrides[node.id]
            wx = lx + node.transform.tx
            wy = ly + node.transform.ty
            ww, wh = lw, lh
        else:
            wx = parent_x + node.x + node.transform.tx
            wy = parent_y + node.y + node.transform.ty
            ww = node.width * node.transform.scale_x
            wh = node.height * node.transform.scale_y

        eff_vis = parent_visible and layer_visible and node.visible
        eff_lock = parent_locked or layer_locked or node.locked
        eff_op = max(0.0, min(1.0, parent_opacity * node.style.opacity))

        resolved[node.id] = ResolvedBounds(
            x=wx,
            y=wy,
            width=ww,
            height=wh,
            effective_visible=eff_vis,
            effective_locked=eff_lock,
            effective_opacity=eff_op,
            layer_order=layer_order,
        )

        if node.type == NodeType.CONTAINER and node.layout is not None:
            child_boxes = compute_container_children_positions(doc, node, wx, wy)
            layout_overrides.update(child_boxes)

        for cid in node.children:
            child = doc.nodes.get(cid)
            if child is not None and child.id not in resolved:
                _visit(child, wx, wy, eff_vis, eff_lock, eff_op)

    # Visit root nodes first in layer/z order
    roots = [n for n in doc.nodes.values() if not n.parent_id or n.parent_id not in doc.nodes]
    roots.sort(key=lambda n: (layer_map[n.layer_id].order if n.layer_id in layer_map else 0, n.z_index))
    for root in roots:
        _visit(root, 0.0, 0.0, True, False, 1.0)

    return resolved
