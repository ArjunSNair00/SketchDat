from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.commands.intents import TargetKind, TargetRef
from src.scene.layout import ResolvedBounds
from src.scene.models import NodeType, SceneDocument, SceneNode

COLOR_NAME_TO_HEX = {
    "red": "#EF4444",
    "blue": "#38BDF8",
    "green": "#34D399",
    "yellow": "#FACC15",
    "amber": "#FBBF24",
    "orange": "#F97316",
    "pink": "#F472B6",
    "purple": "#A78BFA",
    "violet": "#8B5CF6",
    "indigo": "#818CF8",
    "teal": "#2DD4BF",
    "cyan": "#22D3EE",
    "white": "#F8FAFC",
    "black": "#0F172A",
    "grey": "#94A3B8",
    "gray": "#94A3B8",
    "slate": "#64748B",
}

HEX_TO_COLOR_NAME = {v.lower(): k for k, v in COLOR_NAME_TO_HEX.items()}


def normalize_color(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    low = value.strip().lower()
    if low == "transparent" or low == "none":
        return "transparent"
    if low in COLOR_NAME_TO_HEX:
        return COLOR_NAME_TO_HEX[low]
    if low.startswith("#") and len(low) in {4, 7, 9}:
        return value.strip()
    return None


@dataclass
class ResolutionResult:
    nodes: list[SceneNode] = field(default_factory=list)
    ambiguous: bool = False
    error: Optional[str] = None
    clarification_prompt: Optional[str] = None
    options: list[str] = field(default_factory=list)


class ContextManager:
    """Resolves pronouns, ordinals, color/type queries, and selection references against SceneDocument."""

    def __init__(self) -> None:
        self.recent_node_ids: list[str] = []
        self.last_referenced_id: Optional[str] = None
        self.pending_command_text: Optional[str] = None

    def clear(self) -> None:
        self.recent_node_ids.clear()
        self.last_referenced_id = None
        self.pending_command_text = None

    def record_created(self, node_id: str) -> None:
        if node_id in self.recent_node_ids:
            self.recent_node_ids.remove(node_id)
        self.recent_node_ids.append(node_id)
        self.last_referenced_id = node_id

    def record_referenced(self, node_ids: list[str]) -> None:
        for nid in node_ids:
            if nid in self.recent_node_ids:
                self.recent_node_ids.remove(nid)
            self.recent_node_ids.append(nid)
        if node_ids:
            self.last_referenced_id = node_ids[-1]

    def summary(self, doc: SceneDocument) -> dict:
        return {
            "selected_ids": list(doc.selected_node_ids),
            "last_referenced_id": self.last_referenced_id,
            "recent_ids": list(self.recent_node_ids[-5:]),
            "node_count": len(doc.nodes),
        }

    def resolve_target(
        self,
        ref: Optional[TargetRef],
        doc: SceneDocument,
        resolved: dict[str, ResolvedBounds],
        allow_multiple: bool = False,
    ) -> ResolutionResult:
        if ref is None:
            ref = TargetRef(kind=TargetKind.PRONOUN)

        visible_roots = [
            n for n in doc.nodes.values()
            if n.visible and not n.locked
        ]

        if ref.kind == TargetKind.SELECTION:
            sel = [doc.nodes[nid] for nid in doc.selected_node_ids if nid in doc.nodes]
            if not sel:
                return ResolutionResult(error="No shape is currently selected.")
            return ResolutionResult(nodes=sel)

        if ref.kind == TargetKind.ALL:
            roots = [n for n in visible_roots if not n.parent_id]
            if not roots:
                return ResolutionResult(error="There are no shapes on the canvas.")
            return ResolutionResult(nodes=roots)

        if ref.kind == TargetKind.PRONOUN:
            sel = [doc.nodes[nid] for nid in doc.selected_node_ids if nid in doc.nodes]
            if sel:
                return ResolutionResult(nodes=sel if allow_multiple else [sel[-1]])
            if self.last_referenced_id and self.last_referenced_id in doc.nodes:
                return ResolutionResult(nodes=[doc.nodes[self.last_referenced_id]])
            for nid in reversed(self.recent_node_ids):
                if nid in doc.nodes:
                    return ResolutionResult(nodes=[doc.nodes[nid]])
            if len(visible_roots) == 1:
                return ResolutionResult(nodes=[visible_roots[0]])
            if len(visible_roots) > 1:
                opts = [f"{n.label or n.type.value} ({n.id})" for n in visible_roots[:4]]
                return ResolutionResult(
                    ambiguous=True,
                    clarification_prompt="Which shape did you mean? Select one or specify its name/color.",
                    options=opts,
                )
            return ResolutionResult(error="No shapes exist to target.")

        # TargetKind.QUERY
        candidates = list(visible_roots)
        if ref.node_id:
            exact = doc.nodes.get(ref.node_id)
            if exact:
                return ResolutionResult(nodes=[exact])
            return ResolutionResult(error=f"Shape '{ref.node_id}' not found.")

        if ref.node_type:
            t_norm = ref.node_type.lower()
            if t_norm in {"box", "square", "rect", "rectangle"}:
                candidates = [n for n in candidates if n.type == NodeType.RECTANGLE]
            elif t_norm in {"circle", "oval", "ellipse"}:
                candidates = [n for n in candidates if n.type == NodeType.ELLIPSE]
            elif t_norm in {"shape", "object", "element", "item", "one"}:
                pass
            else:
                candidates = [n for n in candidates if n.type.value == t_norm]

        if ref.color:
            target_hex = normalize_color(ref.color)
            if target_hex:
                candidates = [
                    n for n in candidates
                    if n.style.stroke_color.lower() == target_hex.lower()
                    or n.style.fill_color.lower() == target_hex.lower()
                ]

        if ref.label:
            q = ref.label.lower()
            candidates = [
                n for n in candidates
                if q in n.label.lower() or q in n.text.lower() or q in n.id.lower()
            ]

        if not candidates:
            return ResolutionResult(error="No matching shape found for that description.")

        # Sort spatially (top-to-bottom, left-to-right) for consistent ordinal indexing
        candidates.sort(
            key=lambda n: (
                resolved[n.id].x if n.id in resolved else n.x,
                resolved[n.id].y if n.id in resolved else n.y,
            )
        )

        if ref.ordinal is not None:
            idx = ref.ordinal
            if -len(candidates) <= idx < len(candidates):
                return ResolutionResult(nodes=[candidates[idx]])
            return ResolutionResult(error="Ordinal index out of range for matching shapes.")

        if len(candidates) > 1 and not allow_multiple:
            # Prefer currently selected candidate if exactly one candidate is selected
            sel_set = set(doc.selected_node_ids)
            selected_matches = [n for n in candidates if n.id in sel_set]
            if len(selected_matches) == 1:
                return ResolutionResult(nodes=selected_matches)
            opts = [f"{n.label or n.type.value} ({n.id})" for n in candidates[:4]]
            return ResolutionResult(
                ambiguous=True,
                clarification_prompt=f"Multiple shapes match ({len(candidates)}). Which one did you mean?",
                options=opts,
            )

        return ResolutionResult(nodes=candidates)
