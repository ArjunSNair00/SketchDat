from __future__ import annotations

from abc import ABC, abstractmethod
import json
import os
import re
from typing import Any, Optional
import urllib.request

from src.commands.context import COLOR_NAME_TO_HEX
from src.commands.intents import (
    IntentAction,
    IntentBatch,
    ParsedIntent,
    RelativePlacement,
    SemanticPosition,
    StyleParams,
    TargetKind,
    TargetRef,
)
from src.core.logging import get_logger

logger = get_logger("interpreter")

_SEMANTIC_POS_PATTERNS: list[tuple[str, SemanticPosition]] = [
    ("top-left", SemanticPosition.TOP_LEFT),
    ("top left", SemanticPosition.TOP_LEFT),
    ("top-center", SemanticPosition.TOP_CENTER),
    ("top center", SemanticPosition.TOP_CENTER),
    ("top-right", SemanticPosition.TOP_RIGHT),
    ("top right", SemanticPosition.TOP_RIGHT),
    ("center-left", SemanticPosition.CENTER_LEFT),
    ("center left", SemanticPosition.CENTER_LEFT),
    ("center-right", SemanticPosition.CENTER_RIGHT),
    ("center right", SemanticPosition.CENTER_RIGHT),
    ("bottom-left", SemanticPosition.BOTTOM_LEFT),
    ("bottom left", SemanticPosition.BOTTOM_LEFT),
    ("bottom-center", SemanticPosition.BOTTOM_CENTER),
    ("bottom center", SemanticPosition.BOTTOM_CENTER),
    ("bottom-right", SemanticPosition.BOTTOM_RIGHT),
    ("bottom right", SemanticPosition.BOTTOM_RIGHT),
    ("in the center", SemanticPosition.CENTER),
    ("at the center", SemanticPosition.CENTER),
    ("center", SemanticPosition.CENTER),
    ("middle", SemanticPosition.CENTER),
]

_SHAPE_WORDS = {
    "rectangle": "rectangle",
    "rect": "rectangle",
    "box": "rectangle",
    "square": "rectangle",
    "circle": "ellipse",
    "ellipse": "ellipse",
    "oval": "ellipse",
    "line": "line",
    "arrow": "arrow",
    "dotted line": "dotted",
    "dashed line": "dotted",
    "text": "text",
    "title": "text",
    "label": "text",
    "heading": "text",
    "container": "container",
}

_ORDINALS = {
    "first": 0,
    "1st": 0,
    "second": 1,
    "2nd": 1,
    "third": 2,
    "3rd": 2,
    "fourth": 3,
    "4th": 3,
    "last": -1,
}


class CommandInterpreter(ABC):
    """Provider-independent interface for natural-language command interpreters."""

    @abstractmethod
    def interpret(self, text: str, context_summary: dict[str, Any]) -> IntentBatch:
        raise NotImplementedError


def _extract_color(text: str) -> Optional[str]:
    hex_match = re.search(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", text)
    if hex_match:
        return hex_match.group(0)
    low = text.lower()
    for name in COLOR_NAME_TO_HEX:
        if re.search(rf"\b{name}\b", low):
            return name
    return None


def _extract_dimensions(text: str) -> tuple[Optional[float], Optional[float]]:
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\b", text)
    if m:
        return float(m.group(1)), float(m.group(2))
    return None, None


def _extract_coords(text: str) -> tuple[Optional[float], Optional[float]]:
    m = re.search(r"\bat\s*\(?\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)?", text)
    if m:
        return float(m.group(1)), float(m.group(2))
    return None, None


def _extract_semantic_pos(text: str) -> Optional[SemanticPosition]:
    low = text.lower()
    for phrase, pos in _SEMANTIC_POS_PATTERNS:
        if phrase in low:
            return pos
    return None


def _extract_quoted_text(text: str) -> Optional[str]:
    m = re.search(r'["\']([^"\']+)["\']', text)
    if m:
        return m.group(1)
    return None


def _parse_target_phrase(phrase: str) -> TargetRef:
    low = phrase.strip().lower()
    if any(w in low for w in ("everything", "all shapes", "all objects", "all elements", "all")):
        return TargetRef(kind=TargetKind.ALL)
    if low in {"it", "that", "this", "them", "selected", "the selected"} or "selected" in low:
        return TargetRef(
            kind=TargetKind.SELECTION if "selected" in low or low == "them" else TargetKind.PRONOUN
        )

    ordinal: Optional[int] = None
    for word, idx in _ORDINALS.items():
        if re.search(rf"\b{word}\b", low):
            ordinal = idx
            break

    color = _extract_color(low)
    node_type: Optional[str] = None
    for sw, canonical in _SHAPE_WORDS.items():
        if re.search(rf"\b{re.escape(sw)}\b", low):
            node_type = canonical
            break

    if node_type or color or ordinal is not None:
        return TargetRef(
            kind=TargetKind.QUERY,
            node_type=node_type,
            color=color,
            ordinal=ordinal,
        )

    if re.search(r"\b(it|that|this)\b", low):
        return TargetRef(kind=TargetKind.PRONOUN)

    return TargetRef(kind=TargetKind.QUERY, label=phrase.strip())


class DeterministicInterpreter(CommandInterpreter):
    """Local, zero-dependency rule-based interpreter for common drawing & editing commands."""

    _SIMPLE_TOOLS = {
        "select": "select",
        "selection": "select",
        "draw": "freehand",
        "freehand": "freehand",
        "pen": "freehand",
        "pass": "passthrough",
        "passthrough": "passthrough",
        "pass-through": "passthrough",
        "clear": "clear",
        "deselect": "clear",
        "none": "clear",
        "clear all": "clear_all",
        "clearall": "clear_all",
        "reset": "clear_all",
        "undo": "undo",
        "redo": "redo",
        "hide": "hide",
        "show": "show",
        "toggle": "toggle",
        "rect": "rectangle",
        "rectangle": "rectangle",
        "box": "rectangle",
        "ellipse": "ellipse",
        "circle": "ellipse",
        "line": "line",
        "arrow": "arrow",
        "dotted": "dotted",
        "dashed": "dotted",
        "sound on": "sound_on",
        "unmute": "sound_on",
        "sound off": "sound_off",
        "mute": "sound_off",
        "animations on": "animations_on",
        "animations off": "animations_off",
        "skip": "skip_animation",
        "skip animation": "skip_animation",
        "cancel animation": "cancel_animation",
    }

    def interpret(self, text: str, context_summary: dict[str, Any]) -> IntentBatch:
        cleaned = text.strip()
        if not cleaned:
            return IntentBatch(raw_text=text, error="Empty command.")

        low = cleaned.lower()
        if low in self._SIMPLE_TOOLS:
            return IntentBatch(
                raw_text=cleaned,
                intents=[
                    ParsedIntent(
                        action=IntentAction.TOOL_SWITCH,
                        tool_name=self._SIMPLE_TOOLS[low],
                    )
                ],
            )

        # Split compound clauses ("... and then ...", "... then ...", ";")
        clauses = [
            c.strip()
            for c in re.split(r"\s*(?:;|\band\s+then\b|\bthen\b)\s*", cleaned, flags=re.IGNORECASE)
            if c.strip()
        ]
        # Also split "... and <verb> ..." when clearly two commands
        expanded_clauses: list[str] = []
        verb_pattern = r"\b(?:draw|create|add|make|move|resize|connect|link|delete|remove|duplicate|group|align|put|set)\b"
        for cl in clauses:
            parts = re.split(rf"\s+\band\b\s+(?={verb_pattern})", cl, flags=re.IGNORECASE)
            expanded_clauses.extend([p.strip() for p in parts if p.strip()])

        intents: list[ParsedIntent] = []
        for clause in expanded_clauses:
            parsed = self._parse_clause(clause)
            if parsed is None:
                return IntentBatch(
                    raw_text=cleaned,
                    error=f"Unsupported or unclear instruction: '{clause}'. Try e.g. 'draw a blue rectangle in the center' or 'move it right'.",
                    confidence=0.0,
                )
            intents.append(parsed)

        return IntentBatch(raw_text=cleaned, intents=intents, confidence=0.95)

    def _parse_clause(self, clause: str) -> Optional[ParsedIntent]:
        low = clause.lower().strip()

        # 1. Diagram generation ("create a 3-step flowchart", "create a flowchart with Start, Process, End")
        if "flowchart" in low or "diagram" in low or "grid of boxes" in low:
            labels: list[str] = []
            m_with = re.search(r"\bwith\s+(.+)$", clause, flags=re.IGNORECASE)
            if m_with:
                raw_labels = m_with.group(1)
                labels = [s.strip(" .\"'") for s in re.split(r",|\band\b|->", raw_labels) if s.strip(" .\"'")]
            if not labels:
                m_num = re.search(r"\b(\d+)[\s-]*(?:step|box|boxes|node|nodes)\b", low)
                count = int(m_num.group(1)) if m_num else 3
                count = max(2, min(6, count))
                labels = [f"Step {i + 1}" for i in range(count)]
            color = _extract_color(low)
            return ParsedIntent(
                action=IntentAction.CREATE_DIAGRAM,
                labels=labels,
                style=StyleParams(stroke_color=color) if color else StyleParams(),
                semantic_position=_extract_semantic_pos(low) or SemanticPosition.CENTER,
            )

        # 2. Connect ("connect the first box to the last one", "connect them with an arrow")
        m_conn = re.match(
            r"^(?:connect|link)\s+(.+?)\s+(?:to|and|with)\s+(.+?)(?:\s+(?:with|using|via)\s+(?:an?\s+)?(arrow|dotted\s+line|dashed\s+line|line))?$",
            low,
        )
        if m_conn and not low.startswith("connect them"):
            src_str, dst_str, style_word = m_conn.group(1), m_conn.group(2), m_conn.group(3)
            # Handle "connect A and B with an arrow" where 'with an arrow' was captured in dst_str
            m_tail = re.match(r"^(.+?)\s+(?:with|using|via)\s+(?:an?\s+)?(arrow|dotted\s+line|dashed\s+line|line)$", dst_str)
            if m_tail:
                dst_str = m_tail.group(1)
                style_word = m_tail.group(2)
            arrowhead = (style_word is None) or ("arrow" in style_word)
            dashed = bool(style_word and ("dotted" in style_word or "dashed" in style_word))
            return ParsedIntent(
                action=IntentAction.CONNECT,
                target=_parse_target_phrase(src_str),
                secondary_target=_parse_target_phrase(dst_str),
                arrowhead=arrowhead,
                style=StyleParams(dashed=dashed),
            )
        if low.startswith(("connect ", "link ")):
            arrowhead = "line" not in low or "arrow" in low
            dashed = "dotted" in low or "dashed" in low
            return ParsedIntent(
                action=IntentAction.CONNECT,
                target=TargetRef(kind=TargetKind.SELECTION),
                arrowhead=arrowhead,
                style=StyleParams(dashed=dashed),
            )

        # 3. Group / Align
        if re.match(r"^(?:group)\b", low):
            return ParsedIntent(
                action=IntentAction.GROUP,
                target=TargetRef(kind=TargetKind.SELECTION),
                alignment="column" if "column" in low or "vertical" in low else "row",
            )
        m_align = re.match(r"^(?:align|arrange)\b(.*)$", low)
        if m_align:
            rest = m_align.group(1)
            align_dir = "grid"
            for candidate in ("left", "right", "center", "top", "bottom", "grid"):
                if candidate in rest:
                    align_dir = candidate
                    break
            return ParsedIntent(
                action=IntentAction.ALIGN,
                target=TargetRef(kind=TargetKind.ALL if "all" in rest or "everything" in rest else TargetKind.SELECTION),
                alignment=align_dir,
            )

        # 4. Delete / Duplicate
        m_del = re.match(r"^(?:delete|remove)\s+(.+)$", low)
        if m_del:
            return ParsedIntent(
                action=IntentAction.DELETE,
                target=_parse_target_phrase(m_del.group(1)),
            )
        m_dup = re.match(r"^(?:duplicate|clone|copy)\s+(.+)$", low)
        if m_dup:
            return ParsedIntent(
                action=IntentAction.DUPLICATE,
                target=_parse_target_phrase(m_dup.group(1)),
            )

        # 5. Relative text placement ("put a title 'X' above it", "put a title inside it")
        m_put = re.match(
            r"^(?:put|place|add)\s+(?:a\s+)?(?:title|text|label)\s*(?:['\"]([^'\"]+)['\"])?\s*(above|below|under|inside|in|left of|right of|next to)\s+(.+)$",
            clause,
            flags=re.IGNORECASE,
        )
        if m_put:
            rel_word = m_put.group(2).lower()
            rel_map = {
                "above": "above",
                "below": "below",
                "under": "below",
                "inside": "inside",
                "in": "inside",
                "left of": "left_of",
                "right of": "right_of",
                "next to": "right_of",
            }
            txt_val = m_put.group(1) or _extract_quoted_text(clause) or "Title"
            return ParsedIntent(
                action=IntentAction.CREATE_SHAPE,
                node_type="text",
                text=txt_val,
                relative_placement=RelativePlacement(
                    relation=rel_map.get(rel_word, "above"),
                    anchor=_parse_target_phrase(m_put.group(3)),
                ),
            )

        # 6. Edit text ("set text to 'Hello'", "rename it to 'API'")
        m_txt = re.match(r"^(?:set\s+text(?:\s+of\s+(.+?))?\s+to|rename\s+(.+?)\s+to)\s+(.+)$", clause, flags=re.IGNORECASE)
        if m_txt:
            tgt_raw = m_txt.group(1) or m_txt.group(2) or "it"
            new_txt = _extract_quoted_text(m_txt.group(3)) or m_txt.group(3).strip(" \"'")
            return ParsedIntent(
                action=IntentAction.EDIT_TEXT,
                target=_parse_target_phrase(tgt_raw),
                text=new_txt,
            )

        # 7. Move ("move it right", "move everything upwards", "move that circle to top-left")
        m_move = re.match(r"^(?:move|shift|nudge)\s+(.+?)\s+(?:to\s+(?:the\s+)?)?(upwards?|downwards?|up|down|left|right|top-left|top left|top-right|top right|bottom-left|bottom left|bottom-right|bottom right|center|middle|[-+]?\d+\s*,\s*[-+]?\d+|(?:\d+(?:\.\d+)?\s*(?:px)?\s*(?:up|down|left|right)))$", low)
        if m_move:
            tgt = _parse_target_phrase(m_move.group(1))
            dest = m_move.group(2).strip()
            sem = _extract_semantic_pos(dest)
            cx, cy = _extract_coords("at " + dest)
            if sem:
                return ParsedIntent(action=IntentAction.MOVE, target=tgt, semantic_position=sem)
            if cx is not None and cy is not None:
                return ParsedIntent(action=IntentAction.MOVE, target=tgt, x=cx, y=cy)
            amt_m = re.search(r"(\d+(?:\.\d+)?)", dest)
            amt = float(amt_m.group(1)) if amt_m else 60.0
            dx, dy = 0.0, 0.0
            if "left" in dest:
                dx = -amt
            elif "right" in dest:
                dx = amt
            if "up" in dest:
                dy = -amt
            elif "down" in dest:
                dy = amt
            return ParsedIntent(action=IntentAction.MOVE, target=tgt, dx=dx, dy=dy)

        # 8. Resize ("make it bigger", "resize it to 300x200")
        if re.match(r"^(?:resize|scale|make)\b", low) and any(
            w in low for w in ("bigger", "larger", "smaller", "wider", "taller", "narrower", "shorter")
        ) or re.match(r"^resize\b", low):
            w, h = _extract_dimensions(low)
            tgt = TargetRef(kind=TargetKind.PRONOUN)
            m_t = re.match(r"^(?:resize|scale|make)\s+(.+?)\s+(?:to|bigger|larger|smaller|wider|taller)", low)
            if m_t:
                tgt = _parse_target_phrase(m_t.group(1))
            if w is not None and h is not None:
                return ParsedIntent(action=IntentAction.RESIZE, target=tgt, width=w, height=h)
            scale = 1.25 if any(k in low for k in ("bigger", "larger", "wider", "taller")) else 0.75
            return ParsedIntent(action=IntentAction.RESIZE, target=tgt, scale_factor=scale)

        # 9. Style ("make it blue", "make the outline thicker", "fill it with red", "set opacity to 0.5")
        if re.match(r"^(?:make|change|set|fill|color)\b", low):
            color = _extract_color(low)
            op_m = re.search(r"\bopacity\s*(?:to|=)?\s*(\d+(?:\.\d+)?)\b", low)
            opacity = float(op_m.group(1)) if op_m else None
            if opacity is not None and opacity > 1.0:
                opacity = min(1.0, opacity / 100.0)
            sw: Optional[float] = None
            if "thicker" in low:
                sw = 6.0
            elif "thinner" in low:
                sw = 1.5
            dashed = True if ("dashed" in low or "dotted" in low) else None

            if color or opacity is not None or sw is not None or dashed is not None:
                tgt = TargetRef(kind=TargetKind.PRONOUN)
                m_tgt = re.match(r"^(?:make|change|set|fill|color)\s+(?:the\s+)?(.+?)\s+(?:fill\s+to|outline|border|to|with|thicker|thinner|dashed|dotted|" + (color or "___") + r")", low)
                if m_tgt and m_tgt.group(1) not in {"outline", "border", "fill", "opacity", "stroke", "color"}:
                    tgt = _parse_target_phrase(m_tgt.group(1))
                style = StyleParams(opacity=opacity, stroke_width=sw, dashed=dashed)
                if color:
                    if "fill" in low:
                        style.fill_color = color
                    else:
                        style.stroke_color = color
                return ParsedIntent(action=IntentAction.STYLE, target=tgt, style=style)

        # 10. Create shape ("draw a blue rectangle in the center", "add a green circle at 200, 300")
        if re.match(r"^(?:draw|create|add|make|place)\b", low):
            node_type: Optional[str] = None
            for sw, canonical in _SHAPE_WORDS.items():
                if re.search(rf"\b{re.escape(sw)}\b", low):
                    node_type = canonical
                    break
            if node_type:
                color = _extract_color(low)
                w, h = _extract_dimensions(low)
                if "square" in low and w is None:
                    w, h = 140.0, 140.0
                cx, cy = _extract_coords(low)
                sem = _extract_semantic_pos(low)
                quoted = _extract_quoted_text(clause)
                fill_color = color if ("filled" in low or "solid" in low) else None
                style = StyleParams(
                    stroke_color=color,
                    fill_color=fill_color,
                    dashed=(node_type == "dotted"),
                )
                return ParsedIntent(
                    action=IntentAction.CREATE_SHAPE,
                    node_type="line" if node_type == "dotted" else node_type,
                    x=cx,
                    y=cy,
                    width=w,
                    height=h,
                    semantic_position=sem,
                    style=style,
                    text=quoted or ("Text" if node_type == "text" else None),
                )

        return None


class OpenAICompatibleLLMAdapter(CommandInterpreter):
    """Optional provider-independent LLM adapter configured strictly via environment variables."""

    def __init__(self) -> None:
        self._api_key = os.environ.get("DODA_LLM_API_KEY", "").strip()
        self._base_url = os.environ.get(
            "DODA_LLM_BASE_URL", "https://api.openai.com/v1/chat/completions"
        ).strip()
        self._model = os.environ.get("DODA_LLM_MODEL", "gpt-4o-mini").strip()

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    def interpret(self, text: str, context_summary: dict[str, Any]) -> IntentBatch:
        if not self.is_configured:
            return IntentBatch(
                raw_text=text,
                provider="llm",
                error="External LLM adapter is not configured (set DODA_LLM_API_KEY).",
                confidence=0.0,
            )

        system_prompt = (
            "Convert the user's drawing instruction into a JSON IntentBatch matching the schema: "
            "{intents: [{action, node_type, target, secondary_target, x, y, dx, dy, width, height, "
            "semantic_position, style, text, alignment, labels, arrowhead}], needs_clarification, clarification_prompt}. "
            "Output valid JSON only."
        )
        payload = json.dumps(
            {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps({"text": text, "context": context_summary})},
                ],
                "temperature": 0.0,
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            self._base_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            parsed["raw_text"] = text
            parsed["provider"] = "llm"
            if hasattr(IntentBatch, "model_validate"):
                return IntentBatch.model_validate(parsed)
            return IntentBatch.parse_obj(parsed)
        except Exception as exc:
            logger.warning("LLM adapter error: %s", exc)
            return IntentBatch(
                raw_text=text,
                provider="llm",
                error=f"LLM interpretation failed: {exc}",
                confidence=0.0,
            )


class CompositeInterpreter(CommandInterpreter):
    """Deterministic-first interpreter with optional LLM fallback."""

    def __init__(
        self,
        deterministic: Optional[DeterministicInterpreter] = None,
        llm_adapter: Optional[OpenAICompatibleLLMAdapter] = None,
    ) -> None:
        self._det = deterministic or DeterministicInterpreter()
        self._llm = llm_adapter or OpenAICompatibleLLMAdapter()

    def interpret(self, text: str, context_summary: dict[str, Any]) -> IntentBatch:
        result = self._det.interpret(text, context_summary)
        if not result.error and result.intents:
            return result
        if self._llm.is_configured:
            llm_result = self._llm.interpret(text, context_summary)
            if not llm_result.error and (llm_result.intents or llm_result.needs_clarification):
                return llm_result
        return result
