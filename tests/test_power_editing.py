import unittest

from src.scene.hit_test import hit_test_marquee, hit_test_resize_handle, hit_test_rotation_handle
from src.scene.models import LayoutConfig, NodeType, SceneDocument, SceneNode


class PowerEditingTests(unittest.TestCase):
    def test_marquee_selects_nested_child_without_parent_unless_border_crossed(self) -> None:
        doc = SceneDocument()
        container = SceneNode(
            id="parent",
            type=NodeType.CONTAINER,
            x=100,
            y=100,
            width=400,
            height=200,
            layout=LayoutConfig(direction="row", padding=20, gap=10),
            children=["child-1"],
        )
        child = SceneNode(
            id="child-1",
            type=NodeType.RECTANGLE,
            parent_id="parent",
            width=80,
            height=60,
        )
        doc.nodes = {"parent": container, "child-1": child}

        # Marquee strictly inside container around child -> selects ONLY child-1
        inner_hits = hit_test_marquee(doc, 115, 115, 220, 190)
        self.assertEqual([n.id for n in inner_hits], ["child-1"])

        # Marquee crossing container's left border -> selects parent AND child-1
        border_hits = hit_test_marquee(doc, 90, 115, 220, 190)
        self.assertEqual({n.id for n in border_hits}, {"parent", "child-1"})



    def test_figma_outer_corner_rotation_zone(self) -> None:
        rect = SceneNode(id="r1", type=NodeType.RECTANGLE, x=100, y=100, width=100, height=100)
        # On corner handle (95, 95) -> resize, not rotate
        self.assertEqual(hit_test_resize_handle(rect, 95, 95), "nw")
        # 18px outside top-left corner (82, 82) -> dist ~18.4 > 10 and <= 28 -> rotation zone!
        self.assertIsNone(hit_test_resize_handle(rect, 82, 82))
        self.assertTrue(hit_test_rotation_handle(rect, 82, 82))
        # Inside interior (120, 120) -> NOT rotation zone
        self.assertFalse(hit_test_rotation_handle(rect, 120, 120))


    def test_single_row_sequential_connector_chaining(self) -> None:
        from src.scene.connectors import compute_connector_pairs
        from src.scene.layout import resolve_scene_layout

        doc = SceneDocument()
        # 3 boxes on the same row (within 20px Y tolerance), selected in order b -> a -> c
        doc.nodes = {
            "a": SceneNode(id="a", type=NodeType.RECTANGLE, x=50, y=100, width=60, height=40),
            "b": SceneNode(id="b", type=NodeType.RECTANGLE, x=200, y=108, width=60, height=40),
            "c": SceneNode(id="c", type=NodeType.RECTANGLE, x=350, y=115, width=60, height=40),
        }
        resolved = resolve_scene_layout(doc)
        pairs = compute_connector_pairs(["b", "a", "c"], resolved, doc.nodes)
        # Single row preserves exact selection order: b -> a -> c
        self.assertEqual(pairs, [("b", "a"), ("a", "c")])

    def test_multi_row_matrix_column_pairing(self) -> None:
        from src.scene.connectors import compute_connector_pairs
        from src.scene.layout import resolve_scene_layout

        doc = SceneDocument()
        # 2 rows x 2 cols, selected in arbitrary order
        doc.nodes = {
            "r1c2": SceneNode(id="r1c2", type=NodeType.RECTANGLE, x=250, y=50, width=60, height=40),
            "r1c1": SceneNode(id="r1c1", type=NodeType.RECTANGLE, x=50, y=55, width=60, height=40),
            "r2c1": SceneNode(id="r2c1", type=NodeType.RECTANGLE, x=60, y=200, width=60, height=40),
            "r2c2": SceneNode(id="r2c2", type=NodeType.RECTANGLE, x=240, y=205, width=60, height=40),
        }
        resolved = resolve_scene_layout(doc)
        pairs = compute_connector_pairs(["r2c2", "r1c2", "r2c1", "r1c1"], resolved, doc.nodes)
        # Preserves exact selection order across all selected shapes
        self.assertEqual(pairs, [("r2c2", "r1c2"), ("r1c2", "r2c1"), ("r2c1", "r1c1")])


    def test_marquee_preserves_drag_direction_order(self) -> None:
        doc = SceneDocument()
        # Created right-first, left-second
        right = SceneNode(id="right", type=NodeType.RECTANGLE, x=300, y=100, width=80, height=60)
        left = SceneNode(id="left", type=NodeType.RECTANGLE, x=50, y=100, width=80, height=60)
        doc.nodes = {"right": right, "left": left}

        # Drag left-to-right -> left is first, right is second
        ltr = hit_test_marquee(doc, 20, 80, 400, 180)
        self.assertEqual([n.id for n in ltr], ["left", "right"])

        # Drag right-to-left -> right is first, left is second
        rtl = hit_test_marquee(doc, 400, 80, 20, 180)
        self.assertEqual([n.id for n in rtl], ["right", "left"])


    def test_staggered_row_and_vertical_column_preserve_selection_order(self) -> None:
        from src.scene.connectors import compute_connector_pairs
        from src.scene.layout import resolve_scene_layout

        doc = SceneDocument()
        # Staggered horizontal row (30px vertical offset, still overlapping vertically)
        doc.nodes = {
            "n1": SceneNode(id="n1", type=NodeType.RECTANGLE, x=50, y=100, width=80, height=60),
            "n2": SceneNode(id="n2", type=NodeType.RECTANGLE, x=200, y=130, width=80, height=60),
            "n3": SceneNode(id="n3", type=NodeType.RECTANGLE, x=350, y=105, width=80, height=60),
        }
        resolved = resolve_scene_layout(doc)
        self.assertEqual(
            compute_connector_pairs(["n1", "n2", "n3"], resolved, doc.nodes),
            [("n1", "n2"), ("n2", "n3")],
        )

        # Vertical column selected bottom-to-top preserves exact selection order
        doc.nodes = {
            "top": SceneNode(id="top", type=NodeType.RECTANGLE, x=100, y=50, width=80, height=50),
            "mid": SceneNode(id="mid", type=NodeType.RECTANGLE, x=100, y=150, width=80, height=50),
            "bot": SceneNode(id="bot", type=NodeType.RECTANGLE, x=100, y=250, width=80, height=50),
        }
        resolved_col = resolve_scene_layout(doc)
        self.assertEqual(
            compute_connector_pairs(["bot", "mid", "top"], resolved_col, doc.nodes),
            [("bot", "mid"), ("mid", "top")],
        )

if __name__ == "__main__":
    unittest.main()
