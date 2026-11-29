# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

project_root = Path(SPECPATH).resolve().parent

datas = [
    (str(project_root / "src" / "qml" / "*.qml"), "src/qml"),
    (str(project_root / "assets" / "app_icon.ico"), "assets"),
    (str(project_root / "assets" / "app_icon.svg"), "assets"),
    (str(project_root / "LICENSE"), "."),
    (str(project_root / "THIRD_PARTY_LICENSES.md"), "."),
]

hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickControls2",
    "PySide6.QtSvg",
    "PySide6.QtNetwork",
    "pydantic",
]

excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "tkinter",
]

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

# Trim unused PySide6/Qt translations, extra QML themes, and unused plugins to cut bundle size
_DROP_SUBSTRINGS = (
    "pyside6/translations/",
    "opengl32sw.dll",
    "qtquick/controls/material",
    "qtquick/controls/universal",
    "qtquick/controls/fusion",
    "qtquick/controls/imagine",
    "qtquick/controls/fluentwinui3",
    "qtquick/controls/ios",
    "qtquick/controls/macos",
    "qtquick/particles",
    "qtquick/virtualkeyboard",
    "qtquick/timeline",
    "qtquick/localstorage",
    "qtquick/dialogs",
    "qtquick/pdf",
    "qtquick/effects",
    "qt5compat",
    "qtquick3d",
    "plugins/sqldrivers",
    "plugins/qmltooling",
    "plugins/designer",
    "plugins/sensors",
    "plugins/position",
    "plugins/geoservices",
    "plugins/multimedia",
    "plugins/texttospeech",
    "plugins/webview",
    "plugins/generic",
    "qgif.dll",
    "qtiff.dll",
    "qwebp.dll",
    "qwbmp.dll",
    "qtga.dll",
    "qmng.dll",
    "qjp2.dll",
    "qicns.dll",
)


def _keep_entry(entry) -> bool:
    dest = entry[0].replace("\\", "/").lower()
    return not any(tok in dest for tok in _DROP_SUBSTRINGS)


a.binaries = [e for e in a.binaries if _keep_entry(e)]
a.datas = [e for e in a.datas if _keep_entry(e)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DesktopOverlayDrawingAssistant",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(project_root / "assets" / "app_icon.ico"),
    version=str(project_root / "packaging" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="DesktopOverlayDrawingAssistant",
)
