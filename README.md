# Desktop Overlay Drawing Assistant — Windows Prototype

Built with **Python**, **PySide6**, and **QML (Qt Quick)**, implementing:
- Transparent, borderless, always-on-top desktop overlay (`OverlayWindow.qml`) spanning the virtual desktop across monitors
- Separate fixed bottom composer window (`ComposerWindow.qml`) that always receives pointer and keyboard input
- **Select** mode with geometry-based hit testing, drag-to-move, and corner-handle drag-to-resize (including transparent-fill shapes and freehand strokes)
- **Draw (Freehand)** mode with live stroke preview and smooth curve rendering
- **Pass-Through** mode (`WS_EX_TRANSPARENT` + `Qt.WindowTransparentForInput`)
- Live **PerformanceMonitor** (`frameSwapped` FPS/frame-time + hit-test latency) and RHI backend readout

## Run Instructions (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## Composer Commands

- `select` — Switch to Selection mode (click to select, drag to move, drag corners to resize)
- `draw` or `freehand` — Switch to Freehand drawing mode
- `pass` or `passthrough` — Switch to Pass-Through mode
- `clear` — Deselect current shape (or press `Esc`)
- `delete` — Delete the selected shape

## Unit Tests

```powershell
python -m unittest discover -s tests -v
```
