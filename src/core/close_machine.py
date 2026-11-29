from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable


class CloseDecision(str, Enum):
    CLOSE_NOW = "close_now"
    PROMPT_USER = "prompt_user"
    KEEP_OPEN = "keep_open"


@dataclass
class CloseStateMachine:
    """Pure-Python close-event state machine shared by SceneController and tests."""

    prompt_open: bool = False
    close_approved: bool = False
    explicit_discard: bool = False
    explicit_save_ok: bool = False

    def request_close(self, is_dirty: bool) -> CloseDecision:
        if self.close_approved:
            return CloseDecision.CLOSE_NOW
        if not is_dirty:
            self.close_approved = True
            return CloseDecision.CLOSE_NOW
        if self.prompt_open:
            # Avoid duplicate prompts when Alt+F4 / close is pressed repeatedly
            return CloseDecision.KEEP_OPEN
        self.prompt_open = True
        return CloseDecision.PROMPT_USER

    def resolve(self, choice: str, save_fn: Callable[[], bool]) -> CloseDecision:
        self.prompt_open = False
        if choice == "cancel":
            self.close_approved = False
            return CloseDecision.KEEP_OPEN
        if choice == "discard":
            self.explicit_discard = True
            self.close_approved = True
            return CloseDecision.CLOSE_NOW
        if choice == "save":
            if save_fn():
                self.explicit_save_ok = True
                self.close_approved = True
                return CloseDecision.CLOSE_NOW
            # Failed or cancelled save must never close the application
            self.close_approved = False
            return CloseDecision.KEEP_OPEN
        return CloseDecision.KEEP_OPEN

    def should_clear_recovery_on_exit(self, is_dirty: bool) -> bool:
        """Recovery snapshots are only cleared on clean exit, successful save, or explicit discard."""
        if not is_dirty:
            return True
        return self.explicit_discard or self.explicit_save_ok

    def reset(self) -> None:
        self.prompt_open = False
        self.close_approved = False
        self.explicit_discard = False
        self.explicit_save_ok = False
