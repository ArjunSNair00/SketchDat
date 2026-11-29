from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Callable, Optional

from src.animation.models import (
    AnimationFrameState,
    AnimationSequence,
    AnimationSpec,
    AnimationStatus,
    AnimationType,
    EasingType,
)
from src.scene.models import NodeType, SceneDocument


def apply_easing(t: float, easing: EasingType) -> float:
    x = max(0.0, min(1.0, float(t)))
    if easing == EasingType.LINEAR:
        return x
    if easing == EasingType.EASE_IN:
        return x * x * x
    if easing == EasingType.EASE_OUT:
        inv = 1.0 - x
        return 1.0 - inv * inv * inv
    if easing == EasingType.EASE_IN_OUT:
        if x < 0.5:
            return 4.0 * x * x * x
        return 1.0 - math.pow(-2.0 * x + 2.0, 3) / 2.0
    if easing == EasingType.EASE_OUT_BACK:
        c1 = 1.70158
        c3 = c1 + 1.0
        return 1.0 + c3 * math.pow(x - 1.0, 3) + c1 * math.pow(x - 1.0, 2)
    return x


def default_animation_type_for_node(node_type: NodeType) -> AnimationType:
    if node_type == NodeType.ELLIPSE:
        return AnimationType.ELLIPSE_REVEAL
    if node_type in {NodeType.LINE, NodeType.ARROW}:
        return AnimationType.LINE_REVEAL
    if node_type == NodeType.SVG:
        return AnimationType.SVG_REVEAL
    if node_type == NodeType.FREEHAND:
        return AnimationType.FREEHAND_REVEAL
    if node_type == NodeType.TEXT:
        return AnimationType.TEXT_STREAM
    return AnimationType.SHAPE_REVEAL


@dataclass
class _RunningAnim:
    spec: AnimationSpec
    elapsed_ms: float = 0.0
    started: bool = False
    status: AnimationStatus = AnimationStatus.PENDING


@dataclass
class _RunningSequence:
    sequence: AnimationSequence
    step_index: int = 0
    step_anims: list[_RunningAnim] = field(default_factory=list)
    status: AnimationStatus = AnimationStatus.RUNNING


class AnimationManager:
    """Centralized, scene-independent animation scheduler and sequencer."""

    def __init__(
        self,
        on_started: Optional[Callable[[AnimationSpec], None]] = None,
        on_completed: Optional[Callable[[AnimationSpec], None]] = None,
        on_cancelled: Optional[Callable[[AnimationSpec], None]] = None,
        on_sequence_completed: Optional[Callable[[AnimationSequence], None]] = None,
    ) -> None:
        self._standalone: list[_RunningAnim] = []
        self._sequences: list[_RunningSequence] = []
        self._frame_states: dict[str, AnimationFrameState] = {}
        self.on_started = on_started
        self.on_completed = on_completed
        self.on_cancelled = on_cancelled
        self.on_sequence_completed = on_sequence_completed
        self._ticks_processed: int = 0

    @property
    def active_count(self) -> int:
        seq_anims = sum(
            1
            for seq in self._sequences
            for a in seq.step_anims
            if a.status in {AnimationStatus.PENDING, AnimationStatus.RUNNING}
        )
        stand = sum(
            1
            for a in self._standalone
            if a.status in {AnimationStatus.PENDING, AnimationStatus.RUNNING}
        )
        return seq_anims + stand

    @property
    def is_running(self) -> bool:
        return self.active_count > 0

    @property
    def ticks_processed(self) -> int:
        return self._ticks_processed

    def get_frame_state(self, target_id: str) -> Optional[AnimationFrameState]:
        return self._frame_states.get(target_id)

    def enqueue_animation(self, spec: AnimationSpec) -> str:
        # Cancel any prior animation on the same target to prevent conflicts
        self.cancel_target(spec.target_id)
        ra = _RunningAnim(spec=spec, status=AnimationStatus.RUNNING)
        self._standalone.append(ra)
        self._frame_states[spec.target_id] = self._eval_frame(ra)
        return spec.id

    def enqueue_sequence(self, sequence: AnimationSequence) -> str:
        if not sequence.steps:
            if self.on_sequence_completed:
                self.on_sequence_completed(sequence)
            return sequence.id

        # Pre-hide future targets at initial state (progress=0.0) until their step begins
        for step_idx, step in enumerate(sequence.steps):
            for spec in step:
                self.cancel_target(spec.target_id)
                if step_idx > 0:
                    self._frame_states[spec.target_id] = AnimationFrameState(
                        target_id=spec.target_id,
                        target_kind=spec.target_kind,
                        progress=0.0,
                        opacity_mul=spec.from_opacity,
                        dx=spec.from_dx,
                        dy=spec.from_dy,
                        scale=spec.from_scale,
                        rotation_deg=spec.from_rotation,
                        animation_type=spec.animation_type.value,
                        active=True,
                    )

        first_anims = [_RunningAnim(spec=s, status=AnimationStatus.RUNNING) for s in sequence.steps[0]]
        for ra in first_anims:
            self._frame_states[ra.spec.target_id] = self._eval_frame(ra)
        self._sequences.append(_RunningSequence(sequence=sequence, step_index=0, step_anims=first_anims))
        return sequence.id

    def build_sequence_for_creation(
        self,
        node_ids: list[str],
        connector_ids: list[str],
        doc: SceneDocument,
    ) -> AnimationSequence:
        """Build a coordinated sequence: shapes -> text/annotations -> connectors."""
        shape_specs: list[AnimationSpec] = []
        text_specs: list[AnimationSpec] = []
        conn_specs: list[AnimationSpec] = []

        for nid in node_ids:
            node = doc.nodes.get(nid)
            if node is None:
                continue
            atype = default_animation_type_for_node(node.type)
            cue = "text_stream" if node.type == NodeType.TEXT else "shape_draw"
            spec = AnimationSpec(
                target_id=nid,
                target_kind="node",
                animation_type=atype,
                duration_ms=340.0 if node.type != NodeType.TEXT else 420.0,
                easing=EasingType.EASE_OUT,
                from_opacity=0.0,
                to_opacity=1.0,
                from_scale=0.92 if atype == AnimationType.SHAPE_REVEAL else 1.0,
                to_scale=1.0,
                sound_cue=cue,
            )
            if node.type == NodeType.TEXT:
                text_specs.append(spec)
            else:
                shape_specs.append(spec)

        for cid in connector_ids:
            if cid in doc.connectors:
                conn_specs.append(
                    AnimationSpec(
                        target_id=cid,
                        target_kind="connector",
                        animation_type=AnimationType.CONNECTOR_REVEAL,
                        duration_ms=300.0,
                        easing=EasingType.EASE_IN_OUT,
                        from_opacity=0.2,
                        to_opacity=1.0,
                        sound_cue="connector",
                    )
                )

        steps: list[list[AnimationSpec]] = []
        if shape_specs:
            steps.append(shape_specs)
        if text_specs:
            steps.append(text_specs)
        if conn_specs:
            steps.append(conn_specs)

        return AnimationSequence(name="Scene Creation Sequence", steps=steps)

    def _eval_frame(self, ra: _RunningAnim) -> AnimationFrameState:
        spec = ra.spec
        if ra.elapsed_ms < spec.delay_ms:
            raw_t = 0.0
        elif spec.duration_ms <= 0.0:
            raw_t = 1.0
        else:
            raw_t = min(1.0, (ra.elapsed_ms - spec.delay_ms) / spec.duration_ms)

        eased = apply_easing(raw_t, spec.easing)
        return AnimationFrameState(
            target_id=spec.target_id,
            target_kind=spec.target_kind,
            progress=max(0.0, min(1.0, eased)),
            opacity_mul=spec.from_opacity + (spec.to_opacity - spec.from_opacity) * eased,
            dx=spec.from_dx + (spec.to_dx - spec.from_dx) * eased,
            dy=spec.from_dy + (spec.to_dy - spec.from_dy) * eased,
            scale=spec.from_scale + (spec.to_scale - spec.from_scale) * eased,
            rotation_deg=spec.from_rotation + (spec.to_rotation - spec.from_rotation) * eased,
            animation_type=spec.animation_type.value,
            active=raw_t < 1.0,
        )

    def step(self, dt_ms: float) -> list[AnimationFrameState]:
        """Advance all active animations by `dt_ms` and return changed frame states."""
        self._ticks_processed += 1
        changed: list[AnimationFrameState] = []

        # 1. Standalone animations
        remaining_standalone: list[_RunningAnim] = []
        for ra in self._standalone:
            if not ra.started and ra.elapsed_ms >= ra.spec.delay_ms:
                ra.started = True
                if self.on_started:
                    self.on_started(ra.spec)
            ra.elapsed_ms += max(0.0, dt_ms)
            if not ra.started and ra.elapsed_ms >= ra.spec.delay_ms:
                ra.started = True
                if self.on_started:
                    self.on_started(ra.spec)
            frame = self._eval_frame(ra)
            self._frame_states[ra.spec.target_id] = frame
            changed.append(frame)

            if not frame.active:
                ra.status = AnimationStatus.COMPLETED
                self._frame_states.pop(ra.spec.target_id, None)
                if self.on_completed:
                    self.on_completed(ra.spec)
            else:
                remaining_standalone.append(ra)
        self._standalone = remaining_standalone

        # 2. Sequenced animations
        remaining_seqs: list[_RunningSequence] = []
        for seq_run in self._sequences:
            step_done = True
            for ra in seq_run.step_anims:
                if ra.status in {AnimationStatus.COMPLETED, AnimationStatus.CANCELLED, AnimationStatus.SKIPPED}:
                    continue
                if not ra.started and ra.elapsed_ms >= ra.spec.delay_ms:
                    ra.started = True
                    if self.on_started:
                        self.on_started(ra.spec)
                ra.elapsed_ms += max(0.0, dt_ms)
                if not ra.started and ra.elapsed_ms >= ra.spec.delay_ms:
                    ra.started = True
                    if self.on_started:
                        self.on_started(ra.spec)
                frame = self._eval_frame(ra)
                self._frame_states[ra.spec.target_id] = frame
                changed.append(frame)

                if not frame.active:
                    ra.status = AnimationStatus.COMPLETED
                    self._frame_states.pop(ra.spec.target_id, None)
                    if self.on_completed:
                        self.on_completed(ra.spec)
                else:
                    step_done = False

            if step_done:
                seq_run.step_index += 1
                if seq_run.step_index < len(seq_run.sequence.steps):
                    next_specs = seq_run.sequence.steps[seq_run.step_index]
                    seq_run.step_anims = [_RunningAnim(spec=s, status=AnimationStatus.RUNNING) for s in next_specs]
                    for ra in seq_run.step_anims:
                        f0 = self._eval_frame(ra)
                        self._frame_states[ra.spec.target_id] = f0
                        changed.append(f0)
                    remaining_seqs.append(seq_run)
                else:
                    seq_run.status = AnimationStatus.COMPLETED
                    if self.on_sequence_completed:
                        self.on_sequence_completed(seq_run.sequence)
            else:
                remaining_seqs.append(seq_run)

        self._sequences = remaining_seqs
        return changed

    def cancel_target(self, target_id: str) -> Optional[AnimationFrameState]:
        """Cancel any active animation on `target_id` and snap it to final state."""
        cancelled_any = False
        target_kind = "node"

        new_standalone: list[_RunningAnim] = []
        for ra in self._standalone:
            if ra.spec.target_id == target_id:
                ra.status = AnimationStatus.CANCELLED
                target_kind = ra.spec.target_kind
                cancelled_any = True
                if self.on_cancelled:
                    self.on_cancelled(ra.spec)
            else:
                new_standalone.append(ra)
        self._standalone = new_standalone

        for seq_run in self._sequences:
            for ra in seq_run.step_anims:
                if ra.spec.target_id == target_id and ra.status == AnimationStatus.RUNNING:
                    ra.status = AnimationStatus.CANCELLED
                    target_kind = ra.spec.target_kind
                    cancelled_any = True
                    if self.on_cancelled:
                        self.on_cancelled(ra.spec)

        if target_id in self._frame_states:
            target_kind = self._frame_states[target_id].target_kind
            self._frame_states.pop(target_id, None)
            cancelled_any = True

        if cancelled_any:
            return AnimationFrameState(target_id=target_id, target_kind=target_kind, progress=1.0, active=False)
        return None

    def skip_all(self) -> list[AnimationFrameState]:
        """Immediately snap all running and queued animations to their final completed state."""
        flushed: list[AnimationFrameState] = []
        seen: set[str] = set()

        for ra in self._standalone:
            ra.status = AnimationStatus.SKIPPED
            if ra.spec.target_id not in seen:
                seen.add(ra.spec.target_id)
                flushed.append(
                    AnimationFrameState(
                        target_id=ra.spec.target_id,
                        target_kind=ra.spec.target_kind,
                        progress=1.0,
                        active=False,
                    )
                )

        for seq_run in self._sequences:
            for step in seq_run.sequence.steps[seq_run.step_index :]:
                for spec in step:
                    if spec.target_id not in seen:
                        seen.add(spec.target_id)
                        flushed.append(
                            AnimationFrameState(
                                target_id=spec.target_id,
                                target_kind=spec.target_kind,
                                progress=1.0,
                                active=False,
                            )
                        )
            seq_run.status = AnimationStatus.SKIPPED

        self._standalone.clear()
        self._sequences.clear()
        self._frame_states.clear()
        return flushed

    def cancel_all(self) -> list[AnimationFrameState]:
        """Cancel all active animations and reset ephemeral overrides to authoritative scene state."""
        cancelled: list[AnimationFrameState] = []
        for ra in self._standalone:
            ra.status = AnimationStatus.CANCELLED
            if self.on_cancelled:
                self.on_cancelled(ra.spec)
            cancelled.append(
                AnimationFrameState(target_id=ra.spec.target_id, target_kind=ra.spec.target_kind, progress=1.0, active=False)
            )
        for seq_run in self._sequences:
            for ra in seq_run.step_anims:
                if ra.status == AnimationStatus.RUNNING:
                    ra.status = AnimationStatus.CANCELLED
                    if self.on_cancelled:
                        self.on_cancelled(ra.spec)
            for step in seq_run.sequence.steps[seq_run.step_index :]:
                for spec in step:
                    cancelled.append(
                        AnimationFrameState(target_id=spec.target_id, target_kind=spec.target_kind, progress=1.0, active=False)
                    )
            seq_run.status = AnimationStatus.CANCELLED

        self._standalone.clear()
        self._sequences.clear()
        self._frame_states.clear()
        return cancelled
