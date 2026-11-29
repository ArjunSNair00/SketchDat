import unittest

from src.scene.connectors import resolve_connector_geometry
from src.scene.history import HistoryManager
from src.scene.hit_test import (
    hit_test_endpoint_handle,
    hit_test_node,
    hit_test_resize_handle,
    hit_test_rotation_handle,
)
from src.scene.interaction import InteractionStateMachine, PointerState
from src.scene.layout import resolve_scene_layout
from src.scene.models import (
    Connector,
    ConnectorStyle,
    NodeType,
    SceneDocument,
    SceneNode,
    Transform,
    create_default_demo_scene,
)
from src.scene.operations import (
    CreateNodeOp,
    DeleteNodeOp,
    UpdateNodeOp,
    UpdateStyleOp,
    apply_operation,
)


class InteractionAndHistoryTests(unittest.TestCase):
    def test_interaction_state_machine_prevents_conflicting_gestures(self) -> None:
        ism = InteractionStateMachine(initial_tool="select")
        self.assertTrue(ism.begin_gesture(PointerState.MOVING))
        self.assertTrue(ism.is_busy)
        self.assertFalse(ism.begin_gesture(PointerState.RESIZING))
        self.assertEqual(ism.end_gesture(), PointerState.MOVING)
        self.assertFalse(ism.is_busy)

        self.assertFalse(ism.begin_gesture(PointerState.DRAWING_FREEHAND))
        ism.set_tool("freehand")
        self.assertTrue(ism.begin_gesture(PointerState.DRAWING_FREEHAND))
        self.assertEqual(ism.cancel_gesture(), PointerState.DRAWING_FREEHAND)
        self.assertFalse(ism.is_busy)

    def test_rotation_and_endpoint_handle_hit_testing(self) -> None:
        rect = SceneNode(id="r1", type=NodeType.RECTANGLE, x=100, y=100, width=100, height=80)
        self.assertTrue(hit_test_rotation_handle(rect, 150, 74))
        self.assertFalse(hit_test_rotation_handle(rect, 150, 140))

        # After rotating 90 degrees clockwise, top-center handle moves to (cx + 40 + 26, cy) = (216, 140)
        rect_rot = SceneNode(
            id="r2",
            type=NodeType.RECTANGLE,
            x=100,
            y=100,
            width=100,
            height=80,
            transform=Transform(rotation=90.0),
        )
        self.assertTrue(hit_test_rotation_handle(rect_rot, 216, 140))
        self.assertTrue(hit_test_node(rect_rot, 150, 140))
        # Top-right corner (100+100+5, 100-5) rotated 90 deg around (150,140) -> (195, 195)
        self.assertEqual(hit_test_resize_handle(rect_rot, 195, 195), "ne")

        arrow = SceneNode(
            id="a1", type=NodeType.ARROW, x=20, y=30, width=100, height=40, x2=120, y2=70
        )
        self.assertEqual(hit_test_endpoint_handle(arrow, 20, 30), "p1")
        self.assertEqual(hit_test_endpoint_handle(arrow, 120, 70), "p2")
        self.assertIsNone(hit_test_endpoint_handle(arrow, 70, 50))

    def test_container_rotation_propagates_to_children(self) -> None:
        doc = create_default_demo_scene(1920, 1080)
        doc.nodes["container-demo-1"].transform.rotation = 90.0
        resolved = resolve_scene_layout(doc)
        self.assertAlmostEqual(resolved["svg-badge-1"].effective_rotation, 90.0)
        self.assertAlmostEqual(resolved["text-label-1"].effective_rotation, 90.0)

    def test_curved_connector_control_points_exit_along_outward_normal(self) -> None:
        doc = create_default_demo_scene(1920, 1080)
        resolved = resolve_scene_layout(doc)
        geom = resolve_connector_geometry(doc.connectors["conn-demo-1"], resolved)
        self.assertIsNotNone(geom)
        start, c1, c2, end = geom.points
        # c1 must extend outward to the right of start, c2 outward to the left of end
        self.assertGreater(c1[0], start[0])
        self.assertLess(c2[0], end[0])

    def test_undo_redo_create_move_resize_style_and_delete(self) -> None:
        doc = create_default_demo_scene(1920, 1080)
        history = HistoryManager()

        before = history.snapshot(doc)
        new_node = SceneNode(id="box-new", type=NodeType.RECTANGLE, x=50, y=50, width=100, height=80)
        apply_operation(doc, CreateNodeOp(node=new_node))
        history.record("Create rect", before, history.snapshot(doc))
        self.assertIn("box-new", doc.nodes)

        before_move = history.snapshot(doc)
        apply_operation(doc, UpdateNodeOp(node_id="box-new", updates={"x": 200.0, "width": 160.0}))
        history.record("Move & resize", before_move, history.snapshot(doc))
        self.assertEqual(doc.nodes["box-new"].x, 200.0)
        self.assertEqual(doc.nodes["box-new"].width, 160.0)

        before_style = history.snapshot(doc)
        apply_operation(doc, UpdateStyleOp(node_id="box-new", style_updates={"opacity": 0.5}))
        history.record("Edit opacity", before_style, history.snapshot(doc))
        self.assertEqual(doc.nodes["box-new"].style.opacity, 0.5)

        doc, _ = history.undo()
        self.assertEqual(doc.nodes["box-new"].style.opacity, 1.0)
        doc, _ = history.undo()
        self.assertEqual(doc.nodes["box-new"].x, 50.0)
        doc, _ = history.undo()
        self.assertNotIn("box-new", doc.nodes)

        doc, _ = history.redo()
        self.assertIn("box-new", doc.nodes)
        doc, _ = history.redo()
        self.assertEqual(doc.nodes["box-new"].width, 160.0)
        doc, _ = history.redo()
        self.assertEqual(doc.nodes["box-new"].style.opacity, 0.5)

    def test_undo_delete_restores_connectors_and_children(self) -> None:
        doc = create_default_demo_scene(1920, 1080)
        history = HistoryManager()
        self.assertIn("conn-demo-1", doc.connectors)

        before = history.snapshot(doc)
        apply_operation(doc, DeleteNodeOp(node_id="rect-transparent-1"))
        history.record("Delete rect", before, history.snapshot(doc))

        self.assertNotIn("rect-transparent-1", doc.nodes)
        self.assertNotIn("conn-demo-1", doc.connectors)

        doc, _ = history.undo()
        self.assertIn("rect-transparent-1", doc.nodes)
        self.assertIn("conn-demo-1", doc.connectors)
        resolved = resolve_scene_layout(doc)
        geom = resolve_connector_geometry(doc.connectors["conn-demo-1"], resolved)
        self.assertIsNotNone(geom)

    def test_multi_selection_state(self) -> None:
        doc = create_default_demo_scene(1920, 1080)
        doc.set_selection(["rect-transparent-1", "ellipse-transparent-3"])
        self.assertEqual(len(doc.selected_node_ids), 2)
        self.assertEqual(doc.selected_node_id, "rect-transparent-1")


if __name__ == "__main__":
    unittest.main()
