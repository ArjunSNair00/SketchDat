from __future__ import annotations

from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field

from src.scene.models import (
    Connector,
    ConnectorStyle,
    Layer,
    SceneDocument,
    SceneNode,
    Style,
    model_from_dict,
    model_to_dict,
)


class OperationError(ValueError):
    """Raised when a scene operation fails validation or references missing entities."""


class CreateNodeOp(BaseModel):
    op: Literal["CREATE_NODE"] = "CREATE_NODE"
    node: SceneNode


class UpdateNodeOp(BaseModel):
    op: Literal["UPDATE_NODE"] = "UPDATE_NODE"
    node_id: str
    updates: dict[str, Any] = Field(default_factory=dict)


class UpdateStyleOp(BaseModel):
    op: Literal["UPDATE_STYLE"] = "UPDATE_STYLE"
    node_id: str
    style_updates: dict[str, Any] = Field(default_factory=dict)


class DeleteNodeOp(BaseModel):
    op: Literal["DELETE_NODE"] = "DELETE_NODE"
    node_id: str


class AttachChildOp(BaseModel):
    op: Literal["ATTACH_CHILD"] = "ATTACH_CHILD"
    parent_id: str
    child_id: str


class DetachChildOp(BaseModel):
    op: Literal["DETACH_CHILD"] = "DETACH_CHILD"
    child_id: str


class CreateConnectorOp(BaseModel):
    op: Literal["CREATE_CONNECTOR"] = "CREATE_CONNECTOR"
    connector: Connector


class UpdateConnectorOp(BaseModel):
    op: Literal["UPDATE_CONNECTOR"] = "UPDATE_CONNECTOR"
    connector_id: str
    updates: dict[str, Any] = Field(default_factory=dict)


class DeleteConnectorOp(BaseModel):
    op: Literal["DELETE_CONNECTOR"] = "DELETE_CONNECTOR"
    connector_id: str


class CreateLayerOp(BaseModel):
    op: Literal["CREATE_LAYER"] = "CREATE_LAYER"
    layer: Layer


class UpdateLayerOp(BaseModel):
    op: Literal["UPDATE_LAYER"] = "UPDATE_LAYER"
    layer_id: str
    updates: dict[str, Any] = Field(default_factory=dict)


SceneOperation = Union[
    CreateNodeOp,
    UpdateNodeOp,
    UpdateStyleOp,
    DeleteNodeOp,
    AttachChildOp,
    DetachChildOp,
    CreateConnectorOp,
    UpdateConnectorOp,
    DeleteConnectorOp,
    CreateLayerOp,
    UpdateLayerOp,
]


def _creates_cycle(doc: SceneDocument, parent_id: str, child_id: str) -> bool:
    cur: Optional[str] = parent_id
    visited: set[str] = set()
    while cur:
        if cur == child_id or cur in visited:
            return True
        visited.add(cur)
        node = doc.nodes.get(cur)
        cur = node.parent_id if node else None
    return False


def apply_operation(doc: SceneDocument, operation: SceneOperation) -> SceneDocument:
    """Validate and apply a discrete operation atomically; never corrupts `doc` on failure."""
    if isinstance(operation, CreateNodeOp):
        node = operation.node
        if node.id in doc.nodes:
            raise OperationError(f"Duplicate node id: '{node.id}'")
        if doc.get_layer(node.layer_id) is None:
            raise OperationError(f"Unknown layer_id: '{node.layer_id}'")
        if node.parent_id:
            parent = doc.nodes.get(node.parent_id)
            if parent is None:
                raise OperationError(f"Unknown parent_id: '{node.parent_id}'")
            if node.id not in parent.children:
                parent.children.append(node.id)
        doc.nodes[node.id] = node
        return doc

    if isinstance(operation, UpdateNodeOp):
        existing = doc.nodes.get(operation.node_id)
        if existing is None:
            raise OperationError(f"Node not found: '{operation.node_id}'")
        if existing.locked and not operation.updates.get("locked") is False and set(operation.updates.keys()) != {"locked"}:
            raise OperationError(f"Node '{existing.id}' is locked")
        merged = model_to_dict(existing)
        merged.update(operation.updates)
        merged["id"] = existing.id
        validated = model_from_dict(SceneNode, merged)
        if doc.get_layer(validated.layer_id) is None:
            raise OperationError(f"Unknown layer_id: '{validated.layer_id}'")
        doc.nodes[existing.id] = validated
        return doc

    if isinstance(operation, UpdateStyleOp):
        existing = doc.nodes.get(operation.node_id)
        if existing is None:
            raise OperationError(f"Node not found: '{operation.node_id}'")
        if existing.locked:
            raise OperationError(f"Node '{existing.id}' is locked")
        merged_style = model_to_dict(existing.style)
        merged_style.update(operation.style_updates)
        validated_style = model_from_dict(Style, merged_style)
        existing.style = validated_style
        return doc

    if isinstance(operation, DeleteNodeOp):
        existing = doc.nodes.get(operation.node_id)
        if existing is None:
            raise OperationError(f"Node not found: '{operation.node_id}'")
        if existing.locked:
            raise OperationError(f"Node '{existing.id}' is locked")
        # Collect node and descendants
        to_delete: list[str] = []
        stack = [existing.id]
        while stack:
            nid = stack.pop()
            if nid in doc.nodes and nid not in to_delete:
                to_delete.append(nid)
                stack.extend(doc.nodes[nid].children)

        if existing.parent_id and existing.parent_id in doc.nodes:
            parent = doc.nodes[existing.parent_id]
            parent.children = [cid for cid in parent.children if cid != existing.id]

        delete_set = set(to_delete)
        for nid in to_delete:
            doc.nodes.pop(nid, None)
        doc.connectors = {
            cid: conn
            for cid, conn in doc.connectors.items()
            if conn.source_id not in delete_set and conn.target_id not in delete_set
        }
        if doc.selected_node_id in delete_set:
            doc.selected_node_id = None
        return doc

    if isinstance(operation, AttachChildOp):
        parent = doc.nodes.get(operation.parent_id)
        child = doc.nodes.get(operation.child_id)
        if parent is None:
            raise OperationError(f"Parent node not found: '{operation.parent_id}'")
        if child is None:
            raise OperationError(f"Child node not found: '{operation.child_id}'")
        if _creates_cycle(doc, parent.id, child.id):
            raise OperationError("Attaching child would create a hierarchy cycle")
        if child.parent_id and child.parent_id in doc.nodes:
            old_parent = doc.nodes[child.parent_id]
            old_parent.children = [cid for cid in old_parent.children if cid != child.id]
        child.parent_id = parent.id
        if child.id not in parent.children:
            parent.children.append(child.id)
        return doc

    if isinstance(operation, DetachChildOp):
        child = doc.nodes.get(operation.child_id)
        if child is None:
            raise OperationError(f"Child node not found: '{operation.child_id}'")
        if child.parent_id and child.parent_id in doc.nodes:
            old_parent = doc.nodes[child.parent_id]
            old_parent.children = [cid for cid in old_parent.children if cid != child.id]
        child.parent_id = None
        return doc

    if isinstance(operation, CreateConnectorOp):
        conn = operation.connector
        if conn.id in doc.connectors:
            raise OperationError(f"Duplicate connector id: '{conn.id}'")
        if conn.source_id not in doc.nodes or conn.target_id not in doc.nodes:
            raise OperationError("Connector endpoints must reference existing nodes")
        if conn.source_id == conn.target_id:
            raise OperationError("Connector cannot link a node to itself")
        doc.connectors[conn.id] = conn
        return doc

    if isinstance(operation, UpdateConnectorOp):
        existing = doc.connectors.get(operation.connector_id)
        if existing is None:
            raise OperationError(f"Connector not found: '{operation.connector_id}'")
        merged = model_to_dict(existing)
        merged.update(operation.updates)
        merged["id"] = existing.id
        validated = model_from_dict(Connector, merged)
        if validated.source_id not in doc.nodes or validated.target_id not in doc.nodes:
            raise OperationError("Connector endpoints must reference existing nodes")
        doc.connectors[existing.id] = validated
        return doc

    if isinstance(operation, DeleteConnectorOp):
        if operation.connector_id not in doc.connectors:
            raise OperationError(f"Connector not found: '{operation.connector_id}'")
        doc.connectors.pop(operation.connector_id)
        return doc

    if isinstance(operation, CreateLayerOp):
        if doc.get_layer(operation.layer.id) is not None:
            raise OperationError(f"Duplicate layer id: '{operation.layer.id}'")
        doc.layers.append(operation.layer)
        doc.layers.sort(key=lambda l: l.order)
        return doc

    if isinstance(operation, UpdateLayerOp):
        layer = doc.get_layer(operation.layer_id)
        if layer is None:
            raise OperationError(f"Layer not found: '{operation.layer_id}'")
        merged = model_to_dict(layer)
        merged.update(operation.updates)
        merged["id"] = layer.id
        validated = model_from_dict(Layer, merged)
        doc.layers = [validated if l.id == layer.id else l for l in doc.layers]
        doc.layers.sort(key=lambda l: l.order)
        return doc

    raise OperationError(f"Unsupported operation: {type(operation).__name__}")
