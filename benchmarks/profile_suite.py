from __future__ import annotations

import os
from pathlib import Path
import platform
import tempfile
import time
import tracemalloc

from src.animation.manager import AnimationManager
from src.animation.models import AnimationSpec, AnimationType
from src.persistence.autosave import AutosaveService
from src.persistence.schema import (
    ProjectDocumentSettings,
    ProjectFile,
    ProjectMetadata,
    compute_scene_content_hash,
    deserialize_project,
    serialize_project,
)
from src.persistence.service import PersistenceService
from src.scene.connectors import resolve_connector_geometry
from src.scene.history import HistoryManager
from src.scene.hit_test import hit_test_document, hit_test_marquee
from src.scene.layout import resolve_scene_layout
from src.scene.models import Connector, ConnectorStyle, NodeType, SceneDocument, SceneNode
from src.scene.operations import CreateNodeOp, UpdateNodeOp, apply_operation


def build_synthetic_scene(num_nodes: int, num_connectors: int) -> SceneDocument:
    doc = SceneDocument()
    for i in range(num_nodes):
        x = float((i % 25) * 90 + 20)
        y = float((i // 25) * 75 + 20)
        doc.nodes[f"n-{i}"] = SceneNode(
            id=f"n-{i}",
            type=NodeType.RECTANGLE if i % 2 == 0 else NodeType.ELLIPSE,
            label=f"Node {i}",
            x=x,
            y=y,
            width=70.0,
            height=50.0,
            z_index=i,
        )
    for i in range(min(num_connectors, max(0, num_nodes - 1))):
        doc.connectors[f"c-{i}"] = Connector(
            id=f"c-{i}",
            source_id=f"n-{i}",
            target_id=f"n-{i + 1}",
            connector_style=ConnectorStyle.CURVED if i % 3 == 0 else ConnectorStyle.STRAIGHT,
            z_index=num_nodes + i,
        )
    return doc


def measure_ms(fn, iterations: int = 10) -> tuple[float, float]:
    times: list[float] = []
    for _ in range(iterations):
        t0 = time.perf_counter_ns()
        fn()
        times.append((time.perf_counter_ns() - t0) / 1_000_000.0)
    times.sort()
    avg = sum(times) / len(times)
    p95 = times[min(len(times) - 1, int(len(times) * 0.95))]
    return avg, p95


def run_benchmarks() -> None:
    print(f"ENV: Python {platform.python_version()} on {platform.platform()} | CPU count={os.cpu_count()}")
    print("\n=== SCENE SCALING BENCHMARKS ===")
    for n_count, c_count in [(50, 25), (100, 100), (250, 150), (500, 200), (1000, 200)]:
        doc = build_synthetic_scene(n_count, c_count)
        resolved = resolve_scene_layout(doc)

        lay_avg, lay_p95 = measure_ms(lambda: resolve_scene_layout(doc), iterations=15)
        hit_avg, hit_p95 = measure_ms(lambda: hit_test_document(doc, 400.0, 300.0, resolved=resolved), iterations=50)
        marq_avg, marq_p95 = measure_ms(lambda: hit_test_marquee(doc, 50.0, 50.0, 600.0, 450.0, resolved=resolved), iterations=25)

        def _route_conns():
            for conn in doc.connectors.values():
                resolve_connector_geometry(conn, resolved, nodes_map=doc.nodes)

        conn_avg, conn_p95 = measure_ms(_route_conns, iterations=15)
        op_avg, _ = measure_ms(
            lambda: apply_operation(doc, UpdateNodeOp(node_id="n-0", updates={"x": 25.0})),
            iterations=50,
        )
        proj = ProjectFile(metadata=ProjectMetadata(title="Bench"), settings=ProjectDocumentSettings(), scene=doc)
        ser_avg, _ = measure_ms(lambda: serialize_project(proj), iterations=5)
        raw = serialize_project(proj)
        deser_avg, _ = measure_ms(lambda: deserialize_project(raw), iterations=5)
        hash_avg, _ = measure_ms(lambda: compute_scene_content_hash(doc), iterations=10)

        print(
            f"Nodes={n_count:4d}, Conns={c_count:3d} | "
            f"Layout={lay_avg:.2f}ms (p95={lay_p95:.2f}) | "
            f"Hit={hit_avg:.3f}ms | Marquee={marq_avg:.2f}ms | "
            f"Conns={conn_avg:.2f}ms | Op={op_avg:.3f}ms | "
            f"Ser={ser_avg:.2f}ms | Deser={deser_avg:.2f}ms | Hash={hash_avg:.2f}ms"
        )

    print("\n=== ANIMATION BENCHMARKS ===")
    for anim_count in [10, 25, 50, 100]:
        mgr = AnimationManager()
        for i in range(anim_count):
            mgr.enqueue_animation(
                AnimationSpec(target_id=f"n-{i}", animation_type=AnimationType.SHAPE_REVEAL, duration_ms=480.0)
            )
        t0 = time.perf_counter_ns()
        frames = 0
        while mgr.is_running and frames < 100:
            mgr.step(16.0)
            frames += 1
        total_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        per_tick = total_ms / max(1, frames)
        print(f"Anims={anim_count:3d} | Ticks={frames:2d} | Total={total_ms:.2f}ms | AvgTick={per_tick:.4f}ms")

    print("\n=== PERSISTENCE & MEMORY BENCHMARKS (500 nodes, 200 conns) ===")
    tracemalloc.start()
    doc500 = build_synthetic_scene(500, 200)
    proj500 = ProjectFile(metadata=ProjectMetadata(title="Mem500"), scene=doc500)
    with tempfile.TemporaryDirectory() as tmp:
        svc = PersistenceService(app_data_dir=Path(tmp) / "app")
        autosave = AutosaveService(autosave_dir=Path(tmp) / "as")
        p = Path(tmp) / "bench500.doda.json"
        save_avg, _ = measure_ms(lambda: svc.save_project(proj500, p), iterations=5)
        load_avg, _ = measure_ms(lambda: svc.load_project(p), iterations=5)
        enq_avg, _ = measure_ms(lambda: autosave.enqueue_autosave(proj500, p, is_dirty=True), iterations=10)
        autosave.wait_idle()
        autosave.shutdown()

    hist = HistoryManager(max_entries=100)
    snap_avg, _ = measure_ms(lambda: hist.snapshot(doc500), iterations=5)
    cur_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(
        f"Save={save_avg:.2f}ms | Load={load_avg:.2f}ms | AutosaveEnqueue={enq_avg:.2f}ms | "
        f"HistorySnapshot={snap_avg:.2f}ms | MemCur={cur_mem/1024/1024:.2f}MB | MemPeak={peak_mem/1024/1024:.2f}MB"
    )


if __name__ == "__main__":
    run_benchmarks()
