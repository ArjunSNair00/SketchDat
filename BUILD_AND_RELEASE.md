# Build & Release Guide — Desktop Overlay Drawing Assistant (v0.8.5)

## 1. Tested Dependency & Tool Versions

* **Python**: 3.11+ (verified on Python 3.11.2; Windows target Python 3.11/3.12)
* **Runtime Dependencies (`requirements.txt`)**:
  * `PySide6>=6.7.0,<6.9.0`
  * `pydantic>=1.10.4,<3.0.0`
* **Build Tools (Windows Build Host)**:
  * `pyinstaller>=6.0.0` (`pip install pyinstaller`)
  * Optional for setup executable: **Inno Setup 6 or 7** — auto-detected via `PATH`, the registry, or any `C:\Program Files\Inno Setup *` folder

## 2. Clean Build Procedure (Windows PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install pyinstaller>=6.0.0
.\packaging\build_windows.ps1
```

This script:
1. Runs `python -m unittest discover -s tests -v` and `python -m compileall -q main.py src tests benchmarks`.
2. Deletes stale `build/` and `dist/` directories.
3. Builds `dist\DesktopOverlayDrawingAssistant\DesktopOverlayDrawingAssistant.exe` (`console=False`, icon + version metadata embedded, QML/assets bundled).
4. Copies `packaging\PORTABLE_README.txt` to `dist\DesktopOverlayDrawingAssistant\README.txt` and packages `dist\DesktopOverlayDrawingAssistant-0.8.5-win64-portable.zip`.
5. Compiles `dist\DesktopOverlayDrawingAssistant-0.8.5-win64-setup.exe` via Inno Setup if `iscc.exe` is installed.

## 3. User Data & Diagnostic Logs

* Preferences, recent projects, autosave recovery snapshots, and rotating logs (`logs\doda.log`) are written to `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant\`, never inside `Program Files` or the portable folder.
* Launch with `DesktopOverlayDrawingAssistant.exe --diagnostic` for verbose `DEBUG` logging.
