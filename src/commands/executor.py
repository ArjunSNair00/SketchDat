from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from src.commands.context import ContextManager, normalize_color
from src.commands.intents import (
    IntentAction,
    IntentBatch,
    ParsedIntent,
    SemanticPosition,
    TargetKind,
    TargetRef,
)
from src.scene.connectors import compute_connector_pairs
from src.scene.history import HistoryManager
from src.scene.layout import ResolvedBounds, resolve_scene_layout
from src.scene.models import (
    Connector,
    ConnectorStyle,
    LayoutConfig,
    NodeType,
    SceneDocument,
    SceneNode,
    Style,
    model_from_dict,
    model_to_dict,
    new_id,
)
from src.scene.operations import (
    AttachChildOp,
    CreateConnectorOp,
    CreateNodeOp,
    DeleteNodeOp,
    OperationError,
    UpdateNodeOp,
    UpdateStyleOp,
    apply_operation,
)


@dataclass
class ExecutionResult:
    success: bool
    message: str
    needs_clarification: bool = False
    clarification_prompt: str = ""
    clarification_options: list[str] = field(default_factory=list)
    created_node_ids: list[str] = field(default_factory=list)
    created_connector_ids: list[str] = field(default_factory=list)
    tool_switch: Optional[str] = None
    doc: Optional[SceneDocument] = None


def _semantic_xy(
    pos: SemanticPosition,
    w: float,
    h: float,
    overlay_w: float,
    overlay_h: float,
    margin: float = 48.0,
) -> tuple[float, float]:
    if pos in {SemanticPosition.TOP_LEFT, SemanticPosition.CENTER_LEFT, SemanticPosition.BOTTOM_LEFT}:
        x = margin
    elif pos in {SemanticPosition.TOP_RIGHT, SemanticPosition.CENTER_RIGHT, SemanticPosition.BOTTOM_RIGHT}:
        x = max(margin, overlay_w - w - margin)
    else:
        x = max(margin, (overlay_w - w) / 2.0)

    if pos in {SemanticPosition.TOP_LEFT, SemanticPosition.TOP_CENTER, SemanticPosition.TOP_RIGHT}:
        y = margin
    elif pos in {SemanticPosition.BOTTOM_LEFT, SemanticPosition.BOTTOM_CENTER, SemanticPosition.BOTTOM_RIGHT}:
        y = max(margin, overlay_h - h - margin - 96.0)
    else:
        y = max(margin, (overlay_h - h) / 2.0)

    return round(x, 1), round(y, 1)


def _default_dimensions(node_type: NodeType, intent: ParsedIntent) -> tuple[float, float]:
    if node_type == NodeType.TEXT:
        return intent.width or 180.0, intent.height or 44.0
    if node_type in {NodeType.LINE, NodeType.ARROW}:
        return intent.width or 180.0, intent.height or 0.0
    if node_type == NodeType.CONTAINER:
        return intent.width or 320.0, intent.height or 220.0
    return intent.width or 160.0, intent.height or 100.0


class CommandExecutor:
    """Translates validated IntentBatch objects into atomic SceneController/HistoryManager transactions."""

    def execute_batch(
        self,
        batch: IntentBatch,
        doc: SceneDocument,
        history: HistoryManager,
        context: ContextManager,
        overlay_width: float = 1280.0,
        overlay_height: float = 720.0,
        default_color: str = "#38BDF8",
    ) -> ExecutionResult:
        if batch.error:
            return ExecutionResult(success=False, message=batch.error, doc=doc)

        if batch.needs_clarification:
            context.pending_command_text = batch.raw_text
            prompt = batch.clarification_prompt or "Could you clarify what you want to do?"
            return ExecutionResult(
                success=False,
                message=prompt,
                needs_clarification=True,
                clarification_prompt=prompt,
                clarification_options=list(batch.clarification_options),
                doc=doc,
            )

        if not batch.intents:
            return ExecutionResult(success=False, message="No actionable intents found.", doc=doc)

        if len(batch.intents) == 1 and batch.intents[0].action == IntentAction.TOOL_SWITCH:
            tool = batch.intents[0].tool_name or ""
            return ExecutionResult(
                success=True,
                message=f"Switched tool to {tool}.",
                tool_switch=tool,
                doc=doc,
            )

        before = history.snapshot(doc)
        created_nodes: list[str] = []
        created_conns: list[str] = []
        summaries: list[str] = []

        try:
            for intent in batch.intents:
                resolved = resolve_scene_layout(doc)
                step_res = self._execute_single(
                    intent=intent,
                    doc=doc,
                    resolved=resolved,
                    context=context,
                    overlay_width=overlay_width,
                    overlay_height=overlay_height,
                    default_color=default_color,
                )
                if step_res.needs_clarification:
                    restored = model_from_dict(SceneDocument, before)
                    context.pending_command_text = batch.raw_text
                    return ExecutionResult(
                        success=False,
                        message=step_res.clarification_prompt,
                        needs_clarification=True,
                        clarification_prompt=step_res.clarification_prompt,
                        clarification_options=step_res.clarification_options,
                        doc=restored,
                    )
                if not step_res.success:
                    restored = model_from_dict(SceneDocument, before)
                    return ExecutionResult(success=False, message=step_res.message, doc=restored)

                created_nodes.extend(step_res.created_node_ids)
                created_conns.extend(step_res.created_connector_ids)
                if step_res.message:
                    summaries.append(step_res.message)

        except OperationError as exc:
            restored = model_from_dict(SceneDocument, before)
            return ExecutionResult(success=False, message=f"Operation failed: {exc}", doc=restored)

        context.pending_command_text = None
        after = history.snapshot(doc)
        tx_label = summaries[0] if len(summaries) == 1 else f"NL Command ({len(batch.intents)} ops)"
        history.record(tx_label[:64], before, after)

        return ExecutionResult(
            success=True,
            message=" ".join(summaries) if summaries else "Command executed.",
            created_node_ids=created_nodes,
            created_connector_ids=created_conns,
            doc=doc,
        )

    def _execute_single(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
        overlay_width: float,
        overlay_height: float,
        default_color: str,
    ) -> ExecutionResult:
        act = intent.action

        if act == IntentAction.CREATE_SHAPE:
            return self._do_create_shape(intent, doc, resolved, context, overlay_width, overlay_height, default_color)
        if act == IntentAction.CREATE_DIAGRAM:
            return self._do_create_diagram(intent, doc, context, overlay_width, overlay_height, default_color)
        if act == IntentAction.MOVE:
            return self._do_move(intent, doc, resolved, context, overlay_width, overlay_height)
        if act == IntentAction.RESIZE:
            return self._do_resize(intent, doc, resolved, context)
        if act == IntentAction.STYLE:
            return self._do_style(intent, doc, resolved, context)
        if act == IntentAction.EDIT_TEXT:
            return self._do_edit_text(intent, doc, resolved, context)
        if act == IntentAction.CONNECT:
            return self._do_connect(intent, doc, resolved, context, default_color)
        if act == IntentAction.GROUP:
            return self._do_group(intent, doc, resolved, context)
        if act == IntentAction.ALIGN:
            return self._do_align(intent, doc, resolved, context)
        if act == IntentAction.DELETE:
            return self._do_delete(intent, doc, resolved, context)
        if act == IntentAction.DUPLICATE:
            return self._do_duplicate(intent, doc, resolved, context)

        return ExecutionResult(success=False, message=f"Unsupported action: {act.value}")

    def _do_create_shape(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
        overlay_width: float,
        overlay_height: float,
        default_color: str,
    ) -> ExecutionResult:
        raw_type = (intent.node_type or "rectangle").lower()
        if raw_type not in {t.value for t in NodeType}:
            return ExecutionResult(success=False, message=f"Unknown shape type: '{raw_type}'.")
        node_type = NodeType(raw_type)
        w, h = _default_dimensions(node_type, intent)

        parent_id: Optional[str] = None
        x: float
        y: float

        if intent.x is not None and intent.y is not None:
            x, y = float(intent.x), float(intent.y)
        elif intent.relative_placement is not None:
            rel = intent.relative_placement
            res = context.resolve_target(rel.anchor, doc, resolved, allow_multiple=False)
            if res.ambiguous:
                return ExecutionResult(
                    success=False,
                    message=res.clarification_prompt or "Ambiguous anchor.",
                    needs_clarification=True,
                    clarification_prompt=res.clarification_prompt or "Which shape did you mean?",
                    clarification_options=res.options,
                )
            if res.error or not res.nodes:
                return ExecutionResult(success=False, message=res.error or "Anchor shape not found.")
            anchor = res.nodes[0]
            ab = resolved.get(anchor.id)
            ax = ab.x if ab else anchor.x
            ay = ab.y if ab else anchor.y
            aw = ab.width if ab else anchor.width
            ah = ab.height if ab else anchor.height
            gap = rel.gap

            if rel.relation == "above":
                x = ax + (aw - w) / 2.0
                y = ay - h - gap
            elif rel.relation == "below":
                x = ax + (aw - w) / 2.0
                y = ay + ah + gap
            elif rel.relation == "left_of":
                x = ax - w - gap
                y = ay + (ah - h) / 2.0
            elif rel.relation == "right_of":
                x = ax + aw + gap
                y = ay + (ah - h) / 2.0
            else:  # inside
                if anchor.type == NodeType.CONTAINER:
                    parent_id = anchor.id
                    x = max(12.0, (aw - w) / 2.0)
                    y = max(12.0, (ah - h) / 2.0)
                else:
                    x = ax + (aw - w) / 2.0
                    y = ay + (ah - h) / 2.0
        elif intent.semantic_position is not None:
            x, y = _semantic_xy(intent.semantic_position, w, h, overlay_width, overlay_height)
        else:
            x, y = _semantic_xy(SemanticPosition.CENTER, w, h, overlay_width, overlay_height)

        stroke = normalize_color(intent.style.stroke_color) or default_color
        fill = normalize_color(intent.style.fill_color) or (
            "#0F172A" if node_type == NodeType.CONTAINER else "transparent"
        )
        style = Style(
            stroke_color=stroke,
            fill_color=fill,
            stroke_width=intent.style.stroke_width if intent.style.stroke_width is not None else 3.0,
            opacity=intent.style.opacity if intent.style.opacity is not None else 1.0,
            dashed=bool(intent.style.dashed) if intent.style.dashed is not None else False,
            font_size=intent.style.font_size if intent.style.font_size is not None else 16.0,
            text_color=normalize_color(intent.style.text_color) or "#F8FAFC",
        )
        label_base = intent.text or node_type.value.capitalize()
        node = SceneNode(
            id=new_id(node_type.value),
            type=node_type,
            label=label_base,
            layer_id="content",
            parent_id=parent_id,
            x=round(x, 1),
            y=round(y, 1),
            width=w,
            height=h,
            x2=round(x + w, 1) if node_type in {NodeType.LINE, NodeType.ARROW} else None,
            y2=round(y + h, 1) if node_type in {NodeType.LINE, NodeType.ARROW} else None,
            z_index=doc.next_z_index(),
            style=style,
            text=intent.text or "",
            layout=LayoutConfig() if node_type == NodeType.CONTAINER else None,
        )
        apply_operation(doc, CreateNodeOp(node=node))
        doc.set_selection([node.id])
        context.record_created(node.id)
        return ExecutionResult(
            success=True,
            message=f"Created {node_type.value} '{node.label}'.",
            created_node_ids=[node.id],
        )

    def _do_create_diagram(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        context: ContextManager,
        overlay_width: float,
        overlay_height: float,
        default_color: str,
    ) -> ExecutionResult:
        labels = intent.labels or ["Step 1", "Step 2", "Step 3"]
        box_w, box_h, gap = 150.0, 72.0, 56.0
        total_w = len(labels) * box_w + max(0, len(labels) - 1) * gap
        start_x, start_y = _semantic_xy(
            intent.semantic_position or SemanticPosition.CENTER,
            total_w,
            box_h,
            overlay_width,
            overlay_height,
        )
        stroke = normalize_color(intent.style.stroke_color) or default_color
        created_nodes: list[str] = []
        created_conns: list[str] = []
        z_cursor = doc.next_z_index()

        for idx, lbl in enumerate(labels):
            nx = round(start_x + idx * (box_w + gap), 1)
            node = SceneNode(
                id=new_id("rectangle"),
                type=NodeType.RECTANGLE,
                label=lbl,
                layer_id="content",
                x=nx,
                y=start_y,
                width=box_w,
                height=box_h,
                z_index=z_cursor,
                style=Style(stroke_color=stroke, fill_color="#0F172A"),
                text=lbl,
            )
            z_cursor += 1
            apply_operation(doc, CreateNodeOp(node=node))
            created_nodes.append(node.id)
            context.record_created(node.id)

        for i in range(len(created_nodes) - 1):
            conn = Connector(
                id=new_id("conn"),
                source_id=created_nodes[i],
                target_id=created_nodes[i + 1],
                connector_style=ConnectorStyle.STRAIGHT,
                arrowhead=True,
                stroke_color=stroke,
                stroke_width=2.5,
                z_index=z_cursor,
            )
            z_cursor += 1
            apply_operation(doc, CreateConnectorOp(connector=conn))
            created_conns.append(conn.id)

        doc.set_selection(created_nodes)
        return ExecutionResult(
            success=True,
            message=f"Created {len(created_nodes)}-step diagram.",
            created_node_ids=created_nodes,
            created_connector_ids=created_conns,
        )

    def _do_move(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
        overlay_width: float,
        overlay_height: float,
    ) -> ExecutionResult:
        allow_multi = intent.target is not None and intent.target.kind in {TargetKind.ALL, TargetKind.SELECTION}
        res = context.resolve_target(intent.target, doc, resolved, allow_multiple=allow_multi)
        if res.ambiguous:
            return ExecutionResult(
                success=False,
                message=res.clarification_prompt or "Ambiguous target.",
                needs_clarification=True,
                clarification_prompt=res.clarification_prompt or "Which shape did you mean?",
                clarification_options=res.options,
            )
        if res.error or not res.nodes:
            return ExecutionResult(success=False, message=res.error or "No target to move.")

        nodes = res.nodes
        if intent.semantic_position is not None:
            min_x = min(resolved[n.id].x if n.id in resolved else n.x for n in nodes)
            min_y = min(resolved[n.id].y if n.id in resolved else n.y for n in nodes)
            max_x = max((resolved[n.id].x + resolved[n.id].width) if n.id in resolved else (n.x + n.width) for n in nodes)
            max_y = max((resolved[n.id].y + resolved[n.id].height) if n.id in resolved else (n.y + n.height) for n in nodes)
            tx, ty = _semantic_xy(intent.semantic_position, max_x - min_x, max_y - min_y, overlay_width, overlay_height)
            dx, dy = tx - min_x, ty - min_y
        elif intent.x is not None and intent.y is not None:
            lead = nodes[0]
            lb = resolved.get(lead.id)
            lx = lb.x if lb else lead.x
            ly = lb.y if lb else lead.y
            dx, dy = float(intent.x) - lx, float(intent.y) - ly
        else:
            dx = float(intent.dx or 0.0)
            dy = float(intent.dy or 0.0)

        for n in nodes:
            updates: dict[str, Any] = {"x": round(n.x + dx, 1), "y": round(n.y + dy, 1)}
            if n.x2 is not None:
                updates["x2"] = round(n.x2 + dx, 1)
            if n.y2 is not None:
                updates["y2"] = round(n.y2 + dy, 1)
            if n.type == NodeType.FREEHAND and n.points:
                updates["points"] = [(px + dx, py + dy) for (px, py) in n.points]
            apply_operation(doc, UpdateNodeOp(node_id=n.id, updates=updates))

        context.record_referenced([n.id for n in nodes])
        return ExecutionResult(success=True, message=f"Moved {len(nodes)} shape(s).")

    def _do_resize(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
    ) -> ExecutionResult:
        allow_multi = intent.target is not None and intent.target.kind in {TargetKind.ALL, TargetKind.SELECTION}
        res = context.resolve_target(intent.target, doc, resolved, allow_multiple=allow_multi)
        if res.ambiguous:
            return ExecutionResult(
                success=False,
                message=res.clarification_prompt or "Ambiguous target.",
                needs_clarification=True,
                clarification_prompt=res.clarification_prompt or "Which shape did you mean?",
                clarification_options=res.options,
            )
        if res.error or not res.nodes:
            return ExecutionResult(success=False, message=res.error or "No target to resize.")

        for n in res.nodes:
            if intent.width is not None and intent.height is not None:
                nw, nh = max(24.0, float(intent.width)), max(24.0, float(intent.height))
            else:
                factor = float(intent.scale_factor or 1.25)
                nw = max(24.0, round(n.width * factor, 1))
                nh = max(24.0, round(n.height * factor, 1))
            apply_operation(doc, UpdateNodeOp(node_id=n.id, updates={"width": nw, "height": nh}))

        context.record_referenced([n.id for n in res.nodes])
        return ExecutionResult(success=True, message=f"Resized {len(res.nodes)} shape(s).")

    def _do_style(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
    ) -> ExecutionResult:
        allow_multi = intent.target is not None and intent.target.kind in {TargetKind.ALL, TargetKind.SELECTION}
        res = context.resolve_target(intent.target, doc, resolved, allow_multiple=allow_multi)
        if res.ambiguous:
            return ExecutionResult(
                success=False,
                message=res.clarification_prompt or "Ambiguous target.",
                needs_clarification=True,
                clarification_prompt=res.clarification_prompt or "Which shape did you mean?",
                clarification_options=res.options,
            )
        if res.error or not res.nodes:
            return ExecutionResult(success=False, message=res.error or "No target to style.")

        updates: dict[str, Any] = {}
        if intent.style.stroke_color is not None:
            c = normalize_color(intent.style.stroke_color)
            if c:
                updates["stroke_color"] = c
        if intent.style.fill_color is not None:
            c = normalize_color(intent.style.fill_color)
            if c:
                updates["fill_color"] = c
        if intent.style.stroke_width is not None:
            updates["stroke_width"] = intent.style.stroke_width
        if intent.style.opacity is not None:
            updates["opacity"] = intent.style.opacity
        if intent.style.dashed is not None:
            updates["dashed"] = intent.style.dashed
        if intent.style.font_size is not None:
            updates["font_size"] = intent.style.font_size
        if intent.style.text_color is not None:
            c = normalize_color(intent.style.text_color)
            if c:
                updates["text_color"] = c

        if not updates:
            return ExecutionResult(success=False, message="No valid style properties specified.")

        for n in res.nodes:
            apply_operation(doc, UpdateStyleOp(node_id=n.id, style_updates=updates))

        context.record_referenced([n.id for n in res.nodes])
        return ExecutionResult(success=True, message=f"Styled {len(res.nodes)} shape(s).")

    def _do_edit_text(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
    ) -> ExecutionResult:
        res = context.resolve_target(intent.target, doc, resolved, allow_multiple=False)
        if res.ambiguous:
            return ExecutionResult(
                success=False,
                message=res.clarification_prompt or "Ambiguous target.",
                needs_clarification=True,
                clarification_prompt=res.clarification_prompt or "Which shape did you mean?",
                clarification_options=res.options,
            )
        if res.error or not res.nodes:
            return ExecutionResult(success=False, message=res.error or "No target to rename.")

        n = res.nodes[0]
        new_text = intent.text or ""
        apply_operation(doc, UpdateNodeOp(node_id=n.id, updates={"text": new_text, "label": new_text or n.label}))
        context.record_referenced([n.id])
        return ExecutionResult(success=True, message=f"Updated text to '{new_text}'.")

    def _do_connect(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
        default_color: str,
    ) -> ExecutionResult:
        stroke = normalize_color(intent.style.stroke_color) or default_color
        dashed = bool(intent.style.dashed)
        created_conns: list[str] = []

        if intent.secondary_target is not None:
            r_src = context.resolve_target(intent.target, doc, resolved, allow_multiple=False)
            if r_src.ambiguous:
                return ExecutionResult(
                    success=False,
                    message=r_src.clarification_prompt or "Ambiguous source shape.",
                    needs_clarification=True,
                    clarification_prompt=r_src.clarification_prompt or "Which source shape?",
                    clarification_options=r_src.options,
                )
            if r_src.error or not r_src.nodes:
                return ExecutionResult(success=False, message=r_src.error or "Source shape not found.")

            r_dst = context.resolve_target(intent.secondary_target, doc, resolved, allow_multiple=False)
            if r_dst.ambiguous:
                return ExecutionResult(
                    success=False,
                    message=r_dst.clarification_prompt or "Ambiguous target shape.",
                    needs_clarification=True,
                    clarification_prompt=r_dst.clarification_prompt or "Which target shape?",
                    clarification_options=r_dst.options,
                )
            if r_dst.error or not r_dst.nodes:
                return ExecutionResult(success=False, message=r_dst.error or "Target shape not found.")

            src, dst = r_src.nodes[0], r_dst.nodes[0]
            if src.id == dst.id:
                return ExecutionResult(success=False, message="Cannot connect a shape to itself.")
            pairs = [(src.id, dst.id)]
        else:
            allow_multi = intent.target is not None and intent.target.kind in {TargetKind.ALL, TargetKind.SELECTION}
            res = context.resolve_target(intent.target, doc, resolved, allow_multiple=allow_multi)
            if res.error or len(res.nodes) < 2:
                return ExecutionResult(success=False, message="Select or specify at least 2 shapes to connect.")
            pairs = compute_connector_pairs([n.id for n in res.nodes], resolved, doc.nodes)

        z_cursor = doc.next_z_index()
        for src_id, dst_id in pairs:
            conn = Connector(
                id=new_id("conn"),
                source_id=src_id,
                target_id=dst_id,
                connector_style=ConnectorStyle.STRAIGHT,
                arrowhead=intent.arrowhead,
                stroke_color=stroke,
                stroke_width=2.5,
                dashed=dashed,
                z_index=z_cursor,
            )
            z_cursor += 1
            apply_operation(doc, CreateConnectorOp(connector=conn))
            created_conns.append(conn.id)

        return ExecutionResult(
            success=True,
            message=f"Connected {len(created_conns)} connector(s).",
            created_connector_ids=created_conns,
        )

    def _do_group(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
    ) -> ExecutionResult:
        allow_multi = intent.target is not None and intent.target.kind in {TargetKind.ALL, TargetKind.SELECTION}
        res = context.resolve_target(intent.target, doc, resolved, allow_multiple=allow_multi)
        if res.error or len(res.nodes) < 2:
            return ExecutionResult(success=False, message="Select at least 2 shapes to group.")
        nodes = [n for n in res.nodes if not n.parent_id]
        if len(nodes) < 2:
            nodes = res.nodes

        min_x = min(resolved[n.id].x if n.id in resolved else n.x for n in nodes)
        min_y = min(resolved[n.id].y if n.id in resolved else n.y for n in nodes)
        max_x = max((resolved[n.id].x + resolved[n.id].width) if n.id in resolved else (n.x + n.width) for n in nodes)
        max_y = max((resolved[n.id].y + resolved[n.id].height) if n.id in resolved else (n.y + n.height) for n in nodes)
        pad = 20.0
        container = SceneNode(
            id=new_id("container"),
            type=NodeType.CONTAINER,
            label="Group",
            layer_id="content",
            x=round(min_x - pad, 1),
            y=round(min_y - pad, 1),
            width=round((max_x - min_x) + pad * 2, 1),
            height=round((max_y - min_y) + pad * 2, 1),
            z_index=doc.next_z_index(),
            style=Style(stroke_color="#64748B", fill_color="#0F172A", opacity=0.85),
            layout=LayoutConfig(direction=intent.alignment or "row", gap=16.0, padding=16.0),
        )
        apply_operation(doc, CreateNodeOp(node=container))
        for n in nodes:
            apply_operation(doc, AttachChildOp(parent_id=container.id, child_id=n.id))
        doc.set_selection([container.id])
        context.record_created(container.id)
        return ExecutionResult(
            success=True,
            message=f"Grouped {len(nodes)} shape(s) into container.",
            created_node_ids=[container.id],
        )

    def _do_align(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
    ) -> ExecutionResult:
        allow_multi = intent.target is not None and intent.target.kind in {TargetKind.ALL, TargetKind.SELECTION}
        res = context.resolve_target(intent.target, doc, resolved, allow_multiple=allow_multi)
        if res.error or not res.nodes:
            return ExecutionResult(success=False, message=res.error or "No shapes to align.")
        nodes = res.nodes
        align = intent.alignment or "grid"

        if align == "grid":
            grid = 40.0
            for n in nodes:
                sx = round(n.x / grid) * grid
                sy = round(n.y / grid) * grid
                apply_operation(doc, UpdateNodeOp(node_id=n.id, updates={"x": sx, "y": sy}))
            return ExecutionResult(success=True, message=f"Aligned {len(nodes)} shape(s) to grid.")

        if len(nodes) < 2:
            return ExecutionResult(success=False, message="Select at least 2 shapes to align.")

        min_x = min(n.x for n in nodes)
        min_y = min(n.y for n in nodes)
        max_x = max(n.x + n.width for n in nodes)
        max_y = max(n.y + n.height for n in nodes)
        mid_x = (min_x + max_x) / 2.0

        for n in nodes:
            if align == "left":
                apply_operation(doc, UpdateNodeOp(node_id=n.id, updates={"x": min_x}))
            elif align == "right":
                apply_operation(doc, UpdateNodeOp(node_id=n.id, updates={"x": max_x - n.width}))
            elif align == "center":
                apply_operation(doc, UpdateNodeOp(node_id=n.id, updates={"x": round(mid_x - n.width / 2.0, 1)}))
            elif align == "top":
                apply_operation(doc, UpdateNodeOp(node_id=n.id, updates={"y": min_y}))
            elif align == "bottom":
                apply_operation(doc, UpdateNodeOp(node_id=n.id, updates={"y": max_y - n.height}))

        context.record_referenced([n.id for n in nodes])
        return ExecutionResult(success=True, message=f"Aligned {len(nodes)} shape(s) ({align}).")

    def _do_delete(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
    ) -> ExecutionResult:
        allow_multi = intent.target is not None and intent.target.kind in {TargetKind.ALL, TargetKind.SELECTION}
        res = context.resolve_target(intent.target, doc, resolved, allow_multiple=allow_multi)
        if res.ambiguous:
            return ExecutionResult(
                success=False,
                message=res.clarification_prompt or "Ambiguous target.",
                needs_clarification=True,
                clarification_prompt=res.clarification_prompt or "Which shape did you mean?",
                clarification_options=res.options,
            )
        if res.error or not res.nodes:
            return ExecutionResult(success=False, message=res.error or "Nothing to delete.")

        count = 0
        for n in res.nodes:
            if n.id in doc.nodes:
                apply_operation(doc, DeleteNodeOp(node_id=n.id))
                count += 1
        doc.set_selection([])
        return ExecutionResult(success=True, message=f"Deleted {count} shape(s).")

    def _do_duplicate(
        self,
        intent: ParsedIntent,
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        context: ContextManager,
    ) -> ExecutionResult:
        allow_multi = intent.target is not None and intent.target.kind in {TargetKind.ALL, TargetKind.SELECTION}
        res = context.resolve_target(intent.target, doc, resolved, allow_multiple=allow_multi)
        if res.ambiguous:
            return ExecutionResult(
                success=False,
                message=res.clarification_prompt or "Ambiguous target.",
                needs_clarification=True,
                clarification_prompt=res.clarification_prompt or "Which shape did you mean?",
                clarification_options=res.options,
            )
        if res.error or not res.nodes:
            return ExecutionResult(success=False, message=res.error or "Nothing to duplicate.")

        new_ids: list[str] = []
        z_cursor = doc.next_z_index()
        for n in res.nodes:
            data = model_to_dict(n)
            data["id"] = new_id(n.type.value)
            data["parent_id"] = None
            data["children"] = []
            data["x"] = round(n.x + 28.0, 1)
            data["y"] = round(n.y + 28.0, 1)
            data["z_index"] = z_cursor
            z_cursor += 1
            if n.x2 is not None:
                data["x2"] = round(n.x2 + 28.0, 1)
            if n.y2 is not None:
                data["y2"] = round(n.y2 + 28.0, 1)
            clone = model_from_dict(SceneNode, data)
            apply_operation(doc, CreateNodeOp(node=clone))
            new_ids.append(clone.id)
            context.record_created(clone.id)

        doc.set_selection(new_ids)
        return ExecutionResult(
            success=True,
            message=f"Duplicated {len(new_ids)} shape(s).",
            created_node_ids=new_ids,
        )
