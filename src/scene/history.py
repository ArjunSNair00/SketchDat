from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.scene.models import SceneDocument, model_from_dict, model_to_dict


@dataclass(frozen=True)
class HistoryTransaction:
    label: str
    before_snapshot: dict[str, Any]
    after_snapshot: dict[str, Any]


class HistoryManager:
    """Transaction-based undo/redo stack preserving full scene, hierarchy, and connectors."""

    def __init__(self, max_entries: int = 100) -> None:
        self._max_entries = max_entries
        self._undo_stack: list[HistoryTransaction] = []
        self._redo_stack: list[HistoryTransaction] = []

    @property
    def can_undo(self) -> bool:
        return len(self._undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    @property
    def undo_count(self) -> int:
        return len(self._undo_stack)

    @property
    def redo_count(self) -> int:
        return len(self._redo_stack)

    @staticmethod
    def snapshot(doc: SceneDocument) -> dict[str, Any]:
        return model_to_dict(doc)

    def record(
        self,
        label: str,
        before_snapshot: dict[str, Any],
        after_snapshot: dict[str, Any],
    ) -> None:
        if before_snapshot == after_snapshot:
            return
        self._undo_stack.append(
            HistoryTransaction(
                label=label,
                before_snapshot=before_snapshot,
                after_snapshot=after_snapshot,
            )
        )
        if len(self._undo_stack) > self._max_entries:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self) -> tuple[SceneDocument, str]:
        if not self._undo_stack:
            raise IndexError("Nothing to undo")
        tx = self._undo_stack.pop()
        self._redo_stack.append(tx)
        restored = model_from_dict(SceneDocument, tx.before_snapshot)
        return restored, tx.label

    def redo(self) -> tuple[SceneDocument, str]:
        if not self._redo_stack:
            raise IndexError("Nothing to redo")
        tx = self._redo_stack.pop()
        self._undo_stack.append(tx)
        restored = model_from_dict(SceneDocument, tx.after_snapshot)
        return restored, tx.label

    def clear(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()
