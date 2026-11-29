import unittest

from src.scene.hit_test import (
    hit_test_document,
    hit_test_lasso,
    hit_test_marquee,
    hit_test_node,
    hit_test_node_border,
    hit_test_resize_handle,
    hit_test_scene,
)
from src.scene.models import NodeType, SceneDocument, SceneNode, Style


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

    def test_overlapping_and_nested_transparent_shapes_selection(self) -> None:
        doc = SceneDocument()
        # Two overlapping rectangles (like left/right Venn-style overlap)
        left = SceneNode(id="left", type=NodeType.RECTANGLE, x=0, y=0, width=200, height=150, z_index=1)
        right = SceneNode(id="right", type=NodeType.RECTANGLE, x=120, y=0, width=200, height=150, z_index=2)
        doc.nodes = {"left": left, "right": right}

        # Clicking outside intersection selects the respective shape
        self.assertEqual(hit_test_document(doc, 50, 75).id, "left")
        self.assertEqual(hit_test_document(doc, 260, 75).id, "right")
        # Clicking left border inside right's interior still selects left border
        self.assertTrue(hit_test_node_border(left, 200, 75))
        # Clicking inside intersection selects topmost
        self.assertEqual(hit_test_document(doc, 160, 75).id, "right")

        # Nested: small inner shape with lower z_index inside large outer shape
        outer = SceneNode(id="outer", type=NodeType.RECTANGLE, x=0, y=300, width=300, height=300, z_index=5)
        inner = SceneNode(id="inner", type=NodeType.RECTANGLE, x=100, y=400, width=80, height=80, z_index=1)
        doc.nodes = {"outer": outer, "inner": inner}

        self.assertEqual(hit_test_document(doc, 140, 440).id, "inner")
        self.assertEqual(hit_test_document(doc, 30, 330).id, "outer")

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



    def test_marquee_selection_intersects_shapes(self) -> None:
        doc = SceneDocument()
        a = SceneNode(id="a", type=NodeType.RECTANGLE, x=50, y=50, width=80, height=80)
        b = SceneNode(id="b", type=NodeType.ELLIPSE, x=200, y=50, width=80, height=80)
        c = SceneNode(id="c", type=NodeType.RECTANGLE, x=500, y=500, width=80, height=80)
        doc.nodes = {"a": a, "b": b, "c": c}

        hits = hit_test_marquee(doc, 100, 20, 240, 120)
        hit_ids = {n.id for n in hits}
        self.assertEqual(hit_ids, {"a", "b"})


    def test_lasso_selection_polygon(self) -> None:
        doc = SceneDocument()
        a = SceneNode(id="a", type=NodeType.RECTANGLE, x=40, y=40, width=40, height=40)
        b = SceneNode(id="b", type=NodeType.ELLIPSE, x=300, y=300, width=40, height=40)
        doc.nodes = {"a": a, "b": b}

        triangle = [(0.0, 0.0), (150.0, 0.0), (75.0, 150.0)]
        hits = hit_test_lasso(doc, triangle)
        self.assertEqual([n.id for n in hits], ["a"])


    def test_marquee_and_lasso_select_connectors(self) -> None:
        from src.scene.connectors import (
            hit_test_connectors_lasso,
            hit_test_connectors_marquee,
            resolve_connector_geometry,
        )
        from src.scene.layout import resolve_scene_layout
        from src.scene.models import Connector

        doc = SceneDocument()
        a = SceneNode(id="a", type=NodeType.RECTANGLE, x=0, y=0, width=80, height=80)
        b = SceneNode(id="b", type=NodeType.RECTANGLE, x=200, y=0, width=80, height=80)
        doc.nodes = {"a": a, "b": b}
        conn = Connector(id="c1", source_id="a", target_id="b", dashed=True)
        resolved = resolve_scene_layout(doc)
        geom = resolve_connector_geometry(conn, resolved)
        self.assertIsNotNone(geom)

        m_hits = hit_test_connectors_marquee([geom], 120, 20, 160, 60)
        self.assertEqual([c.id for c in m_hits], ["c1"])

        l_hits = hit_test_connectors_lasso([geom], [(110, 10), (170, 10), (140, 80)])
        self.assertEqual([c.id for c in l_hits], ["c1"])


    def test_side_edge_resize_handles(self) -> None:
        rect = SceneNode(id="r-edge", type=NodeType.RECTANGLE, x=100, y=100, width=200, height=100)
        self.assertEqual(hit_test_resize_handle(rect, 200, 100), "n")
        self.assertEqual(hit_test_resize_handle(rect, 200, 200), "s")
        self.assertEqual(hit_test_resize_handle(rect, 100, 150), "w")
        self.assertEqual(hit_test_resize_handle(rect, 300, 150), "e")


    def test_thin_line_marquee_intersects_connector(self) -> None:
        from src.scene.connectors import hit_test_connectors_marquee, resolve_connector_geometry
        from src.scene.layout import resolve_scene_layout
        from src.scene.models import Connector

        doc = SceneDocument()
        a = SceneNode(id="a", type=NodeType.RECTANGLE, x=0, y=0, width=80, height=80)
        b = SceneNode(id="b", type=NodeType.RECTANGLE, x=300, y=0, width=80, height=80)
        doc.nodes = {"a": a, "b": b}
        conn = Connector(id="c-thin", source_id="a", target_id="b")
        geom = resolve_connector_geometry(conn, resolve_scene_layout(doc))
        # 1px-wide vertical marquee crossing the middle of horizontal connector at x=190
        hits = hit_test_connectors_marquee([geom], 190, 10, 191, 70)
        self.assertEqual([c.id for c in hits], ["c-thin"])

if __name__ == "__main__":
    unittest.main()
