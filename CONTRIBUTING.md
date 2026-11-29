# Contributing to Desktop Overlay Drawing Assistant

## Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Running Tests & Checks

```powershell
python -m unittest discover -s tests -v
python -m compileall -q main.py src tests benchmarks
```

All pure-Python subsystems (`src/scene/`, `src/commands/`, `src/animation/`, `src/persistence/`, `src/audio/`) must remain testable without requiring a live Qt display server.

## Code Organization

* `src/core/` — Configuration, logging, preferences, paths, close state machine, lifecycle, `AppState`
* `src/platform/` & `src/windowing/` — Win32 click-through/topmost flags, multi-monitor layout, FPS monitor
* `src/scene/` — Pydantic scene models, operations, layout, connectors, hit-testing, `HistoryManager`, `SceneController`
* `src/commands/` — Provider-independent NL interpreter, context resolver, atomic executor
* `src/animation/` & `src/audio/` — Ephemeral animation scheduler and non-blocking WAV sound effects
* `src/persistence/` — Versioned `.doda.json` schema, migration, atomic save/load, background autosave/recovery
* `src/qml/` — GPU-accelerated Qt Quick overlay, composer, and toolbar

## Pull Requests & Bug Reports

* Keep PRs focused and preserve existing Milestones 1–8 behavior.
* Add unit tests in `tests/` for any new logic or bug fix and confirm all tests pass.
* Report bugs with OS/Windows version, Python/PySide6 version, steps to reproduce, and relevant excerpts from `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant\logs\doda.log`.

## Licensing

By submitting a contribution, you agree that your original contributions may be licensed under the project's MIT License (`LICENSE`). No separate Contributor License Agreement (CLA) is required.
