# Release Notes — Desktop Overlay Drawing Assistant v1.0.0-rc1

## Highlights
* **Transparent Multi-Monitor Desktop Overlay (M1–M2)**: Win32 `WS_EX_TRANSPARENT` / `WS_EX_NOACTIVATE` / `HWND_TOPMOST` overlay with floating bottom composer and ShareX-style SVG toolbar.
* **Declarative Scene Engine & Power Editing (M3–M4)**: Pydantic-validated scene graph, flexbox containers, curved/straight connectors, cable-pull reattachment, Figma-style rotation/duplication, ordered marquee/lasso, and transaction-based undo/redo.
* **Natural-Language Command System (M5)**: Provider-independent `CommandInterpreter` (`DeterministicInterpreter` + optional env-configured `OpenAICompatibleLLMAdapter`), `ContextManager` pronoun/ordinal resolution with clarification pills, and atomic single-transaction execution.
* **Animation Engine & Sound Effects (M6)**: Single-timer GPU-friendly progressive reveals (shapes, ellipses, lines/arrows, SVG, freehand, streaming text, connectors), multi-step sequencing, skip/cancel, and non-blocking WAV sound effects.
* **Persistence & Crash Recovery (M7)**: Versioned `.doda.json` format (`1.0.0`) with schema migration, SVG/size security checks, atomic `os.replace` saves, recent projects, and non-blocking background autosave.
* **Hardening, Performance, UX & Packaging (M8.1–M8.6)**: Close-event `Save/Discard/Cancel` state machine, file-dialog z-order handling, 2.3x–3.0x faster single-pass hashing/serialization, wider unified composer input, tabbed Settings panel with persisted `AppPreferences`, PyInstaller `.spec`, and Inno Setup 6 installer (`DesktopOverlayDrawingAssistant-1.0.0-Setup.exe`).
