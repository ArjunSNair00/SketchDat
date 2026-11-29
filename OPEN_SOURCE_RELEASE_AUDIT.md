# Open-Source Release & Licensing Audit

**Date:** 2026-11-29  
**Target Release:** `v1.0.0` (pending owner confirmation of copyright holder & security contact)

---

## 1. Proposed Application License
* **License:** MIT License (`LICENSE` at repository root, copyright year `2026`).
* **Scope:** Applies **only** to original Desktop Overlay Drawing Assistant code (`main.py`, `src/`, `tests/`, `benchmarks/`, `assets/`, `packaging/`). It explicitly does **not** override third-party licenses for PySide6/Qt, Shiboken6, Pydantic, Python, or the PyInstaller bootloader.

## 2. Owner Confirmations Required (Before Finalizing)
1. **`LICENSE`**: Replace `[COPYRIGHT_HOLDER_NAME_REQUIRED]` with the exact copyright holder name.
2. **`SECURITY.md`**: Replace `[SECURITY_CONTACT_EMAIL_REQUIRED]` with a private security reporting email address.

## 3. Complete Dependency License Inventory

| Package | Version / Spec | License | Copyright / Source | Bundled in Windows Dist |
| :--- | :--- | :--- | :--- | :--- |
| **Python** (`python312.dll`) | 3.12.0 (build host) / `>=3.11` | **PSF License Agreement** | [Python License](https://docs.python.org/3/license.html) — PSF | Yes |
| **PySide6** | `>=6.7.0,<6.9.0` | **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only** (or Commercial) | [PyPI PySide6](https://pypi.org/project/PySide6/) — The Qt Company Ltd. | Yes |
| **Shiboken6** | Paired with PySide6 | **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only** | [Qt for Python](https://www.qt.io/development/qt-framework/python-bindings) — The Qt Company Ltd. | Yes |
| **Pydantic** (+ `typing_extensions` / `pydantic_core` if v2) | `>=1.10.4,<3.0.0` | **MIT License** | [Pydantic LICENSE](https://github.com/pydantic/pydantic/blob/main/LICENSE) — Pydantic Services Inc. | Yes |
| **PyInstaller** (`runw.exe` bootloader & hooks) | `6.22.3` (build host) | **GPL-2.0-or-later WITH Bootloader-exception**; runtime hooks **Apache-2.0** | [PyInstaller License](https://pyinstaller.org/en/stable/license.html) | Bootloader in `.exe` |

## 4. Qt / PySide6 Compliance Findings
* `packaging/DesktopOverlayDrawingAssistant.spec` bundles `QtCore`, `QtGui`, `QtWidgets`, `QtQml`, `QtQuick`, `QtQuickControls2`, `QtQuick.Shapes`, `QtSvg`, `QtNetwork`, and `QtOpenGL`, while excluding GPL-only add-ons (`QtCharts`, `QtDataVisualization`, `Qt3D*`, `QtWebEngine*`).
* Using PyInstaller `--onedir` keeps Qt6 DLLs and `PySide6`/`Shiboken6` as separate dynamic libraries in `_internal/`, supporting LGPLv3 user replacement/relinking.
* `LICENSE` and `THIRD_PARTY_LICENSES.md` are now configured to be copied into the root of `dist/DesktopOverlayDrawingAssistant/`.

## 5. PyInstaller Licensing Findings
* PyInstaller's `GPL-2.0-or-later WITH Bootloader-exception` allows distributing the frozen Windows `.exe` under MIT/LGPLv3 without triggering GPL on the application source code, provided PyInstaller itself is unmodified.

## 6. Files Added or Modified
* **Added**: `LICENSE` (draft), `SECURITY.md` (draft), `CONTRIBUTING.md`, `CHANGELOG.md`, `ARCHITECTURE.md`, `.gitignore`, `OPEN_SOURCE_RELEASE_AUDIT.md`
* **Updated**: `THIRD_PARTY_LICENSES.md`, `packaging/DesktopOverlayDrawingAssistant.spec`, `packaging/build_windows.ps1`

## 7. Repository Hygiene Findings
* Secret & path scan (`main.py`, `src/`, `tests/`, `benchmarks/`, `packaging/`, docs) found **0** API keys, tokens, or developer-specific personal paths.
* Added `.gitignore` covering `.venv/`, `__pycache__/`, `build/`, `dist/`, `*.doda.json`, `*.log`, `autosave/`, `preferences.json`, and IDE directories.

## 8. Unresolved Legal / Distribution Questions for Owner
1. **LGPLv3 Full License Text & Source Offer**: Should the full verbatim text files of **GNU LGPL v3** and **GNU GPL v3** (and a written source offer / pinned wheel source mirror) also be included in `dist/DesktopOverlayDrawingAssistant/` alongside `THIRD_PARTY_LICENSES.md` before public binary distribution?
2. **Exact Transitive `pip freeze` Audit on Windows**: Run `pip freeze` inside the Windows `.venv` after installing `PySide6` and `pydantic` to record exact pinned versions (and any transitive packages such as `annotated-types` / `pydantic_core`) in `THIRD_PARTY_LICENSES.md`.

## 9. Recommended Publication Checklist
1. Confirm copyright holder name in `LICENSE` and security contact in `SECURITY.md`.
2. Decide on including verbatim `COPYING.LGPLv3` / `COPYING.GPLv3` texts in the Windows binary release.
3. Rebuild on Windows via `.\packaging\build_windows.ps1` and verify `FINAL_RELEASE_CHECKLIST.md`.
4. Commit & push clean repository (confirming `git status` excludes `.venv/`, `build/`, `dist/`).
