from __future__ import annotations

from collections import deque
import io
import math
import queue
import struct
import sys
import threading
import wave
from typing import Callable, Optional

from src.core.logging import get_logger

logger = get_logger("sound_fx")

_CUE_TONES: dict[str, tuple[float, int]] = {
    "shape_draw": (523.25, 55),
    "text_stream": (659.25, 35),
    "connector": (587.33, 50),
    "command_ok": (783.99, 65),
    "undo": (392.00, 55),
    "error": (246.94, 80),
}


def synthesize_tone_wav(freq_hz: float, duration_ms: int, volume: float, sample_rate: int = 22050) -> bytes:
    """Generate a soft, zero-dependency PCM WAV chime in memory."""
    n_samples = max(1, int(sample_rate * (duration_ms / 1000.0)))
    amp = max(0.0, min(1.0, volume)) * 0.25 * 32767.0
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            env = math.sin(math.pi * (i / n_samples))
            sample = int(amp * env * math.sin(2.0 * math.pi * freq_hz * (i / sample_rate)))
            frames.extend(struct.pack("<h", max(-32767, min(32767, sample))))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class SoundEffectsManager:
    """Non-blocking sound effects player decoupled from the rendering critical path."""

    def __init__(
        self,
        enabled: bool = True,
        volume: float = 0.45,
        playback_hook: Optional[Callable[[str, float, bytes], None]] = None,
    ) -> None:
        self._enabled = bool(enabled)
        self._volume = max(0.0, min(1.0, float(volume)))
        self._playback_hook = playback_hook
        self._queue: queue.Queue[tuple[str, float]] = queue.Queue(maxsize=32)
        self._played_cues: deque[tuple[str, float]] = deque(maxlen=100)
        self._stop_event = threading.Event()
        self._worker = threading.Thread(target=self._run_worker, name="doda-sound-fx", daemon=True)
        self._worker.start()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = bool(value)

    @property
    def volume(self) -> float:
        return self._volume

    @volume.setter
    def volume(self, value: float) -> None:
        self._volume = max(0.0, min(1.0, float(value)))

    @property
    def played_cues(self) -> list[tuple[str, float]]:
        return list(self._played_cues)

    def trigger(self, cue: str) -> bool:
        """Queue a sound cue without blocking the caller; returns True if queued."""
        if not self._enabled or self._volume <= 0.0:
            return False
        if cue not in _CUE_TONES:
            cue = "shape_draw"
        try:
            self._queue.put_nowait((cue, self._volume))
            return True
        except queue.Full:
            return False

    def _run_worker(self) -> None:
        while not self._stop_event.is_set():
            try:
                cue, vol = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                freq, dur = _CUE_TONES.get(cue, (523.25, 50))
                wav_bytes = synthesize_tone_wav(freq, dur, vol)
                self._played_cues.append((cue, vol))
                if self._playback_hook is not None:
                    self._playback_hook(cue, vol, wav_bytes)
                elif sys.platform.startswith("win"):
                    import winsound

                    winsound.PlaySound(wav_bytes, winsound.SND_MEMORY | winsound.SND_ASYNC)
            except Exception as exc:
                logger.debug("Sound playback skipped (%s): %s", cue, exc)
            finally:
                self._queue.task_done()

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._worker.is_alive():
            self._worker.join(timeout=0.5)
