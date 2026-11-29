import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from src.persistence.autosave import AutosaveService
from src.persistence.schema import (
    PROJECT_FORMAT_VERSION,
    PersistenceError,
    ProjectDocumentSettings,
    ProjectFile,
    ProjectMetadata,
    ProjectSecurityError,
    ProjectValidationError,
    UnsupportedVersionError,
    compute_scene_content_hash,
    deserialize_project,
    serialize_project,
)
from src.persistence.service import PersistenceService
from src.scene.history import HistoryManager
from src.scene.models import (
    Connector,
    ConnectorStyle,
    LayoutConfig,
    NodeType,
    SceneDocument,
    SceneNode,
    Style,
    create_default_demo_scene,
)
from src.scene.operations import CreateNodeOp, UpdateNodeOp, apply_operation


class PersistenceAndReliabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.service = PersistenceService(app_data_dir=self.root / "appdata")
        self.autosave = AutosaveService(autosave_dir=self.root / "autosave", interval_sec=5.0)

    def tearDown(self) -> None:
        self.autosave.shutdown()
        self._tmp.cleanup()

    def test_full_scene_roundtrip_preserves_ids_relationships_and_strips_selection(self) -> None:
        scene = create_default_demo_scene(1280.0, 720.0)
        scene.nodes["free-1"] = SceneNode(
            id="free-1",
            type=NodeType.FREEHAND,
            points=[(10.0, 20.0), (40.0, 60.0)],
            z_index=20,
        )
        scene.set_selection(["rect-transparent-1"])
        proj = ProjectFile(
            metadata=ProjectMetadata(title="Architecture Diagram"),
            settings=ProjectDocumentSettings(background_enabled=True, background_opacity=0.85),
            scene=scene,
        )

        raw = serialize_project(proj)
        loaded = deserialize_project(raw)

        self.assertEqual(loaded.format_version, PROJECT_FORMAT_VERSION)
        self.assertEqual(loaded.metadata.title, "Architecture Diagram")
        self.assertTrue(loaded.settings.background_enabled)
        self.assertEqual(set(loaded.scene.nodes.keys()), set(scene.nodes.keys()))
        self.assertEqual(set(loaded.scene.connectors.keys()), set(scene.connectors.keys()))
        self.assertEqual(loaded.scene.nodes["container-demo-1"].children, ["svg-badge-1", "text-label-1"])
        self.assertEqual(loaded.scene.nodes["svg-badge-1"].parent_id, "container-demo-1")
        self.assertEqual(loaded.scene.connectors["conn-demo-1"].source_id, "rect-transparent-1")
        self.assertEqual(loaded.scene.connectors["conn-demo-1"].target_id, "ellipse-transparent-3")
        # Transient selection must not be persisted
        self.assertEqual(loaded.scene.selected_node_ids, [])
        self.assertIsNone(loaded.scene.selected_node_id)

    def test_save_reopen_and_save_as_and_recent_projects(self) -> None:
        proj = self.service.new_project("Project A")
        apply_operation(proj.scene, CreateNodeOp(node=SceneNode(id="n1", type=NodeType.RECTANGLE, x=50, y=50)))

        path_a = self.root / "proj_a.doda.json"
        self.service.save_project(proj, path_a)
        self.assertTrue(path_a.exists())

        reopened = self.service.load_project(path_a)
        self.assertIn("n1", reopened.scene.nodes)

        path_b = self.root / "proj_b.doda.json"
        self.service.save_project(reopened, path_b)
        recent = self.service.get_recent_projects()
        self.assertEqual(recent[0], str(path_b.resolve()))
        self.assertEqual(recent[1], str(path_a.resolve()))

    def test_atomic_save_failure_preserves_existing_file(self) -> None:
        proj = self.service.new_project("Important")
        apply_operation(proj.scene, CreateNodeOp(node=SceneNode(id="keep-me", type=NodeType.ELLIPSE)))
        target = self.root / "important.doda.json"
        self.service.save_project(proj, target)
        original_bytes = target.read_bytes()

        apply_operation(proj.scene, CreateNodeOp(node=SceneNode(id="new-node", type=NodeType.RECTANGLE)))
        with patch("src.persistence.service.os.replace", side_effect=OSError("Disk full")):
            with self.assertRaises(PersistenceError):
                self.service.save_project(proj, target)

        self.assertEqual(target.read_bytes(), original_bytes)
        tmp_leftovers = list(self.root.glob("*.tmp"))
        self.assertEqual(tmp_leftovers, [])

    def test_invalid_json_truncated_missing_and_unsupported_versions(self) -> None:
        missing = self.root / "does_not_exist.doda.json"
        with self.assertRaises(PersistenceError):
            self.service.load_project(missing)

        bad_json = self.root / "corrupt.doda.json"
        bad_json.write_text('{"format_version": "1.0.0", "scene": ', encoding="utf-8")
        with self.assertRaises(ProjectValidationError):
            self.service.load_project(bad_json)

        future = self.root / "future.doda.json"
        future.write_text(json.dumps({"format_version": "2.0.0", "scene": {}}), encoding="utf-8")
        with self.assertRaises(UnsupportedVersionError):
            self.service.load_project(future)

    def test_schema_migration_and_unknown_field_preservation(self) -> None:
        # Legacy bare SceneDocument (no format_version)
        legacy_scene = SceneDocument(
            metadata={"title": "Legacy Scene"},
            nodes={"r1": SceneNode(id="r1", type=NodeType.RECTANGLE, x=10, y=20)},
        )
        legacy_path = self.root / "legacy.json"
        legacy_path.write_text(legacy_scene.to_json(), encoding="utf-8")
        migrated = self.service.load_project(legacy_path)
        self.assertEqual(migrated.format_version, PROJECT_FORMAT_VERSION)
        self.assertIn("r1", migrated.scene.nodes)
        self.assertEqual(migrated.extra_fields.get("migrated_from"), "legacy_scene_document")

        # Version 0.9.0 with extra custom metadata
        v09 = {
            "format_version": "0.9.0",
            "metadata": {"title": "Old 0.9"},
            "scene": json.loads(legacy_scene.to_json()),
            "custom_plugin_tag": "keep-me",
        }
        migrated_09 = deserialize_project(json.dumps(v09))
        self.assertEqual(migrated_09.format_version, PROJECT_FORMAT_VERSION)
        self.assertEqual(migrated_09.extra_fields.get("migrated_from"), "0.9.0")

        # Unknown top-level keys on 1.0.0 are preserved in extra_fields
        v1_extra = json.loads(serialize_project(migrated_09))
        v1_extra["author_note"] = "preserved"
        loaded_extra = deserialize_project(json.dumps(v1_extra))
        self.assertEqual(loaded_extra.extra_fields.get("author_note"), "preserved")

    def test_security_and_referential_integrity_validation(self) -> None:
        # Unsafe SVG script
        bad_svg_scene = SceneDocument(
            nodes={
                "s1": SceneNode(
                    id="s1",
                    type=NodeType.SVG,
                    svg_content='<svg><script>alert(1)</script></svg>',
                )
            }
        )
        with self.assertRaises(ProjectSecurityError):
            deserialize_project(serialize_project(ProjectFile(scene=bad_svg_scene)))

        # Broken parent reference
        broken_parent = SceneDocument(
            nodes={"c1": SceneNode(id="c1", type=NodeType.RECTANGLE, parent_id="missing-parent")}
        )
        with self.assertRaises(ProjectValidationError):
            deserialize_project(serialize_project(ProjectFile(scene=broken_parent)))

        # Broken connector endpoint
        broken_conn = SceneDocument(
            connectors={"k1": Connector(id="k1", source_id="missing-node", target_id="also-missing")}
        )
        with self.assertRaises(ProjectValidationError):
            deserialize_project(serialize_project(ProjectFile(scene=broken_conn)))

    def test_autosave_only_when_dirty_and_recovery_detection(self) -> None:
        proj = self.service.new_project("Autosave Doc")
        primary = self.root / "autosave_doc.doda.json"
        self.service.save_project(proj, primary)

        # Clean document -> should not autosave
        self.assertFalse(self.autosave.enqueue_autosave(proj, primary, is_dirty=False))

        # Dirty document -> autosaves in background
        apply_operation(proj.scene, CreateNodeOp(node=SceneNode(id="a1", type=NodeType.RECTANGLE)))
        time.sleep(0.05)  # ensure recovery mtime > primary mtime
        self.assertTrue(self.autosave.enqueue_autosave(proj, primary, is_dirty=True))
        self.autosave.wait_idle()

        # Duplicate dirty hash -> avoids redundant disk write
        self.assertFalse(self.autosave.enqueue_autosave(proj, primary, is_dirty=True))

        info = self.autosave.find_pending_recovery()
        self.assertIsNotNone(info)
        self.assertTrue(info.is_newer_than_primary)
        recovered = self.autosave.load_recovery_project(info.recovery_path)
        self.assertIn("a1", recovered.scene.nodes)

        # Discard / cleanup removes recovery files
        self.autosave.clear_recovery(primary)
        self.assertIsNone(self.autosave.find_pending_recovery())

    def test_dirty_state_with_edit_undo_redo_save_and_failed_load(self) -> None:
        history = HistoryManager()
        proj = self.service.new_project("Dirty Test")
        clean_hash = compute_scene_content_hash(proj.scene)
        self.assertEqual(compute_scene_content_hash(proj.scene), clean_hash)

        # Edit -> dirty
        b1 = history.snapshot(proj.scene)
        apply_operation(proj.scene, CreateNodeOp(node=SceneNode(id="d1", type=NodeType.RECTANGLE)))
        history.record("Create d1", b1, history.snapshot(proj.scene))
        self.assertNotEqual(compute_scene_content_hash(proj.scene), clean_hash)

        # Undo -> clean again
        proj.scene, _ = history.undo()
        self.assertEqual(compute_scene_content_hash(proj.scene), clean_hash)

        # Redo -> dirty again
        proj.scene, _ = history.redo()
        self.assertNotEqual(compute_scene_content_hash(proj.scene), clean_hash)

        # Save preserves HistoryManager undo/redo stack
        save_path = self.root / "dirty_test.doda.json"
        self.service.save_project(proj, save_path)
        clean_hash = compute_scene_content_hash(proj.scene)
        self.assertTrue(history.can_undo)
        self.assertEqual(compute_scene_content_hash(proj.scene), clean_hash)

        # Failed load leaves existing document untouched
        corrupt = self.root / "bad.doda.json"
        corrupt.write_text("{not valid json", encoding="utf-8")
        with self.assertRaises(ProjectValidationError):
            self.service.load_project(corrupt)
        self.assertIn("d1", proj.scene.nodes)

    def test_large_project_file_roundtrip(self) -> None:
        scene = SceneDocument()
        for i in range(500):
            scene.nodes[f"n-{i}"] = SceneNode(
                id=f"n-{i}",
                type=NodeType.RECTANGLE if i % 2 == 0 else NodeType.ELLIPSE,
                x=float((i % 25) * 80),
                y=float((i // 25) * 60),
                z_index=i,
            )
        for i in range(250):
            scene.connectors[f"c-{i}"] = Connector(
                id=f"c-{i}",
                source_id=f"n-{i}",
                target_id=f"n-{i + 1}",
                connector_style=ConnectorStyle.STRAIGHT,
            )
        proj = ProjectFile(metadata=ProjectMetadata(title="Large Scene"), scene=scene)
        p = self.root / "large.doda.json"
        self.service.save_project(proj, p)
        loaded = self.service.load_project(p)
        self.assertEqual(len(loaded.scene.nodes), 500)
        self.assertEqual(len(loaded.scene.connectors), 250)


if __name__ == "__main__":
    unittest.main()
