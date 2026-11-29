import time
import unittest

from pydantic import ValidationError

from src.animation.manager import AnimationManager, apply_easing
from src.animation.models import (
    AnimationSequence,
    AnimationSpec,
    AnimationType,
    EasingType,
)
from src.audio.sound_fx import SoundEffectsManager, synthesize_tone_wav
from src.scene.history import HistoryManager
from src.scene.hit_test import hit_test_document
from src.scene.models import Connector, NodeType, SceneDocument, SceneNode
from src.scene.operations import CreateNodeOp, apply_operation


class AnimationAndSoundTests(unittest.TestCase):
    def test_progressive_shape_svg_text_and_connector_animations(self) -> None:
        started: list[str] = []
        completed: list[str] = []
        mgr = AnimationManager(
            on_started=lambda s: started.append(s.id),
            on_completed=lambda s: completed.append(s.id),
        )

        specs = [
            AnimationSpec(id="a-shape", target_id="r1", animation_type=AnimationType.SHAPE_REVEAL, duration_ms=200.0),
            AnimationSpec(id="a-svg", target_id="svg1", animation_type=AnimationType.SVG_REVEAL, duration_ms=200.0),
            AnimationSpec(id="a-text", target_id="t1", animation_type=AnimationType.TEXT_STREAM, duration_ms=200.0),
            AnimationSpec(
                id="a-conn",
                target_id="c1",
                target_kind="connector",
                animation_type=AnimationType.CONNECTOR_REVEAL,
                duration_ms=200.0,
            ),
        ]
        for s in specs:
            mgr.enqueue_animation(s)

        self.assertEqual(mgr.active_count, 4)
        frames_mid = mgr.step(100.0)
        self.assertEqual(len(frames_mid), 4)
        for f in frames_mid:
            self.assertGreater(f.progress, 0.0)
            self.assertLess(f.progress, 1.0)

        mgr.step(120.0)
        self.assertEqual(mgr.active_count, 0)
        self.assertEqual(set(started), {"a-shape", "a-svg", "a-text", "a-conn"})
        self.assertEqual(set(completed), {"a-shape", "a-svg", "a-text", "a-conn"})

    def test_sequential_and_coordinated_animation_sequence(self) -> None:
        seq_done: list[str] = []
        mgr = AnimationManager(on_sequence_completed=lambda seq: seq_done.append(seq.id))

        # Step 1: rectangle, Step 2: text, Step 3: connector, Step 4: annotation
        seq = AnimationSequence(
            id="seq-flow",
            name="Flowchart Reveal",
            steps=[
                [AnimationSpec(target_id="rect-1", animation_type=AnimationType.SHAPE_REVEAL, duration_ms=100.0)],
                [AnimationSpec(target_id="text-1", animation_type=AnimationType.TEXT_STREAM, duration_ms=100.0)],
                [
                    AnimationSpec(
                        target_id="conn-1",
                        target_kind="connector",
                        animation_type=AnimationType.CONNECTOR_REVEAL,
                        duration_ms=100.0,
                    )
                ],
                [AnimationSpec(target_id="note-1", animation_type=AnimationType.FADE, duration_ms=100.0)],
            ],
        )
        mgr.enqueue_sequence(seq)

        # Future step targets start hidden at progress=0.0 until their step begins
        self.assertAlmostEqual(mgr.get_frame_state("text-1").progress, 0.0)
        self.assertAlmostEqual(mgr.get_frame_state("conn-1").progress, 0.0)

        # Complete step 1 -> step 2 begins
        mgr.step(110.0)
        self.assertIsNotNone(mgr.get_frame_state("text-1"))
        self.assertEqual(len(seq_done), 0)

        # Complete step 2 -> step 3 begins
        mgr.step(110.0)
        self.assertIsNotNone(mgr.get_frame_state("conn-1"))

        # Complete step 3 & 4
        mgr.step(110.0)
        mgr.step(110.0)
        self.assertFalse(mgr.is_running)
        self.assertEqual(seq_done, ["seq-flow"])

    def test_cancellation_and_skip(self) -> None:
        cancelled: list[str] = []
        mgr = AnimationManager(on_cancelled=lambda s: cancelled.append(s.target_id))

        mgr.enqueue_animation(AnimationSpec(target_id="n1", duration_ms=500.0))
        mgr.enqueue_animation(AnimationSpec(target_id="n2", duration_ms=500.0))
        mgr.step(50.0)

        f1 = mgr.cancel_target("n1")
        self.assertIsNotNone(f1)
        self.assertFalse(f1.active)
        self.assertEqual(f1.progress, 1.0)
        self.assertEqual(cancelled, ["n1"])
        self.assertEqual(mgr.active_count, 1)

        flushed = mgr.skip_all()
        self.assertEqual(len(flushed), 1)
        self.assertEqual(flushed[0].target_id, "n2")
        self.assertFalse(mgr.is_running)

    def test_scene_and_animation_separation_hit_testing_and_undo_during_animation(self) -> None:
        doc = SceneDocument()
        history = HistoryManager()
        before = history.snapshot(doc)
        rect = SceneNode(id="r-auth", type=NodeType.RECTANGLE, x=100.0, y=100.0, width=160.0, height=100.0)
        apply_operation(doc, CreateNodeOp(node=rect))
        history.record("Create rect", before, history.snapshot(doc))

        # Run a temporary MOVE animation that offsets visual rendering by +300px
        mgr = AnimationManager()
        mgr.enqueue_animation(
            AnimationSpec(
                target_id="r-auth",
                animation_type=AnimationType.MOVE,
                duration_ms=400.0,
                from_dx=0.0,
                to_dx=300.0,
            )
        )
        mgr.step(200.0)
        frame = mgr.get_frame_state("r-auth")
        self.assertGreater(frame.dx, 0.0)

        # Authoritative SceneDocument and hit_test_document remain unaffected by animation offsets
        self.assertEqual(doc.nodes["r-auth"].x, 100.0)
        hit = hit_test_document(doc, 150.0, 150.0)
        self.assertIsNotNone(hit)
        self.assertEqual(hit.id, "r-auth")

        # Undo during running animation cancels animations cleanly and restores prior scene state
        mgr.cancel_all()
        restored, _ = history.undo()
        self.assertFalse(mgr.is_running)
        self.assertEqual(len(restored.nodes), 0)

    def test_simultaneous_animations_performance_and_easing(self) -> None:
        self.assertAlmostEqual(apply_easing(0.0, EasingType.EASE_IN_OUT), 0.0)
        self.assertAlmostEqual(apply_easing(1.0, EasingType.EASE_IN_OUT), 1.0)
        with self.assertRaises(ValidationError):
            AnimationSpec(target_id="x", duration_ms=-10.0)

        mgr = AnimationManager()
        for i in range(50):
            mgr.enqueue_animation(
                AnimationSpec(
                    target_id=f"n-{i}",
                    animation_type=AnimationType.SHAPE_REVEAL,
                    duration_ms=500.0,
                )
            )
        t0 = time.perf_counter()
        for _ in range(35):
            mgr.step(16.0)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertFalse(mgr.is_running)
        self.assertLess(elapsed_ms, 500.0)

    def test_non_blocking_sound_effects_manager(self) -> None:
        played: list[tuple[str, float, int]] = []
        sfx = SoundEffectsManager(
            enabled=True,
            volume=0.6,
            playback_hook=lambda cue, vol, data: played.append((cue, vol, len(data))),
        )
        try:
            self.assertTrue(sfx.trigger("shape_draw"))
            sfx.enabled = False
            self.assertFalse(sfx.trigger("connector"))
            sfx.enabled = True
            sfx.volume = 0.8
            self.assertTrue(sfx.trigger("text_stream"))

            # Wait briefly for daemon worker thread
            deadline = time.time() + 1.0
            while len(played) < 2 and time.time() < deadline:
                time.sleep(0.02)

            self.assertEqual(len(played), 2)
            self.assertEqual(played[0][0], "shape_draw")
            self.assertAlmostEqual(played[0][1], 0.6)
            self.assertEqual(played[1][0], "text_stream")
            self.assertAlmostEqual(played[1][1], 0.8)
            wav_data = synthesize_tone_wav(440.0, 40, 0.5)
            self.assertTrue(wav_data.startswith(b"RIFF"))
        finally:
            sfx.shutdown()


if __name__ == "__main__":
    unittest.main()
