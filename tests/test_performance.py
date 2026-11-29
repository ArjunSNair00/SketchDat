import time
import unittest

from benchmarks.profile_suite import build_synthetic_scene
from src.animation.manager import AnimationManager
from src.animation.models import AnimationSpec, AnimationType
from src.persistence.schema import (
    ProjectFile,
    ProjectMetadata,
    compute_scene_content_hash,
    serialize_project,
)
from src.scene.connectors import resolve_connector_geometry
from src.scene.hit_test import hit_test_document
from src.scene.layout import resolve_scene_layout


class PerformanceRegressionTests(unittest.TestCase):
    def test_large_scene_layout_hit_test_and_connectors_within_budget(self) -> None:
        doc = build_synthetic_scene(500, 200)
        t0 = time.perf_counter()
        resolved = resolve_scene_layout(doc)
        layout_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        _ = hit_test_document(doc, 400.0, 300.0, resolved=resolved)
        hit_ms = (time.perf_counter() - t1) * 1000.0

        t2 = time.perf_counter()
        for conn in doc.connectors.values():
            resolve_connector_geometry(conn, resolved, nodes_map=doc.nodes)
        conn_ms = (time.perf_counter() - t2) * 1000.0

        self.assertLess(layout_ms, 50.0)
        self.assertLess(hit_ms, 25.0)
        self.assertLess(conn_ms, 50.0)

    def test_100_simultaneous_animations_tick_budget_and_cleanup(self) -> None:
        mgr = AnimationManager()
        for i in range(100):
            mgr.enqueue_animation(
                AnimationSpec(target_id=f"n-{i}", animation_type=AnimationType.SHAPE_REVEAL, duration_ms=400.0)
            )
        t0 = time.perf_counter()
        ticks = 0
        while mgr.is_running and ticks < 50:
            mgr.step(16.0)
            ticks += 1
        total_ms = (time.perf_counter() - t0) * 1000.0
        self.assertFalse(mgr.is_running)
        self.assertEqual(mgr.active_count, 0)
        self.assertLess(total_ms, 250.0)

    def test_single_pass_hash_and_serialization_consistency(self) -> None:
        doc = build_synthetic_scene(250, 100)
        doc.set_selection(["n-0", "n-1"])
        h1 = compute_scene_content_hash(doc)
        doc.set_selection(["n-2"])
        h2 = compute_scene_content_hash(doc)
        # Transient selection changes must not alter content hash
        self.assertEqual(h1, h2)

        proj = ProjectFile(metadata=ProjectMetadata(title="Perf"), scene=doc)
        t0 = time.perf_counter()
        raw = serialize_project(proj)
        ser_ms = (time.perf_counter() - t0) * 1000.0
        self.assertIn('"format_version"', raw)
        self.assertLess(ser_ms, 500.0)


if __name__ == "__main__":
    unittest.main()
