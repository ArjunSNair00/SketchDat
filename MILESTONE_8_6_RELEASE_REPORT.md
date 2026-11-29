# Milestone 8.6 — Final Release Validation Report

**Release Candidate:** `v1.0.0-rc1` (Application runtime version `0.8.5` until Windows sign-off checklist is completed)  
**Date:** 2026-11-29  
**Automated Test Suite:** 77 / 77 passed (`2.404s`), `0` failed, `0` skipped (`python3 -m unittest discover -s tests -v`)  
**Syntax Check:** `python3 -m compileall -q main.py src tests benchmarks` exited with code `0`

---

## 1. Verification Matrix (Strict Distinction of Executed vs. Pending Tests)

| Category | Status | Details |
| :--- | :--- | :--- |
| **Automated Unit & Integration Tests** | **Executed & Passed (77/77)** | Verified in headless Linux (`Python 3.11.2`) and previously on Windows (`77/77` in `build_windows.ps1`). |
| **PyInstaller Bundle Build** | **Executed on Windows** | Built `DesktopOverlayDrawingAssistant.exe` and `DesktopOverlayDrawingAssistant-0.8.5-win64-portable.zip` using PyInstaller `6.22.3` on Windows 11 (`Python 3.12.0`). Removed invalid `PySide6.QtQuickShapes` hiddenimport from `.spec`. |
| **Packaged `.exe` & Portable ZIP Launch** | **Executed on Windows** | Windows `.exe` launch and extracted portable ZIP launch verified on developer Windows host; full 13-step E2E & multi-DPI checks tracked in `FINAL_RELEASE_CHECKLIST.md`. |
| **Inno Setup Installer** | **Configured (`1.0.0-Setup.exe`); Pending Windows Run** | `packaging/installer.iss` updated to `1.0.0`, `OutputBaseFilename=DesktopOverlayDrawingAssistant-1.0.0-Setup`, and `{app}\{#MyAppExeName}` shortcut icons; execute `ISCC.exe` + install/upgrade/uninstall tests on Windows. |

---

## 2. Security, Licensing & Documentation Deliverables

* `README.md`: Complete installation, first-launch, drawing/editing, NL command, shortcut, settings, and troubleshooting guide.
* `USER_GUIDE.md`: Concise end-user quick-start guide.
* `RELEASE_NOTES.md`: Summary of Milestones 1–8.6 capabilities.
* `THIRD_PARTY_LICENSES.md`: Notices for Python (PSF), PySide6/Qt (LGPLv3/GPLv3/Commercial), Pydantic (MIT), and PyInstaller (GPLv2 with Bootloader Exception).
* `FINAL_RELEASE_CHECKLIST.md`: Release gate checklist before tagging `1.0.0`.

---

## 3. Release Readiness Assessment

* **Code & Architecture**: **Ready** (all 77 automated tests pass, P0 close-event data loss and P1/P2 reliability/performance issues resolved, user data isolated in `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant\`).
* **Distribution**: **Release Candidate (`v1.0.0-rc1`)** — ready for final `1.0.0` promotion once the Windows portable/E2E checklist (and optional Inno Setup installer run) in `FINAL_RELEASE_CHECKLIST.md` is signed off on Windows.
