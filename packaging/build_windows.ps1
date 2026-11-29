$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== 1. Running unit & integration tests ==="
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m compileall -q main.py src tests benchmarks
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== 2. Cleaning previous build artifacts ==="
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist") { Remove-Item -Recurse -Force "dist" }

Write-Host "=== 3. Building standalone bundle with PyInstaller ==="
python -m PyInstaller --clean --noconfirm "packaging\DesktopOverlayDrawingAssistant.spec"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$BundleDir = Join-Path $ProjectRoot "dist\DesktopOverlayDrawingAssistant"
Copy-Item "packaging\PORTABLE_README.txt" (Join-Path $BundleDir "README.txt")
Copy-Item "LICENSE" (Join-Path $BundleDir "LICENSE")
Copy-Item "THIRD_PARTY_LICENSES.md" (Join-Path $BundleDir "THIRD_PARTY_LICENSES.md")
$LicOut = Join-Path $BundleDir "licenses"
New-Item -ItemType Directory -Force -Path $LicOut | Out-Null
$PySideLicDir = python -c "import PySide6, pathlib; print(pathlib.Path(PySide6.__file__).parent / 'LICENSES')"
if (Test-Path $PySideLicDir) { Copy-Item "$PySideLicDir\*" $LicOut -Recurse -Force }

Write-Host "=== 4. Creating portable ZIP archive ==="
$PortableZip = Join-Path $ProjectRoot "dist\DesktopOverlayDrawingAssistant-1.0.0-win64-portable.zip"
Compress-Archive -Path "$BundleDir\*" -DestinationPath $PortableZip -Force
Write-Host "Portable archive created: $PortableZip"

function Find-Iscc {
    # 1. Already on PATH (e.g. via a shim or manual PATH entry).
    $cmd = Get-Command "iscc.exe" -ErrorAction SilentlyContinue
    if ($null -ne $cmd) { return $cmd.Source }

    # 2. Registry: Inno Setup records its install directory in the App Paths key.
    $appPath = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\ISCC.exe"
    if (Test-Path $appPath) {
        $exe = (Get-ItemProperty -Path $appPath -ErrorAction SilentlyContinue).'(default)'
        if ($exe -and (Test-Path $exe)) { return $exe }
    }

    # 3. Scan Program Files for any Inno Setup version (6, 7, ...), preferring the newest.
    $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }
    foreach ($root in $roots) {
        if (-not (Test-Path $root)) { continue }
        $found = Get-ChildItem -Path $root -Filter "Inno Setup *" -Directory -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending |
            ForEach-Object { Join-Path $_.FullName "ISCC.exe" } |
            Where-Object { Test-Path $_ } |
            Select-Object -First 1
        if ($found) { return $found }
    }

    return $null
}

$IsccPath = Find-Iscc

if ($null -ne $IsccPath) {
    Write-Host "=== 5. Building Windows Installer with Inno Setup ==="
    & $IsccPath "packaging\installer.iss"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    Write-Host "Inno Setup (ISCC.exe) not found; skipped installer compilation."
}

Write-Host "=== 6. Generating SHA-256 checksums ==="
$Artifacts = Get-ChildItem -Path (Join-Path $ProjectRoot "dist") -File | Where-Object { $_.Extension -in ".zip", ".exe" }
$Checksums = foreach ($a in $Artifacts) {
    $h = (Get-FileHash -Path $a.FullName -Algorithm SHA256).Hash.ToLower()
    "$h  $($a.Name)"
}
$SumFile = Join-Path $ProjectRoot "dist\SHA256SUMS.txt"
$Checksums | Set-Content -Path $SumFile -Encoding UTF8
Get-Content $SumFile
