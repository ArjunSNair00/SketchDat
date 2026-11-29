import unittest

from src.scene.hit_test import (
    hit_test_node,
    hit_test_resize_handle,
    hit_test_scene,
)
from src.scene.models import NodeType, SceneNode, Style


class HitTestTests(unittest.TestCase):
    def test_transparent_rectangle_interior_is_selectable(self) -> None:
        rect = SceneNode(
            id="rect-1",
            type=NodeType.RECTANGLE,
            label="Transparent Rect",
            x=100,
            y=100,
            width=200,
            height=120,
            style=Style(fill_color="transparent"),
        )
        self.assertTrue(hit_test_node(rect, 200, 160))
        self.assertTrue(hit_test_node(rect, 100, 100))
        self.assertFalse(hit_test_node(rect, 99, 160))
        self.assertFalse(hit_test_node(rect, 301, 160))

    def test_rounded_rectangle_excludes_clipped_corner(self) -> None:
        rect = SceneNode(
            id="rect-round",
            type=NodeType.RECTANGLE,
            label="Rounded Rect",
            x=0,
            y=0,
            width=100,
            height=100,
            corner_radius=20,
            style=Style(fill_color="transparent"),
        )
        self.assertTrue(hit_test_node(rect, 50, 50))
        self.assertFalse(hit_test_node(rect, 1, 1))

    def test_transparent_ellipse_geometry_hit_test(self) -> None:
        ellipse = SceneNode(
            id="ellipse-1",
            type=NodeType.ELLIPSE,
            label="Transparent Circle",
            x=100,
            y=100,
            width=200,
            height=200,
            style=Style(fill_color="transparent"),
        )
        self.assertTrue(hit_test_node(ellipse, 200, 200))
        self.assertTrue(hit_test_node(ellipse, 299, 200))
        self.assertFalse(hit_test_node(ellipse, 105, 105))

    def test_freehand_polyline_hit_test_with_tolerance(self) -> None:
        stroke = SceneNode(
            id="freehand-1",
            type=NodeType.FREEHAND,
            label="Freehand Stroke 1",
            x=10,
            y=10,
            width=100,
            height=100,
            points=[(10, 10), (110, 110)],
            style=Style(stroke_width=4.0),
        )
        self.assertTrue(hit_test_node(stroke, 60, 60))
        self.assertTrue(hit_test_node(stroke, 63, 60))
        self.assertFalse(hit_test_node(stroke, 100, 20))

    def test_line_and_text_hit_testing(self) -> None:
        line = SceneNode(
            id="line-1",
            type=NodeType.LINE,
            x=0,
            y=0,
            width=100,
            height=0,
            x2=100,
            y2=0,
        )
        self.assertTrue(hit_test_node(line, 50, 3))
        self.assertFalse(hit_test_node(line, 50, 25))

        text_node = SceneNode(
            id="text-1",
            type=NodeType.TEXT,
            x=20,
            y=30,
            width=120,
            height=40,
            text="Hello",
        )
        self.assertTrue(hit_test_node(text_node, 80, 50))
        self.assertFalse(hit_test_node(text_node, 150, 50))

    def test_resize_handle_hit_test(self) -> None:
        rect = SceneNode(
            id="rect-2",
            type=NodeType.RECTANGLE,
            label="Resizable Rect",
            x=100,
            y=200,
            width=150,
            height=80,
        )
        self.assertEqual(hit_test_resize_handle(rect, 95, 195), "nw")
        self.assertEqual(hit_test_resize_handle(rect, 255, 195), "ne")
        self.assertEqual(hit_test_resize_handle(rect, 95, 285), "sw")
        self.assertEqual(hit_test_resize_handle(rect, 255, 285), "se")
        self.assertIsNone(hit_test_resize_handle(rect, 175, 240))

    def test_z_order_selects_topmost_shape(self) -> None:
        back = SceneNode(
            id="back",
            type=NodeType.RECTANGLE,
            label="Back",
            x=50,
            y=50,
            width=200,
            height=200,
            z_index=1,
        )
        front = SceneNode(
            id="front",
            type=NodeType.RECTANGLE,
            label="Front",
            x=100,
            y=100,
            width=200,
            height=200,
            z_index=2,
        )
        hit = hit_test_scene([back, front], 150, 150)
        self.assertIsNotNone(hit)
        self.assertEqual(hit.id, "front")


if __name__ == "__main__":
    unittest.main()
