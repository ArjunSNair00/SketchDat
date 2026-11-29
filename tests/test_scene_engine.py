import unittest

from pydantic import ValidationError

from src.scene.connectors import resolve_connector_geometry
from src.scene.hit_test import hit_test_document
from src.scene.layout import resolve_scene_layout
from src.scene.models import (
    Connector,
    ConnectorStyle,
    Layer,
    LayoutConfig,
    NodeType,
    SceneDocument,
    SceneNode,
    Style,
    create_default_demo_scene,
)
from src.scene.operations import (
    AttachChildOp,
    CreateConnectorOp,
    CreateLayerOp,
    CreateNodeOp,
    DeleteNodeOp,
    OperationError,
    UpdateLayerOp,
    UpdateNodeOp,
    UpdateStyleOp,
    apply_operation,
)


class SceneEngineTests(unittest.TestCase):
    def test_node_creation_and_validation(self) -> None:
        doc = SceneDocument()
        node = SceneNode(
            id="n1",
            type=NodeType.RECTANGLE,
            x=10,
            y=20,
            width=100,
            height=50,
        )
        apply_operation(doc, CreateNodeOp(node=node))
        self.assertIn("n1", doc.nodes)

        with self.assertRaises(ValidationError):
            SceneNode(id="bad", type=NodeType.RECTANGLE, width=-10)

        with self.assertRaises(ValidationError):
            Style(opacity=1.5)

    def test_parent_child_and_cycle_prevention(self) -> None:
        doc = SceneDocument()
        parent = SceneNode(id="p1", type=NodeType.CONTAINER, x=50, y=50, width=300, height=100)
        child = SceneNode(id="c1", type=NodeType.TEXT, text="Child", width=80, height=30)
        apply_operation(doc, CreateNodeOp(node=parent))
        apply_operation(doc, CreateNodeOp(node=child))
        apply_operation(doc, AttachChildOp(parent_id="p1", child_id="c1"))

        self.assertEqual(doc.nodes["c1"].parent_id, "p1")
        self.assertIn("c1", doc.nodes["p1"].children)

        # Cycle check: cannot attach parent under its own child
        with self.assertRaises(OperationError):
            apply_operation(doc, AttachChildOp(parent_id="c1", child_id="p1"))

    def test_flexbox_layout_row_and_column(self) -> None:
        doc = SceneDocument()
        container = SceneNode(
            id="box",
            type=NodeType.CONTAINER,
            x=100,
            y=100,
            width=300,
            height=100,
            layout=LayoutConfig(direction="row", justify="start", align="center", gap=10, padding=10),
        )
        c1 = SceneNode(id="c1", type=NodeType.RECTANGLE, width=50, height=40)
        c2 = SceneNode(id="c2", type=NodeType.RECTANGLE, width=60, height=40)
        apply_operation(doc, CreateNodeOp(node=container))
        apply_operation(doc, CreateNodeOp(node=c1))
        apply_operation(doc, CreateNodeOp(node=c2))
        apply_operation(doc, AttachChildOp(parent_id="box", child_id="c1"))
        apply_operation(doc, AttachChildOp(parent_id="box", child_id="c2"))

        resolved = resolve_scene_layout(doc)
        # c1: x = 100 + 10 = 110, y = 100 + 10 + (80 - 40)/2 = 130
        self.assertEqual((resolved["c1"].x, resolved["c1"].y), (110.0, 130.0))
        # c2: x = 110 + 50 + 10 = 170
        self.assertEqual((resolved["c2"].x, resolved["c2"].y), (170.0, 130.0))

    def test_layer_ordering_and_visibility_hit_test(self) -> None:
        doc = SceneDocument()
        apply_operation(doc, CreateLayerOp(layer=Layer(id="top", name="Top", order=5)))
        n_low = SceneNode(id="low", type=NodeType.RECTANGLE, layer_id="content", x=0, y=0, width=100, height=100, z_index=99)
        n_high = SceneNode(id="high", type=NodeType.RECTANGLE, layer_id="top", x=0, y=0, width=100, height=100, z_index=1)
        apply_operation(doc, CreateNodeOp(node=n_low))
        apply_operation(doc, CreateNodeOp(node=n_high))

        # Higher layer order wins even with lower z_index
        hit = hit_test_document(doc, 50, 50)
        self.assertIsNotNone(hit)
        self.assertEqual(hit.id, "high")

        # Hiding top layer hides n_high from hit testing
        apply_operation(doc, UpdateLayerOp(layer_id="top", updates={"visible": False}))
        hit_after_hide = hit_test_document(doc, 50, 50)
        self.assertIsNotNone(hit_after_hide)
        self.assertEqual(hit_after_hide.id, "low")

    def test_connector_updates_when_nodes_move(self) -> None:
        doc = SceneDocument()
        a = SceneNode(id="a", type=NodeType.RECTANGLE, x=0, y=0, width=100, height=100)
        b = SceneNode(id="b", type=NodeType.RECTANGLE, x=200, y=0, width=100, height=100)
        apply_operation(doc, CreateNodeOp(node=a))
        apply_operation(doc, CreateNodeOp(node=b))
        apply_operation(
            doc,
            CreateConnectorOp(
                connector=Connector(
                    id="c1",
                    source_id="a",
                    target_id="b",
                    connector_style=ConnectorStyle.ORTHOGONAL,
                )
            ),
        )

        resolved_1 = resolve_scene_layout(doc)
        geom_1 = resolve_connector_geometry(doc.connectors["c1"], resolved_1)
        self.assertIsNotNone(geom_1)
        self.assertEqual(geom_1.points[0], (100.0, 50.0))
        self.assertEqual(geom_1.points[-1], (200.0, 50.0))

        apply_operation(doc, UpdateNodeOp(node_id="b", updates={"x": 400.0}))
        resolved_2 = resolve_scene_layout(doc)
        geom_2 = resolve_connector_geometry(doc.connectors["c1"], resolved_2)
        self.assertEqual(geom_2.points[-1], (400.0, 50.0))

    def test_invalid_operations_do_not_corrupt_scene(self) -> None:
        doc = create_default_demo_scene(1920, 1080)
        initial_count = len(doc.nodes)

        with self.assertRaises(OperationError):
            apply_operation(doc, CreateNodeOp(node=SceneNode(id="rect-transparent-1", type=NodeType.RECTANGLE)))

        with self.assertRaises(OperationError):
            apply_operation(doc, UpdateStyleOp(node_id="missing-id", style_updates={"opacity": 0.5}))

        with self.assertRaises(OperationError):
            apply_operation(
                doc,
                CreateConnectorOp(connector=Connector(id="bad-conn", source_id="rect-transparent-1", target_id="missing")),
            )

        self.assertEqual(len(doc.nodes), initial_count)

    def test_delete_node_cascades_to_connectors_and_children(self) -> None:
        doc = create_default_demo_scene(1920, 1080)
        self.assertIn("conn-demo-1", doc.connectors)
        apply_operation(doc, DeleteNodeOp(node_id="rect-transparent-1"))
        self.assertNotIn("rect-transparent-1", doc.nodes)
        self.assertNotIn("conn-demo-1", doc.connectors)

    def test_json_serialization_roundtrip(self) -> None:
        doc = create_default_demo_scene(1920, 1080)
        raw_json = doc.to_json()
        restored = SceneDocument.from_json(raw_json)
        self.assertEqual(restored.schema_version, doc.schema_version)
        self.assertEqual(set(restored.nodes.keys()), set(doc.nodes.keys()))
        self.assertEqual(set(restored.connectors.keys()), set(doc.connectors.keys()))



    def test_custom_freehand_side_center_snapping_and_cable_pull_hit_test(self) -> None:
        from src.scene.connectors import hit_test_connector, hit_test_connector_endpoint

        doc = SceneDocument()
        custom = SceneNode(
            id="free-1",
            type=NodeType.FREEHAND,
            x=0,
            y=0,
            width=100,
            height=100,
            points=[(10, 50), (50, 10), (90, 50), (50, 90), (10, 50)],
        )
        box = SceneNode(id="box-2", type=NodeType.RECTANGLE, x=200, y=0, width=100, height=100)
        apply_operation(doc, CreateNodeOp(node=custom))
        apply_operation(doc, CreateNodeOp(node=box))
        apply_operation(
            doc,
            CreateConnectorOp(
                connector=Connector(id="c-custom", source_id="free-1", target_id="box-2", dashed=True)
            ),
        )
        resolved = resolve_scene_layout(doc)
        geom = resolve_connector_geometry(doc.connectors["c-custom"], resolved, nodes_map=doc.nodes)
        self.assertIsNotNone(geom)
        self.assertTrue(geom.dashed)
        # Snapped onto custom diamond's right vertex (90, 50) and box's left side-center (200, 50)
        self.assertEqual(geom.points[0], (90.0, 50.0))
        self.assertEqual(geom.points[-1], (200.0, 50.0))
        self.assertTrue(hit_test_connector(geom, 145.0, 50.0))
        self.assertEqual(hit_test_connector_endpoint(geom, 90.0, 50.0), "source")
        self.assertEqual(hit_test_connector_endpoint(geom, 200.0, 50.0), "target")

if __name__ == "__main__":
    unittest.main()
