from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import queue
import tempfile
import threading
import time
from typing import Any, Optional

from src.core.logging import get_logger
from src.core.paths import get_user_data_dir
import hashlib
from src.persistence.schema import (
    ProjectFile,
    compute_scene_content_hash,
    deserialize_project,
    project_dict_for_persistence,
    serialize_project,
    utc_now_iso,
)

logger = get_logger("autosave")


@dataclass(frozen=True)
class RecoveryInfo:
    recovery_path: Path
    primary_path: Optional[Path]
    title: str
    saved_at: str
    is_newer_than_primary: bool


class AutosaveService:
    """Thread-safe, non-blocking background autosave and crash recovery manager."""

    def __init__(
        self,
        autosave_dir: Optional[Path] = None,
        interval_sec: float = 15.0,
    ) -> None:
        self._autosave_dir = (
            autosave_dir
            if autosave_dir is not None
            else get_user_data_dir() / "autosave"
        )
        self._interval_sec = max(1.0, float(interval_sec))
        self._state_lock = threading.Lock()
        self._last_saved_hash: Optional[str] = None
        self._latest_seq: int = 0
        self._last_error: Optional[str] = None
        self._queue: queue.Queue[tuple[int, dict[str, Any], Optional[Path], str]] = queue.Queue(maxsize=4)
        self._stop_event = threading.Event()
        self._worker = threading.Thread(target=self._run_worker, name="doda-autosave", daemon=True)
        self._worker.start()

    @property
    def autosave_dir(self) -> Path:
        return self._autosave_dir

    @property
    def interval_sec(self) -> float:
        return self._interval_sec

    @property
    def last_error(self) -> Optional[str]:
        with self._state_lock:
            return self._last_error

    def _recovery_file_for(self, primary_path: Optional[Path]) -> Path:
        if primary_path is None:
            return self._autosave_dir / "recovery_untitled.json"
        digest = hashlib.sha1(str(Path(primary_path).resolve()).encode("utf-8")).hexdigest()[:12]
        return self._autosave_dir / f"recovery_{digest}.json"

    def _meta_file_for(self, recovery_path: Path) -> Path:
        return recovery_path.with_suffix(".meta.json")

    def enqueue_autosave(
        self,
        project: ProjectFile,
        primary_path: Optional[Path],
        is_dirty: bool,
    ) -> bool:
        """Queue a non-blocking autosave only when dirty and content changed since last autosave."""
        if not is_dirty:
            return False
        # Single-pass dict snapshot + hash on caller thread (avoids double Pydantic re-validation)
        snapshot_dict = project_dict_for_persistence(project)
        scene_raw = json.dumps(snapshot_dict["scene"], sort_keys=True, separators=(",", ":"))
        content_hash = hashlib.sha256(scene_raw.encode("utf-8")).hexdigest()

        with self._state_lock:
            if content_hash == self._last_saved_hash:
                return False
            self._latest_seq += 1
            seq = self._latest_seq
            prev_hash = self._last_saved_hash
            self._last_saved_hash = content_hash

        snapshot_proj = snapshot_dict
        try:
            self._queue.put_nowait((seq, snapshot_proj, primary_path, content_hash))
            return True
        except queue.Full:
            # Drop oldest pending item if full and enqueue the newest snapshot
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except queue.Empty:
                pass
            try:
                self._queue.put_nowait((seq, snapshot_proj, primary_path, content_hash))
                return True
            except queue.Full:
                with self._state_lock:
                    if self._latest_seq == seq:
                        self._last_saved_hash = prev_hash
                return False

    def flush_sync(self, project: ProjectFile, primary_path: Optional[Path], is_dirty: bool) -> Optional[Path]:
        """Synchronous helper obeying dirty, deduplication, and sequence ordering rules."""
        if not is_dirty:
            return None
        content_hash = compute_scene_content_hash(project.scene)
        with self._state_lock:
            if content_hash == self._last_saved_hash:
                return None
            self._latest_seq += 1
            seq = self._latest_seq
            self._last_saved_hash = content_hash
        return self._write_recovery_snapshot(seq, project, primary_path, content_hash)

    def _write_recovery_snapshot(
        self,
        seq: int,
        project: ProjectFile | dict[str, Any],
        primary_path: Optional[Path],
        content_hash: str,
    ) -> Optional[Path]:
        # Never overwrite a newer snapshot that was already scheduled
        with self._state_lock:
            if seq < self._latest_seq:
                return None

        self._autosave_dir.mkdir(parents=True, exist_ok=True)
        rec_path = self._recovery_file_for(primary_path)
        meta_path = self._meta_file_for(rec_path)

        if isinstance(project, dict):
            payload = json.dumps(project, indent=2, sort_keys=True)
            title = str(project.get("metadata", {}).get("title") or "Untitled Project")
        else:
            payload = serialize_project(project)
            title = project.metadata.title
        meta = {
            "primary_path": str(Path(primary_path).resolve()) if primary_path else None,
            "title": title,
            "saved_at": utc_now_iso(),
            "saved_epoch": time.time(),
            "content_hash": content_hash,
            "seq": seq,
        }
        self._atomic_write_text(rec_path, payload)
        self._atomic_write_text(meta_path, json.dumps(meta, indent=2))
        with self._state_lock:
            self._last_error = None
        return rec_path

    @staticmethod
    def _atomic_write_text(target: Path, text: str) -> None:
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
                tmp.write(text)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(str(tmp_path), str(target))
            tmp_path = None
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def _run_worker(self) -> None:
        while not self._stop_event.is_set() or not self._queue.empty():
            try:
                seq, proj, primary_path, content_hash = self._queue.get(timeout=0.15)
            except queue.Empty:
                continue
            try:
                self._write_recovery_snapshot(seq, proj, primary_path, content_hash)
            except Exception as exc:
                logger.warning("Autosave write failed: %s", exc)
                with self._state_lock:
                    self._last_error = str(exc)
            finally:
                self._queue.task_done()

    def find_pending_recovery(self) -> Optional[RecoveryInfo]:
        if not self._autosave_dir.exists():
            return None
        candidates = sorted(
            self._autosave_dir.glob("recovery_*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for rec_path in candidates:
            if rec_path.name.endswith(".meta.json"):
                continue
            meta_path = self._meta_file_for(rec_path)
            primary_path: Optional[Path] = None
            title = "Recovered Project"
            saved_at = ""
            saved_epoch = rec_path.stat().st_mtime
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    if meta.get("primary_path"):
                        primary_path = Path(meta["primary_path"])
                    title = str(meta.get("title") or title)
                    saved_at = str(meta.get("saved_at") or "")
                    saved_epoch = float(meta.get("saved_epoch") or saved_epoch)
                except Exception:
                    pass

            is_newer = True
            if primary_path is not None and primary_path.exists():
                is_newer = saved_epoch > primary_path.stat().st_mtime

            return RecoveryInfo(
                recovery_path=rec_path,
                primary_path=primary_path,
                title=title,
                saved_at=saved_at,
                is_newer_than_primary=is_newer,
            )
        return None

    def load_recovery_project(self, recovery_path: Path) -> ProjectFile:
        return deserialize_project(Path(recovery_path).read_text(encoding="utf-8"))

    def clear_recovery(self, primary_path: Optional[Path] = None) -> None:
        with self._state_lock:
            self._last_saved_hash = None
        if not self._autosave_dir.exists():
            return
        if primary_path is not None:
            rec = self._recovery_file_for(primary_path)
            for p in (rec, self._meta_file_for(rec)):
                if p.exists():
                    try:
                        p.unlink()
                    except OSError:
                        pass
            return
        for p in self._autosave_dir.glob("recovery_*"):
            try:
                p.unlink()
            except OSError:
                pass

    def wait_idle(self, timeout: float = 2.0) -> None:
        deadline = time.time() + timeout
        while self._queue.unfinished_tasks > 0 and time.time() < deadline:
            time.sleep(0.02)

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._worker.is_alive():
            self._worker.join(timeout=1.0)
