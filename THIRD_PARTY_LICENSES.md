# Third-Party Licenses & Notices

The MIT License in `LICENSE` applies **only** to original Desktop Overlay Drawing Assistant source code (`main.py`, `src/`, `tests/`, `benchmarks/`, `assets/`, `packaging/`). The Windows standalone distribution bundles the following separately licensed third-party components:

## 1. Verified & Observed Build-Host Dependencies

*(Verified from Windows 11 build output and `requirements.txt`. Exact transitive `pip freeze` versions from the Windows `.venv` must be recorded using `packaging\collect_license_inventory.ps1` before public binary distribution.)*

| Component | Observed / Constrained Version | License Identifier | Official URL / Copyright | Included in Windows Dist |
| :--- | :--- | :--- | :--- | :--- |
| **Python Runtime** (`python312.dll` & stdlib) | `3.12.0` (Windows build host) | **PSF-2.0** | [Python License](https://docs.python.org/3/license.html) — Python Software Foundation | Yes |
| **PySide6** (`PySide6_Essentials` / `Addons` subset) | `>=6.7.0,<6.9.0` *(exact version pending `pip freeze`)* | **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only** (or Commercial) | [PyPI PySide6](https://pypi.org/project/PySide6/) / [Qt for Python](https://www.qt.io/development/qt-framework/python-bindings) — The Qt Company Ltd. | Yes (dynamic DLLs) |
| **Shiboken6** | Paired with PySide6 *(exact version pending `pip freeze`)* | **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only** | [Qt for Python](https://www.qt.io/development/qt-framework/python-bindings) — The Qt Company Ltd. | Yes (dynamic DLLs) |
| **Pydantic** (+ transitive `pydantic_core`, `annotated-types`, `typing-extensions` as applicable) | `>=1.10.4,<3.0.0` *(exact version pending `pip freeze`)* | **MIT** | [Pydantic LICENSE](https://github.com/pydantic/pydantic/blob/main/LICENSE) — Pydantic Services Inc. | Yes |
| **PyInstaller Bootloader & Hooks** | `6.22.3` (`pyinstaller-hooks-contrib 2026.10`) | **GPL-2.0-or-later WITH Bootloader-exception**; runtime hooks **Apache-2.0** | [PyInstaller License](https://pyinstaller.org/en/stable/license.html) | Unmodified `runw.exe` bootloader in `.exe` |

## 2. Qt6 / PySide6 LGPLv3 Distribution Requirements

* **Bundled Modules (`packaging/DesktopOverlayDrawingAssistant.spec`)**: `QtCore`, `QtGui`, `QtWidgets`, `QtQml`, `QtQuick`, `QtQuickControls2`, `QtQuick.Shapes`, `QtSvg`, `QtNetwork`, `QtOpenGL`. GPL-only add-ons (`QtCharts`, `QtDataVisualization`, `Qt3D*`, `QtWebEngine*`) are excluded.
* **Required Notices & Texts (LGPLv3 §4(a)–(b))**:
  * Notice that `PySide6`, `Shiboken6`, and Qt6 libraries are used under GNU LGPL v3 (`THIRD_PARTY_LICENSES.md`).
  * Verbatim copies of **both** GNU LGPL v3 and GNU GPL v3 (`licenses/` folder in the packaged distribution, copied from `PySide6/LICENSES/` during build).
* **Dynamic Linking & Replacement (LGPLv3 §4(d))**: PyInstaller `--onedir` keeps Qt6/PySide6/Shiboken6 shared libraries in `_internal/` rather than statically linking them into a single binary. Whether PyInstaller's frozen Python import mechanism satisfies LGPLv3 §4(d)(0)/(1) relinking/replacement for every bundled `.pyd`/`.dll` **REQUIRES LEGAL REVIEW** prior to commercial or wide public binary distribution.
* **Upstream Source Access**: Qt6 and PySide6/Shiboken6 source code is published at <https://download.qt.io/> and <https://code.qt.io/pyside/pyside-setup>.

## 3. PyInstaller Bootloader Notice

`DesktopOverlayDrawingAssistant.exe` embeds the **unmodified** PyInstaller Windows GUI bootloader (`runw.exe`, PyInstaller `6.22.3`) under **GPL-2.0-or-later WITH Bootloader-exception** (<https://pyinstaller.org/en/stable/license.html>). This exception covers the bootloader only and does **not** alter LGPLv3 obligations for Qt/PySide6.
