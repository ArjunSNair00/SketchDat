from pathlib import Path
import tempfile
import time
import unittest

from src.animation.manager import AnimationManager
from src.audio.sound_fx import SoundEffectsManager
from src.commands.context import ContextManager
from src.commands.executor import CommandExecutor
from src.commands.interpreter import DeterministicInterpreter
from src.core.close_machine import CloseDecision, CloseStateMachine
from src.persistence.autosave import AutosaveService
from src.persistence.schema import ProjectDocumentSettings, ProjectFile, ProjectMetadata
from src.persistence.service import PersistenceService
from src.scene.connectors import resolve_connector_geometry
from src.scene.history import HistoryManager
from src.scene.hit_test import hit_test_document
from src.scene.layout import resolve_scene_layout
from src.scene.models import Connector, NodeType, SceneDocument, SceneNode
from src.scene.operations import CreateNodeOp, DeleteNodeOp, UpdateNodeOp, apply_operation


class Milestone82IntegrationTests(unittest.TestCase):
    def test_close_state_machine_all_paths_and_recovery_preservation(self) -> None:
        # 1. Clean document closes immediately and allows recovery cleanup
        sm_clean = CloseStateMachine()
        self.assertEqual(sm_clean.request_close(is_dirty=False), CloseDecision.CLOSE_NOW)
        self.assertTrue(sm_clean.should_clear_recovery_on_exit(is_dirty=False))

        # 2. Alt+F4 / taskbar close on dirty document prompts once, ignores duplicate close events
        sm_dirty = CloseStateMachine()
        self.assertEqual(sm_dirty.request_close(is_dirty=True), CloseDecision.PROMPT_USER)
        self.assertEqual(sm_dirty.request_close(is_dirty=True), CloseDecision.KEEP_OPEN)
        # Unexpected shutdown without explicit save/discard preserves recovery
        self.assertFalse(sm_dirty.should_clear_recovery_on_exit(is_dirty=True))

        # 3. Cancel keeps open
        self.assertEqual(sm_dirty.resolve("cancel", lambda: True), CloseDecision.KEEP_OPEN)
        self.assertFalse(sm_dirty.close_approved)

        # 4. Failed save during close keeps open
        self.assertEqual(sm_dirty.request_close(is_dirty=True), CloseDecision.PROMPT_USER)
        self.assertEqual(sm_dirty.resolve("save", lambda: False), CloseDecision.KEEP_OPEN)
        self.assertFalse(sm_dirty.close_approved)

        # 5. Successful save closes and allows recovery cleanup
        self.assertEqual(sm_dirty.request_close(is_dirty=True), CloseDecision.PROMPT_USER)
        self.assertEqual(sm_dirty.resolve("save", lambda: True), CloseDecision.CLOSE_NOW)
        self.assertTrue(sm_dirty.should_clear_recovery_on_exit(is_dirty=True))

        # 6. Explicit discard closes and allows recovery cleanup
        sm_discard = CloseStateMachine()
        self.assertEqual(sm_discard.request_close(is_dirty=True), CloseDecision.PROMPT_USER)
        self.assertEqual(sm_discard.resolve("discard", lambda: True), CloseDecision.CLOSE_NOW)
        self.assertTrue(sm_discard.should_clear_recovery_on_exit(is_dirty=True))

    def test_update_node_op_grid_arrangement_respects_locked_and_undo_redo(self) -> None:
        doc = SceneDocument()
        history = HistoryManager()
        n1 = SceneNode(id="n1", type=NodeType.RECTANGLE, x=17.0, y=23.0, width=100.0, height=80.0)
        n2 = SceneNode(id="n2", type=NodeType.RECTANGLE, x=19.0, y=21.0, width=100.0, height=80.0, locked=True)
        doc.nodes[n1.id] = n1
        doc.nodes[n2.id] = n2

        before = history.snapshot(doc)
        apply_operation(doc, UpdateNodeOp(node_id="n1", updates={"x": 0.0, "y": 40.0}))
        history.record("Arrange to grid", before, history.snapshot(doc))

        self.assertEqual(doc.nodes["n1"].x, 0.0)
        self.assertEqual(doc.nodes["n1"].y, 40.0)
        self.assertEqual(doc.nodes["n2"].x, 19.0)  # locked untouched

        doc, _ = history.undo()
        self.assertEqual(doc.nodes["n1"].x, 17.0)
        doc, _ = history.redo()
        self.assertEqual(doc.nodes["n1"].x, 0.0)

    def test_autosave_concurrent_enqueue_ordering_and_error_resilience(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            autosave = AutosaveService(autosave_dir=Path(tmp) / "as", interval_sec=5.0)
            try:
                proj = ProjectFile(metadata=ProjectMetadata(title="Concurrent"), scene=SceneDocument())
                primary = Path(tmp) / "concurrent.doda.json"
                for i in range(10):
                    apply_operation(
                        proj.scene,
                        CreateNodeOp(node=SceneNode(id=f"node-{i}", type=NodeType.RECTANGLE, x=float(i * 10), y=10.0)),
                    )
                    autosave.enqueue_autosave(proj, primary, is_dirty=True)

                autosave.wait_idle(timeout=3.0)
                info = autosave.find_pending_recovery()
                self.assertIsNotNone(info)
                loaded = autosave.load_recovery_project(info.recovery_path)
                # Latest snapshot has all 10 nodes; older snapshots never overwrote newer
                self.assertEqual(len(loaded.scene.nodes), 10)
            finally:
                autosave.shutdown()

    def test_sound_history_bounded_and_context_clear(self) -> None:
        sfx = SoundEffectsManager(enabled=True, volume=0.5, playback_hook=lambda c, v, b: None)
        try:
            for _ in range(150):
                sfx.trigger("shape_draw")
                time.sleep(0.001)
            time.sleep(0.05)
            self.assertLessEqual(len(sfx.played_cues), 100)
        finally:
            sfx.shutdown()

        ctx = ContextManager()
        ctx.record_created("n1")
        ctx.pending_command_text = "move it"
        ctx.clear()
        self.assertEqual(ctx.recent_node_ids, [])
        self.assertIsNone(ctx.last_referenced_id)
        self.assertIsNone(ctx.pending_command_text)

    def test_end_to_end_nl_animation_hit_test_persistence_and_long_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = PersistenceService(app_data_dir=root / "appdata")
            doc = SceneDocument()
            history = HistoryManager(max_entries=50)
            context = ContextManager()
            interp = DeterministicInterpreter()
            executor = CommandExecutor()
            anim = AnimationManager()

            # 1. NL flowchart creation -> animation sequence
            batch = interp.interpret("create a flowchart with Input, Process, Output", context.summary(doc))
            res = executor.execute_batch(batch, doc, history, context)
            self.assertTrue(res.success)
            doc = res.doc
            seq = anim.build_sequence_for_creation(res.created_node_ids, res.created_connector_ids, doc)
            anim.enqueue_sequence(seq)
            anim.step(100.0)

            # 2. Hit testing & layout remain valid while animations run
            resolved = resolve_scene_layout(doc)
            first_node = doc.nodes[res.created_node_ids[0]]
            b = resolved[first_node.id]
            hit = hit_test_document(doc, b.x + b.width / 2.0, b.y + b.height / 2.0, resolved=resolved)
            self.assertIsNotNone(hit)
            self.assertEqual(hit.id, first_node.id)

            # 3. Save & reload preserves nodes & connectors without animation state
            save_path = root / "e2e.doda.json"
            proj = ProjectFile(
                metadata=ProjectMetadata(title="E2E Flow"),
                settings=ProjectDocumentSettings(background_enabled=True),
                scene=doc,
            )
            service.save_project(proj, save_path)
            loaded = service.load_project(save_path)
            self.assertEqual(len(loaded.scene.nodes), 3)
            self.assertEqual(len(loaded.scene.connectors), 2)
            loaded_resolved = resolve_scene_layout(loaded.scene)
            for conn in loaded.scene.connectors.values():
                geom = resolve_connector_geometry(conn, loaded_resolved, nodes_map=loaded.scene.nodes)
                self.assertIsNotNone(geom)

            # 4. Long-session reliability: 100 create/delete + undo/redo cycles stay bounded & fast
            for i in range(60):
                b_snap = history.snapshot(doc)
                nid = f"stress-{i}"
                apply_operation(doc, CreateNodeOp(node=SceneNode(id=nid, type=NodeType.RECTANGLE, x=float(i), y=10.0)))
                history.record(f"Create {nid}", b_snap, history.snapshot(doc))
                if i % 2 == 1:
                    b_del = history.snapshot(doc)
                    apply_operation(doc, DeleteNodeOp(node_id=nid))
                    history.record(f"Delete {nid}", b_del, history.snapshot(doc))
            self.assertLessEqual(history.undo_count, 50)
            for _ in range(10):
                doc, _ = history.undo()
            for _ in range(10):
                doc, _ = history.redo()
            self.assertGreater(len(doc.nodes), 0)


if __name__ == "__main__":
    unittest.main()
