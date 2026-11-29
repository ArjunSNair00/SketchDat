<p align="center">
  <img src="./pics/icon.png" alt="SketchDat Icon" width="72" />
</p>

<h1 align="center">SketchDat</h1>

<p align="center">
  <strong>A lightweight, GPU-accelerated transparent desktop overlay for drawing, diagramming, annotating, and organizing ideas directly over any Windows application.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white" alt="Platform: Windows" />
  <img src="https://img.shields.io/badge/Version-1.0.0-blue" alt="Version 1.0.0" />
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/Framework-PySide6-41CD52?logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/Rendering-GPU%20Accelerated-brightgreen" alt="GPU Accelerated" />
  <img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT License" />
</p>


<p align="center">
  <a href="#key-features">Features</a> •
  <a href="#installation">Download &amp; Install</a> •
  <a href="#first-launch-guide">Quick Start</a> •
  <a href="#natural-language-command-examples">AI Commands</a> •
  <a href="#keyboard-shortcuts">Shortcuts</a>
</p>

<p align="center">
  <img src="./pics/screenshot.png" alt="SketchDat running as a transparent overlay" width="800" />
  <br />
  <em>SketchDat running as a transparent overlay</em>
</p>

---

## Key Features

- **Transparent Always-On-Top Overlay**: Draw directly over slides, browsers, code editors, or video calls; toggle **Pass-Through Mode (`9` / `Esc`)** to click through to underlying apps at any time.
- **Drawing & Diagramming Tools**: Rectangles, rounded boxes, ellipses/circles, lines, arrows, dotted connectors, smooth freehand strokes, text labels, SVG icons, and flexbox layout containers.
- **Precision Editing**: Multi-selection (`Ctrl+Click`, marquee, lasso `2`), corner rotation, side/corner resizing, `Shift` symmetry/axis lock, `Alt+Drag` duplication, `Ctrl+E` / `Ctrl+Shift+E` smart connectors, and `Ctrl+Y` grid snapping.
- **Natural-Language Command Bar**: Type plain English instructions such as `"draw a blue rectangle in the center"`, `"create a flowchart with Start, Process, End"`, `"put a title 'API' above it"`, or `"connect the first box to the last one"`.
- **Progressive Animations & Sound Effects**: Sequential shape → text → connector reveal animations with optional non-blocking audio chimes and a one-click Skip button.
- **Reliable Persistence & Crash Recovery**: Atomic `.doda.json` project saves, recent projects, background autosave, startup crash recovery, and unsaved-changes protection on close (`Alt+F4` / Quit).

<p align="center">
  <img src="./pics/diagrams.png" alt="SketchDat as a Canvas" width="800" />
  <br />
  <em>SketchDat as a canvas for structured diagrams</em>
</p>

<p align="center">
  <img src="./pics/controls.png" alt="SketchDat Controls" width="800" />
  <br />
  <em>Bottom composer toolbar and controls</em>
</p>

---

## Installation

### Portable Windows Edition

1. Extract `DesktopOverlayDrawingAssistant-0.8.5-win64-portable.zip` to any user-writable folder.
2. Double-click `DesktopOverlayDrawingAssistant.exe` (no Python installation required).

### Windows Installer (Inno Setup)

1. Run `DesktopOverlayDrawingAssistant-0.8.5-win64-setup.exe`.
2. Choose an installation directory and optional Desktop shortcut, then launch from the Start Menu.

### Running from Source (Developers)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## First-Launch Guide

- The app starts in **Pass-Through** mode so your desktop remains clickable.
- Click **Select (`1`)** or any drawing tool (`3`–`8`) in the bottom composer toolbar to begin drawing on the overlay.
- Press **`Esc`** at any time to clear selection and return to Pass-Through mode.

## Natural-Language Command Examples

- `"draw a blue rectangle in the center"`
- `"add a green circle at 200, 300"`
- `"create a flowchart with Start, Process, End"`
- `"put a title 'API Gateway' above it"`
- `"make that circle red and set opacity to 0.6"`
- `"connect the first box to the last one"`
- `"move everything upwards"`

_(Optional LLM fallback: set `DODA_LLM_API_KEY` in your environment to enable OpenAI-compatible parsing for phrasing outside the built-in deterministic grammar.)_

## Keyboard Shortcuts

| Shortcut                                  | Action                                                                                                     |
| :---------------------------------------- | :--------------------------------------------------------------------------------------------------------- |
| `1` – `9`                                 | Switch tools (`Select`, `Lasso`, `Rect`, `Ellipse`, `Line`, `Arrow`, `Dotted`, `Freehand`, `Pass-Through`) |
| `Esc`                                     | Clear selection & return to Pass-Through mode                                                              |
| `Ctrl+N` / `Ctrl+O`                       | New Project / Open Project                                                                                 |
| `Ctrl+S` / `Ctrl+Shift+S`                 | Save / Save Project As                                                                                     |
| `Ctrl+Z` / `Ctrl+Shift+Z`                 | Undo / Redo                                                                                                |
| `Ctrl+Y`                                  | Arrange & snap shapes to grid                                                                              |
| `Ctrl+E` / `Ctrl+Shift+E`                 | Connect selected shapes (Arrow / Line)                                                                     |
| `Ctrl+C` / `Ctrl+X` / `Ctrl+V` / `Ctrl+D` | Copy / Cut / Paste / Smart Duplicate                                                                       |
| `Del`                                     | Delete selected shapes or connectors                                                                       |

## Settings & User Data

Open **Settings (`⚙`)** in the composer to configure Drawing defaults, Animation speed, Audio mute/volume, Autosave interval, Startup mode, and optional Technical Diagnostics (`FPS · Hit · GPU`).  
All user preferences, recent projects, autosave snapshots, and logs (`logs\doda.log`) are stored in `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant\` and are preserved across upgrades and uninstallation.

## Troubleshooting & Known Limitations

- **Diagnostic Logs**: Launch `DesktopOverlayDrawingAssistant.exe --diagnostic` (or check `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant\logs\doda.log`).
- **SmartScreen Warning**: Unsigned builds may prompt Windows SmartScreen; choose _More info → Run anyway_.
- **Known Limitations**: No voice input, 3D rendering, or cloud sync; SVG nodes animate via clipped horizontal reveal rather than per-path tracing.
