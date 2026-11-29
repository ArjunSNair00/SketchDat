# Final Open-Source Release & Compliance Review

**Date:** 2026-11-29  
**Repository:** Desktop Overlay Drawing Assistant (`v1.0.0`)

---

## 1. Files Created and Modified
* **Updated**: `LICENSE` (finalized MIT License: `Copyright (c) 2026 Arjun S Nair`), `THIRD_PARTY_LICENSES.md`, `SECURITY.md` (marked NOT READY FOR PUBLICATION), `CHANGELOG.md` (`[1.0.0]`), `packaging/build_windows.ps1` (copies PySide6 `LICENSES/` + `LICENSE` + `THIRD_PARTY_LICENSES.md` into `dist/`), `packaging/installer.iss` (installs `licenses/` directory alongside app).
* **Created**: `packaging/collect_license_inventory.ps1`, `FINAL_OPEN_SOURCE_RELEASE_REVIEW.md`.

## 2. Confirmed Application License
* **VERIFIED**: Root `LICENSE` contains the standard MIT License with `Copyright (c) 2026 Arjun S Nair` and an explicit notice that third-party components remain governed by their own licenses.

## 3. Exact Dependency Inventory
* **VERIFIED (from Windows build output)**: `Python 3.12.0`, `PyInstaller 6.22.3`, `pyinstaller-hooks-contrib 2026.10`, `pefile 2024.8.26`, `pywin32-ctypes 0.2.3`, `altgraph 0.17.5`, `packaging 26.4`, `setuptools 84.2.1`.
* **NOT VERIFIED (must run `.\packaging\collect_license_inventory.ps1` in Windows `.venv`)**: Exact pinned versions of `PySide6`, `Shiboken6`, `pydantic`, and transitive packages (`pydantic_core`, `annotated-types`, `typing-extensions`).

## 4. Qt / PySide6 Licensing Findings
* **VERIFIED (`.spec` exclusions)**: Heavy/GPL-only Qt add-ons (`QtCharts`, `QtDataVisualization`, `Qt3D*`, `QtWebEngine*`, `QtMultimedia*`) are excluded in `packaging/DesktopOverlayDrawingAssistant.spec`.
* **NOT VERIFIED**: Exact list of Qt6 DLLs, QML plugins, and platform plugins inside `dist\DesktopOverlayDrawingAssistant\_internal\` on Windows.
* **REQUIRES LEGAL REVIEW**: Whether PyInstaller `--onedir` bundling of `PySide6` + `Qt6*.dll` satisfies all **GNU LGPL v3 §4(d)** user-replacement/relinking and **§4(b)** source-offer obligations for public binary redistribution.

## 5. PyInstaller Findings
* **VERIFIED**: Uses unmodified PyInstaller `6.22.3` Windows GUI bootloader (`runw.exe`) under **GPL-2.0-or-later WITH Bootloader-exception**; bootloader exception does not waive Qt/PySide6 LGPLv3 requirements.

## 6. Required Notices & License Texts
* **VERIFIED (build script updated)**: `packaging/build_windows.ps1` copies `LICENSE`, `THIRD_PARTY_LICENSES.md`, `README.txt`, and `PySide6/LICENSES/*` (LGPLv3 + GPLv3 texts) into `dist\DesktopOverlayDrawingAssistant\licenses\`.
* **NOT VERIFIED**: Live Windows rebuild with the updated `build_windows.ps1` to confirm `licenses/` is populated in both the portable `.zip` and Inno Setup installation directory.

## 7. Portable & Installer Distribution Verification
* **VERIFIED (previous Windows run)**: `DesktopOverlayDrawingAssistant.exe` launched from extracted portable ZIP.
* **NOT VERIFIED**: Updated `DesktopOverlayDrawingAssistant-1.0.0-Setup.exe` Inno Setup compilation, install, Start Menu/Desktop shortcuts, upgrade preservation of `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant`, and uninstall on Windows.

## 8. Tests Executed in This Environment
* **VERIFIED**: `python3 -m unittest discover -s tests -v` (**77 / 77 passed**, `0` failed, `0` skipped) and `python3 -m compileall -q main.py src tests benchmarks` (`exit 0`) in headless Linux (`Python 3.11.2`).

## 9. Remaining Legal or Technical Uncertainties
1. **REQUIRES OWNER INPUT**: Private security contact email in `SECURITY.md` (currently marked `NOT READY FOR PUBLICATION`).
2. **REQUIRES WINDOWS EXECUTION**: Run `.\packaging\build_windows.ps1` and `.\packaging\collect_license_inventory.ps1` on Windows to capture exact `pip freeze`, Qt6 DLLs/plugins, and installer test results.
3. **REQUIRES LEGAL REVIEW**: LGPLv3 §4 compliance for frozen PySide6 `--onedir` redistribution (relinking/replacement & corresponding Qt source offer).

## 10. Final Publication Checklist
- [x] Root `LICENSE` finalized (`MIT`, `Copyright (c) 2026 Arjun S Nair`) — **VERIFIED**
- [x] Repo hygiene & `.gitignore` verified (0 secrets/personal paths) — **VERIFIED**
- [ ] Supply real security contact in `SECURITY.md` — **NOT VERIFIED**
- [ ] Run `.\packaging\build_windows.ps1` & `.\packaging\collect_license_inventory.ps1` on Windows and update `THIRD_PARTY_LICENSES.md` with exact `pip freeze` — **NOT VERIFIED**
- [ ] Confirm LGPLv3 §4 binary distribution obligations — **REQUIRES LEGAL REVIEW**
