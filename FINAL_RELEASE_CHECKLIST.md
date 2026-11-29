# Final Release Checklist — v1.0.0-rc1

## Automated Verification (Completed)
- [x] Full unit & integration suite passes (`python -m unittest discover -s tests -v`: 77/77 OK)
- [x] Bytecode syntax check passes (`python -m compileall -q main.py src tests benchmarks`)
- [x] PyInstaller Windows `--onedir` bundle built on Windows 11 (`DesktopOverlayDrawingAssistant.exe` + portable `.zip`)

## Windows Sign-Off Checklist (Execute on Target Windows 10/11 Host)
- [x] Extract portable `.zip` to a clean non-`.venv` folder and launch `DesktopOverlayDrawingAssistant.exe` (verified on developer Windows host)
- [ ] Verify transparent always-on-top overlay, Pass-Through (`9` / `Esc`), and multi-monitor / high-DPI scaling
- [ ] Complete end-to-end workflow: NL flowchart → move/resize/rotate → connect → animate → undo/redo → save `.doda.json` → close → reopen → load
- [ ] Verify `Alt+F4` dirty-close (`Save / Discard / Cancel`) and crash recovery after killing process while dirty
- [ ] Verify `Settings (⚙)` persistence across restarts and `--diagnostic` log output in `%LOCALAPPDATA%\DesktopOverlayDrawingAssistant\logs\doda.log`
- [ ] Compile `DesktopOverlayDrawingAssistant-1.0.0-Setup.exe` (e.g. `& "C:\Program Files\Inno Setup 7\ISCC.exe" packaging\installer.iss`, or just run `.\packaging\build_windows.ps1` which auto-detects the install) and verify install, Start Menu, Diagnostic Mode, desktop shortcut, upgrade preservation, and uninstall
- [ ] Tag final `1.0.0` release once all Windows sign-off items above pass
