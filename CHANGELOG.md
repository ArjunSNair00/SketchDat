# Changelog

All notable changes to Desktop Overlay Drawing Assistant are documented here.

## [1.0.0] - 2026-11-29
### Added
* **Milestones 1–2**: Transparent topmost Win32 overlay, Pass-Through mode, multi-display support, bottom floating composer, ShareX-style SVG toolbar.
* **Milestones 3–4**: Pydantic scene engine, flexbox containers, curved/straight connectors, cable-pull reattachment, ordered marquee/lasso, Figma-style rotation/duplication, transaction undo/redo.
* **Milestone 5**: Provider-independent natural-language command interpreter (`DeterministicInterpreter` + optional `OpenAICompatibleLLMAdapter`), `ContextManager` with clarification pills, single-transaction executor.
* **Milestone 6**: Centralized `AnimationManager` with progressive shape/SVG/text/connector reveals, sequencing, skip/cancel, and non-blocking `SoundEffectsManager`.
* **Milestone 7**: Versioned `.doda.json` persistence, schema migration, SVG/size security validation, atomic `os.replace` saves, and background autosave/crash recovery.
* **Milestone 8.1–8.6**: `CloseStateMachine` preventing `Alt+F4` data loss, modal file-dialog z-order fix, `UpdateNodeOp` grid snapping, thread-safe autosave, 2.3x–3.0x faster single-pass hashing/serialization, unified composer UI + Settings panel (`AppPreferences`), PyInstaller `.spec`, Inno Setup 6/7 installer (`DesktopOverlayDrawingAssistant-1.0.0-Setup.exe`), MIT licensing, and release documentation.
