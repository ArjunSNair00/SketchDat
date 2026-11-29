from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any, Optional

from pydantic import BaseModel, Field, validator

from src.scene.models import (
    SceneDocument,
    model_from_dict,
    model_to_dict,
)

PROJECT_FORMAT_VERSION = "1.0.0"
MAX_PROJECT_FILE_BYTES = 25 * 1024 * 1024  # 25 MB safety limit
MAX_SVG_CHARS = 512_000
MAX_NODE_COUNT = 10_000


class PersistenceError(Exception):
    """Base error for persistence and recovery operations."""


class ProjectValidationError(PersistenceError):
    """Raised when a project file fails schema, SVG safety, or referential integrity checks."""


class UnsupportedVersionError(PersistenceError):
    """Raised when a project file uses an unsupported or future format version."""


class ProjectSecurityError(PersistenceError):
    """Raised when untrusted input (e.g., SVG or oversized file) violates security limits."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_semver(ver: str) -> tuple[int, int, int]:
    parts = ver.strip().split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise UnsupportedVersionError(f"Invalid format_version '{ver}'; expected MAJOR.MINOR.PATCH.")
    return int(parts[0]), int(parts[1]), int(parts[2])


class ProjectMetadata(BaseModel):
    title: str = "Untitled Project"
    created_at: str = Field(default_factory=utc_now_iso)
    modified_at: str = Field(default_factory=utc_now_iso)
    app_version: str = "0.7.0"


class ProjectDocumentSettings(BaseModel):
    background_enabled: bool = False
    background_color: str = "#1E293B"
    background_opacity: float = 0.90

    @validator("background_opacity")
    def _validate_bg_opacity(cls, v: float) -> float:
        if not (0.05 <= v <= 1.0):
            raise ValueError("background_opacity must be between 0.05 and 1.0")
        return v


class ProjectFile(BaseModel):
    format_version: str = PROJECT_FORMAT_VERSION
    metadata: ProjectMetadata = Field(default_factory=ProjectMetadata)
    settings: ProjectDocumentSettings = Field(default_factory=ProjectDocumentSettings)
    scene: SceneDocument
    extra_fields: dict[str, Any] = Field(default_factory=dict)


def sanitize_scene_for_persistence(doc: SceneDocument) -> SceneDocument:
    """Return a clean copy of SceneDocument with transient selection/interaction state stripped."""
    data = model_to_dict(doc)
    data["selected_node_id"] = None
    data["selected_node_ids"] = []
    data["selected_connector_id"] = None
    data["selected_connector_ids"] = []
    return model_from_dict(SceneDocument, data)


def scene_dict_without_selection(doc: SceneDocument) -> dict[str, Any]:
    """Single-pass dict export with transient selection fields stripped."""
    data = model_to_dict(doc)
    data["selected_node_id"] = None
    data["selected_node_ids"] = []
    data["selected_connector_id"] = None
    data["selected_connector_ids"] = []
    return data


def compute_scene_content_hash(doc: SceneDocument) -> str:
    """Deterministic hash of authoritative scene content (ignoring transient selection)."""
    raw = json.dumps(scene_dict_without_selection(doc), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


_UNSAFE_SVG_PATTERN = re.compile(
    r"<\s*script\b|javascript\s*:|on(?:load|error|click|mouseover)\s*=",
    re.IGNORECASE,
)


def validate_svg_safety(svg_content: str, node_id: str) -> None:
    if len(svg_content) > MAX_SVG_CHARS:
        raise ProjectSecurityError(
            f"Node '{node_id}' SVG content exceeds maximum allowed length ({MAX_SVG_CHARS} chars)."
        )
    if _UNSAFE_SVG_PATTERN.search(svg_content):
        raise ProjectSecurityError(
            f"Node '{node_id}' SVG content contains potentially unsafe script or event-handler markup."
        )


def validate_scene_integrity(doc: SceneDocument) -> None:
    """Verify referential integrity, cycle absence, and SVG safety on a loaded SceneDocument."""
    if len(doc.nodes) > MAX_NODE_COUNT:
        raise ProjectSecurityError(f"Scene exceeds maximum allowed node count ({MAX_NODE_COUNT}).")

    layer_ids = {layer.id for layer in doc.layers}
    for nid, node in doc.nodes.items():
        if node.layer_id not in layer_ids:
            raise ProjectValidationError(f"Node '{nid}' references missing layer '{node.layer_id}'.")
        if node.parent_id is not None and node.parent_id not in doc.nodes:
            raise ProjectValidationError(f"Node '{nid}' references missing parent '{node.parent_id}'.")
        for cid in node.children:
            if cid not in doc.nodes:
                raise ProjectValidationError(f"Node '{nid}' references missing child '{cid}'.")
        if node.svg_content:
            validate_svg_safety(node.svg_content, nid)

        # Cycle check
        cur = node.parent_id
        visited: set[str] = {nid}
        while cur is not None:
            if cur in visited:
                raise ProjectValidationError(f"Parent-child cycle detected involving node '{nid}'.")
            visited.add(cur)
            cur = doc.nodes[cur].parent_id

    for cid, conn in doc.connectors.items():
        if conn.layer_id not in layer_ids:
            raise ProjectValidationError(f"Connector '{cid}' references missing layer '{conn.layer_id}'.")
        if conn.source_id is not None and conn.source_id not in doc.nodes:
            raise ProjectValidationError(f"Connector '{cid}' references missing source node '{conn.source_id}'.")
        if conn.target_id is not None and conn.target_id not in doc.nodes:
            raise ProjectValidationError(f"Connector '{cid}' references missing target node '{conn.target_id}'.")


def migrate_project_payload(data: Any) -> dict[str, Any]:
    """Validate incoming version and migrate supported older formats to PROJECT_FORMAT_VERSION."""
    if not isinstance(data, dict):
        raise ProjectValidationError("Project root must be a JSON object.")

    # Legacy bare SceneDocument (pre-Milestone 7, e.g. schema_version '1.0.0' without format_version)
    if "format_version" not in data and "nodes" in data and "layers" in data:
        title = str(data.get("metadata", {}).get("title") or "Migrated Project")
        migrated = {
            "format_version": PROJECT_FORMAT_VERSION,
            "metadata": {
                "title": title,
                "created_at": utc_now_iso(),
                "modified_at": utc_now_iso(),
                "app_version": "0.7.0",
            },
            "settings": {},
            "scene": data,
            "extra_fields": {"migrated_from": "legacy_scene_document"},
        }
        return migrated

    ver_str = str(data.get("format_version", ""))
    if not ver_str:
        raise ProjectValidationError("Missing required 'format_version' field in project file.")

    major, minor, patch = _parse_semver(ver_str)
    cur_major, cur_minor, cur_patch = _parse_semver(PROJECT_FORMAT_VERSION)

    if major > cur_major or (major == cur_major and minor > cur_minor):
        raise UnsupportedVersionError(
            f"Project format version '{ver_str}' is newer than supported version '{PROJECT_FORMAT_VERSION}'. "
            "Please update the application to open this file."
        )

    if major == 0 and minor == 9:
        # Example 0.9.x -> 1.0.0 migration path
        migrated = dict(data)
        migrated["format_version"] = PROJECT_FORMAT_VERSION
        migrated.setdefault("settings", {})
        migrated.setdefault("metadata", {"title": "Migrated Project"})
        extra = dict(migrated.get("extra_fields") or {})
        extra["migrated_from"] = ver_str
        migrated["extra_fields"] = extra
        return migrated

    if major != cur_major:
        raise UnsupportedVersionError(f"Unsupported project format version '{ver_str}'.")

    # Preserve any unknown top-level keys instead of silently discarding them
    known_keys = {"format_version", "metadata", "settings", "scene", "extra_fields"}
    unknown = {k: v for k, v in data.items() if k not in known_keys}
    if unknown:
        out = dict(data)
        merged_extra = dict(out.get("extra_fields") or {})
        merged_extra.update(unknown)
        out["extra_fields"] = merged_extra
        for k in unknown:
            out.pop(k, None)
        return out

    return data


def project_dict_for_persistence(project: ProjectFile) -> dict[str, Any]:
    """Single-pass ProjectFile dict export with transient selection stripped."""
    payload = model_to_dict(project)
    payload["format_version"] = PROJECT_FORMAT_VERSION
    scene = payload.get("scene")
    if isinstance(scene, dict):
        scene["selected_node_id"] = None
        scene["selected_node_ids"] = []
        scene["selected_connector_id"] = None
        scene["selected_connector_ids"] = []
    return payload


def serialize_project(project: ProjectFile, indent: int = 2) -> str:
    return json.dumps(project_dict_for_persistence(project), indent=indent, sort_keys=True)


def deserialize_project(raw_json: str) -> ProjectFile:
    if len(raw_json.encode("utf-8")) > MAX_PROJECT_FILE_BYTES:
        raise ProjectSecurityError(f"Project data exceeds maximum allowed size ({MAX_PROJECT_FILE_BYTES} bytes).")
    try:
        raw_obj = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise ProjectValidationError(f"Invalid JSON in project file: {exc}") from exc

    migrated = migrate_project_payload(raw_obj)
    try:
        project = model_from_dict(ProjectFile, migrated)
    except Exception as exc:
        raise ProjectValidationError(f"Project schema validation failed: {exc}") from exc

    validate_scene_integrity(project.scene)
    return project
