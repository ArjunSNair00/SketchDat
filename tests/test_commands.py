import unittest

from pydantic import ValidationError

from src.commands.context import ContextManager
from src.commands.executor import CommandExecutor
from src.commands.intents import IntentAction, IntentBatch, StyleParams
from src.commands.interpreter import (
    CompositeInterpreter,
    DeterministicInterpreter,
    OpenAICompatibleLLMAdapter,
)
from src.scene.history import HistoryManager
from src.scene.layout import resolve_scene_layout
from src.scene.models import NodeType, SceneDocument, SceneNode, Style


class CommandSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.doc = SceneDocument()
        self.history = HistoryManager()
        self.context = ContextManager()
        self.interpreter = DeterministicInterpreter()
        self.executor = CommandExecutor()

    def _run(self, text: str):
        batch = self.interpreter.interpret(text, self.context.summary(self.doc))
        res = self.executor.execute_batch(
            batch=batch,
            doc=self.doc,
            history=self.history,
            context=self.context,
            overlay_width=1280.0,
            overlay_height=720.0,
        )
        if res.doc is not None:
            self.doc = res.doc
        return batch, res

    def test_shape_creation_and_semantic_position(self) -> None:
        batch, res = self._run("draw a blue rectangle in the center")
        self.assertTrue(res.success, res.message)
        self.assertEqual(len(batch.intents), 1)
        self.assertEqual(batch.intents[0].action, IntentAction.CREATE_SHAPE)
        self.assertEqual(len(self.doc.nodes), 1)
        node = next(iter(self.doc.nodes.values()))
        self.assertEqual(node.type, NodeType.RECTANGLE)
        self.assertEqual(node.style.stroke_color.upper(), "#38BDF8")
        # Centered on 1280x720 for 160x100 -> (560, 310)
        self.assertAlmostEqual(node.x, 560.0, delta=1.0)
        self.assertAlmostEqual(node.y, 310.0, delta=1.0)

    def test_explicit_coordinates_and_styling(self) -> None:
        _, res1 = self._run("add a green circle at 200, 300")
        self.assertTrue(res1.success, res1.message)
        circle = next(iter(self.doc.nodes.values()))
        self.assertEqual(circle.type, NodeType.ELLIPSE)
        self.assertAlmostEqual(circle.x, 200.0)
        self.assertAlmostEqual(circle.y, 300.0)

        _, res2 = self._run("make that circle red")
        self.assertTrue(res2.success, res2.message)
        self.assertEqual(self.doc.nodes[circle.id].style.stroke_color.upper(), "#EF4444")

        _, res3 = self._run("set opacity to 0.5")
        self.assertTrue(res3.success, res3.message)
        self.assertAlmostEqual(self.doc.nodes[circle.id].style.opacity, 0.5)

    def test_relative_positioning_above_and_inside_container(self) -> None:
        _, r1 = self._run("draw a rectangle at 400, 300")
        self.assertTrue(r1.success)
        box_id = r1.created_node_ids[0]
        box = self.doc.nodes[box_id]

        _, r2 = self._run("put a title 'API Gateway' above it")
        self.assertTrue(r2.success, r2.message)
        title = self.doc.nodes[r2.created_node_ids[0]]
        self.assertEqual(title.type, NodeType.TEXT)
        self.assertEqual(title.text, "API Gateway")
        self.assertLess(title.y + title.height, box.y)

        # Container attachment for 'inside'
        container = SceneNode(
            id="cont-1",
            type=NodeType.CONTAINER,
            label="Panel",
            x=100.0,
            y=100.0,
            width=400.0,
            height=300.0,
        )
        self.doc.nodes[container.id] = container
        self.doc.set_selection([container.id])
        self.context.record_created(container.id)

        _, r3 = self._run("put a label 'Core' inside it")
        self.assertTrue(r3.success, r3.message)
        child = self.doc.nodes[r3.created_node_ids[0]]
        self.assertEqual(child.parent_id, container.id)
        self.assertIn(child.id, self.doc.nodes[container.id].children)

    def test_context_resolution_ordinals_connect_and_move_everything(self) -> None:
        b1 = SceneNode(id="b1", type=NodeType.RECTANGLE, x=100.0, y=200.0, width=120.0, height=80.0)
        b2 = SceneNode(id="b2", type=NodeType.RECTANGLE, x=320.0, y=200.0, width=120.0, height=80.0)
        b3 = SceneNode(id="b3", type=NodeType.RECTANGLE, x=540.0, y=200.0, width=120.0, height=80.0)
        for b in (b1, b2, b3):
            self.doc.nodes[b.id] = b

        _, res = self._run("connect the first box to the last one")
        self.assertTrue(res.success, res.message)
        self.assertEqual(len(self.doc.connectors), 1)
        conn = next(iter(self.doc.connectors.values()))
        self.assertEqual(conn.source_id, "b1")
        self.assertEqual(conn.target_id, "b3")

        _, res_move = self._run("move everything upwards")
        self.assertTrue(res_move.success, res_move.message)
        self.assertLess(self.doc.nodes["b1"].y, 200.0)
        self.assertLess(self.doc.nodes["b3"].y, 200.0)

    def test_ambiguous_reference_triggers_clarification_without_mutation(self) -> None:
        r1 = SceneNode(
            id="r1",
            type=NodeType.RECTANGLE,
            label="Auth",
            x=100.0,
            y=100.0,
            style=Style(stroke_color="#38BDF8"),
        )
        r2 = SceneNode(
            id="r2",
            type=NodeType.RECTANGLE,
            label="Billing",
            x=300.0,
            y=100.0,
            style=Style(stroke_color="#38BDF8"),
        )
        self.doc.nodes[r1.id] = r1
        self.doc.nodes[r2.id] = r2

        _, res = self._run("make the blue rectangle red")
        self.assertFalse(res.success)
        self.assertTrue(res.needs_clarification)
        self.assertEqual(len(res.clarification_options), 2)
        self.assertEqual(self.doc.nodes["r1"].style.stroke_color, "#38BDF8")
        self.assertEqual(self.doc.nodes["r2"].style.stroke_color, "#38BDF8")

    def test_multi_operation_and_single_undo_redo_transaction(self) -> None:
        _, res = self._run(
            "draw a blue rectangle in the center and then make it bigger and put a title 'Header' above it"
        )
        self.assertTrue(res.success, res.message)
        self.assertEqual(len(self.doc.nodes), 2)
        self.assertTrue(self.history.can_undo)

        rect = next(n for n in self.doc.nodes.values() if n.type == NodeType.RECTANGLE)
        self.assertGreater(rect.width, 160.0)

        # Single undo reverts the entire multi-step command
        restored, _ = self.history.undo()
        self.doc = restored
        self.assertEqual(len(self.doc.nodes), 0)
        self.assertFalse(self.history.can_undo)
        self.assertTrue(self.history.can_redo)

        redone, _ = self.history.redo()
        self.doc = redone
        self.assertEqual(len(self.doc.nodes), 2)

    def test_flowchart_diagram_generation(self) -> None:
        _, res = self._run("create a flowchart with Start, Process, End")
        self.assertTrue(res.success, res.message)
        self.assertEqual(len(res.created_node_ids), 3)
        self.assertEqual(len(res.created_connector_ids), 2)
        labels = [self.doc.nodes[nid].text for nid in res.created_node_ids]
        self.assertEqual(labels, ["Start", "Process", "End"])

    def test_invalid_intents_and_pydantic_validation(self) -> None:
        with self.assertRaises(ValidationError):
            StyleParams(opacity=1.5)
        with self.assertRaises(ValidationError):
            IntentBatch(raw_text="bad", confidence=2.0)

        batch, res = self._run("frobnicate the hyperdrive")
        self.assertFalse(res.success)
        self.assertIsNotNone(batch.error)
        self.assertEqual(len(self.doc.nodes), 0)

    def test_composite_interpreter_provider_independence(self) -> None:
        comp = CompositeInterpreter(
            deterministic=self.interpreter,
            llm_adapter=OpenAICompatibleLLMAdapter(),
        )
        ok_batch = comp.interpret("draw a green square", {})
        self.assertIsNone(ok_batch.error)
        self.assertEqual(ok_batch.provider, "deterministic")
        self.assertEqual(ok_batch.intents[0].action, IntentAction.CREATE_SHAPE)


if __name__ == "__main__":
    unittest.main()
