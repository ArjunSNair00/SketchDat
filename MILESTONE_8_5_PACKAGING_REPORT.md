# Milestone 8.5 — Windows Packaging & Distribution Report

**Date:** 2026-11-29  
**Application Identity:** `Desktop Overlay Drawing Assistant` (`v0.8.5`)  
**Automated Test Suite:** Run in Linux sandbox (`tests/test_packaging.py` + all Milestones 1–8.4 tests); Windows `.exe` / Inno Setup compilation must be executed on the target Windows host.

---

## 1. Runtime & Path Fixes for Frozen Packaging

* **`src/core/paths.py`**: Added `is_frozen()`, `get_resource_root()` (uses `sys._MEIPASS` when frozen), `get_qml_dir()`, `get_assets_dir()`, and `get_user_data_dir()` (`%LOCALAPPDATA%\DesktopOverlayDrawingAssistant` on Windows).
* **`src/core/lifecycle.py`**: Updated QML and window icon loading to use `get_qml_dir()` and `get_assets_dir()`.
* **`src/core/logging.py` & `src/app.py`**: Added `RotatingFileHandler` (`logs/doda.log`, 2 MB x 3 backups) in `get_user_data_dir() / "logs"` and `--diagnostic` CLI flag for `DEBUG` logging without a console window.
* **`src/core/preferences.py`, `src/persistence/service.py`, `src/persistence/autosave.py`**: Switched default user-data paths to `get_user_data_dir()`.

---

## 2. Packaging Configuration & Deliverables

* **PyInstaller Spec (`packaging/DesktopOverlayDrawingAssistant.spec`)**: `--onedir`, `console=False`, bundles `src/qml/*.qml` and `assets/app_icon.*`, excludes `QtWebEngine*`, `QtMultimedia*`, `Qt3D*`, `QtSql`, `QtTest`, `QtPdf`, and `tkinter`.
* **Application Identity & Icon**: Multi-resolution `assets/app_icon.ico` (16/32/48/256px) + `assets/app_icon.svg` + `packaging/version_info.txt` (`0.8.5.0`).
* **Build Script (`packaging/build_windows.ps1`)**: Automated clean build producing `DesktopOverlayDrawingAssistant-0.8.5-win64-portable.zip` and optional Inno Setup installer.
* **Installer (`packaging/installer.iss`)**: Per-user (`lowest` privileges) Inno Setup 6 script with Start Menu shortcut, Diagnostic Mode shortcut, optional Desktop shortcut, and preservation of `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant` during upgrades/uninstall.
* **Documentation**: `packaging/PORTABLE_README.txt` and `BUILD_AND_RELEASE.md`.

---

## 3. Build Environment & Honesty Note

* **What was executed here**: All Python unit tests (`tests/test_packaging.py` + full regression suite) and `compileall` ran on Linux (`Python 3.11.2`).
* **What was NOT executed here**: Because this sandbox is headless Linux without PySide6, `pyinstaller.exe`, or `iscc.exe`, the Windows `.exe`, portable `.zip`, and Inno Setup `.exe` binaries were **configured and unit-tested**, not compiled or launched on Windows. Executable size, cold-start time, and live installer/uninstaller behavior must be recorded after running `.\packaging\build_windows.ps1` on Windows.

---

## 4. Known Limitations

* Windows SmartScreen may show an "Unknown Publisher" warning on unsigned builds unless code-signed with an Authenticode certificate.
* Inno Setup (`iscc.exe`) must be installed separately on the Windows build machine to compile `installer.iss` (portable `.zip` builds with PyInstaller alone).
