# Architecture Overview

Desktop Overlay Drawing Assistant separates its **pure-Python domain engines** from its **PySide6 / Qt Quick GPU presentation layer**:

```text
QML Layer (src/qml/: OverlayWindow.qml, ComposerWindow.qml, Toolbar.qml)
   │  Signals / Slots / Properties
   ▼
SceneController (src/scene/controller.py) + AppState (src/core/state.py)
   ├── Windowing & Win32 (src/windowing/, src/platform/win32_window.py)
   ├── Scene Engine (src/scene/: models, operations, layout, connectors, hit_test, history, interaction)
   ├── NL Command Pipeline (src/commands/: intents, context, interpreter, executor)
   ├── Animation & Audio (src/animation/: manager, models; src/audio/sound_fx.py)
   └── Persistence & Prefs (src/persistence/: schema, service, autosave; src/core/preferences.py)
```

## Key Architectural Invariants
* **Authoritative Scene vs. Ephemeral Presentation**: `AnimationManager` holds temporary `AnimationFrameState` overrides completely separate from `SceneDocument` so hit-testing, selection, undo/redo, and persistence never read transient animation state.
* **Transaction-Based History**: Every discrete user edit or NL command batch records a `before`/`after` snapshot in `HistoryManager`.
* **Non-Blocking Background Services**: `AutosaveService` and `SoundEffectsManager` run on daemon worker threads decoupled from the Qt Quick render loop.
* **User Data Isolation**: Preferences, recent projects, autosave snapshots, and rotating logs live in `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant\` (`src/core/paths.py`).
