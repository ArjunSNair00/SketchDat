$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== Python Version ==="
python --version

Write-Host "`n=== Installed Python Packages (pip freeze) ==="
python -m pip freeze

Write-Host "`n=== Bundled Qt6 DLLs & Plugins in dist\DesktopOverlayDrawingAssistant ==="
$DistDir = Join-Path $ProjectRoot "dist\DesktopOverlayDrawingAssistant"
if (Test-Path $DistDir) {
    Get-ChildItem -Path $DistDir -Recurse -File |
        Where-Object { $_.Name -match "^(Qt6|PySide6|shiboken6)" -or $_.Extension -eq ".dll" } |
        Select-Object -ExpandProperty FullName |
        Sort-Object
} else {
    Write-Host "dist\DesktopOverlayDrawingAssistant not found. Run .\packaging\build_windows.ps1 first."
}
