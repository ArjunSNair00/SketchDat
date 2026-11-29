Desktop Overlay Drawing Assistant (v0.8.5) — Portable Windows Edition
======================================================================

How to Run
----------
1. Extract this entire folder to any user-writable location (e.g. Desktop or Downloads).
2. Double-click DesktopOverlayDrawingAssistant.exe to launch.
   - No Python installation or administrator privileges are required.
   - The overlay starts in Pass-Through mode so desktop apps remain clickable.
   - Use the bottom composer toolbar (or keys 1-9, Esc) to draw, select, or run commands.

User Data & Logs (Preserved Across Upgrades)
--------------------------------------------
All preferences, recent projects, crash-recovery snapshots, and diagnostic logs are
stored outside the application folder in:
  %LOCALAPPDATA%\DesktopOverlayDrawingAssistant\
    - preferences.json
    - recent_projects.json
    - autosave\
    - logs\doda.log

Diagnostic Mode
---------------
To launch with verbose DEBUG logging written to %LOCALAPPDATA%\DesktopOverlayDrawingAssistant\logs\doda.log:
  DesktopOverlayDrawingAssistant.exe --diagnostic
