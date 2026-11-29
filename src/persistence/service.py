from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Optional

from src.core.logging import get_logger
from src.core.paths import get_user_data_dir
from src.persistence.schema import (
    MAX_PROJECT_FILE_BYTES,
    PROJECT_FORMAT_VERSION,
    PersistenceError,
    ProjectDocumentSettings,
    ProjectFile,
    ProjectMetadata,
    ProjectSecurityError,
    ProjectValidationError,
    deserialize_project,
    serialize_project,
    utc_now_iso,
)
from src.scene.models import SceneDocument

logger = get_logger("persistence")


class PersistenceService:
    """Atomic save/load, validation, and recent-project tracking using pathlib."""

    def __init__(self, app_data_dir: Optional[Path] = None, max_recent: int = 10) -> None:
        self._app_data_dir = (
            app_data_dir
            if app_data_dir is not None
            else get_user_data_dir()
        )
        self._max_recent = max_recent

    @property
    def app_data_dir(self) -> Path:
        return self._app_data_dir

    @property
    def recent_file_path(self) -> Path:
        return self._app_data_dir / "recent_projects.json"

    def new_project(self, title: str = "Untitled Project") -> ProjectFile:
        now = utc_now_iso()
        return ProjectFile(
            format_version=PROJECT_FORMAT_VERSION,
            metadata=ProjectMetadata(title=title, created_at=now, modified_at=now),
            settings=ProjectDocumentSettings(),
            scene=SceneDocument(metadata={"title": title}),
        )

    def save_project(self, project: ProjectFile, path: Path) -> ProjectFile:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)

        updated_meta = ProjectMetadata(
            title=project.metadata.title or target.stem,
            created_at=project.metadata.created_at,
            modified_at=utc_now_iso(),
            app_version=project.metadata.app_version,
        )
        to_save = ProjectFile(
            format_version=PROJECT_FORMAT_VERSION,
            metadata=updated_meta,
            settings=project.settings,
            scene=project.scene,
            extra_fields=project.extra_fields,
        )
        payload = serialize_project(to_save)

        tmp_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(target.parent),
                prefix=f".{target.stem}_",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_path = Path(tmp.name)
                tmp.write(payload)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(str(tmp_path), str(target))
            tmp_path = None
        except OSError as exc:
            raise PersistenceError(f"Failed to save project to '{target}': {exc}") from exc
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

        self.record_recent_project(target)
        return to_save

    def load_project(self, path: Path) -> ProjectFile:
        target = Path(path)
        if not target.exists():
            raise PersistenceError(f"Project file not found: '{target}'")
        if not target.is_file():
            raise PersistenceError(f"Path is not a file: '{target}'")

        try:
            size = target.stat().st_size
            if size > MAX_PROJECT_FILE_BYTES:
                raise ProjectSecurityError(
                    f"Project file '{target.name}' is too large ({size} bytes; max {MAX_PROJECT_FILE_BYTES})."
                )
            raw = target.read_text(encoding="utf-8")
        except PersistenceError:
            raise
        except OSError as exc:
            raise PersistenceError(f"Could not read project file '{target}': {exc}") from exc
        except UnicodeDecodeError as exc:
            raise ProjectValidationError(f"Project file '{target.name}' is not valid UTF-8: {exc}") from exc

        project = deserialize_project(raw)
        self.record_recent_project(target)
        return project

    def import_project_data(self, raw_json: str) -> ProjectFile:
        return deserialize_project(raw_json)

    def get_recent_projects(self) -> list[str]:
        if not self.recent_file_path.exists():
            return []
        try:
            data = json.loads(self.recent_file_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [str(p) for p in data if isinstance(p, str)]
        except Exception as exc:
            logger.warning("Could not read recent projects list: %s", exc)
        return []

    def record_recent_project(self, path: Path) -> None:
        resolved = str(Path(path).resolve())
        recent = [p for p in self.get_recent_projects() if p != resolved]
        recent.insert(0, resolved)
        recent = recent[: self._max_recent]
        try:
            self._app_data_dir.mkdir(parents=True, exist_ok=True)
            self.recent_file_path.write_text(json.dumps(recent, indent=2), encoding="utf-8")
        except OSError as exc:
            logger.warning("Could not update recent projects list: %s", exc)
