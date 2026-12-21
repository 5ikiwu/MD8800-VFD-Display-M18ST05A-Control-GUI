param([string]$Python = ".venv/Scripts/python.exe")
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & $Python -m PyInstaller --noconfirm --clean --windowed --onedir `
        --name 'MD8800 VFD Studio' --specpath build `
        --collect-all soundcard --hidden-import pystray._win32 `
        --collect-submodules winrt.windows.foundation.collections `
        --exclude-module scipy --exclude-module matplotlib --exclude-module pandas `
        md8800_gui.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }

    & $Python scripts/bundle_licenses.py 'dist/MD8800 VFD Studio/Third-party licenses'
    if ($LASTEXITCODE -ne 0) { throw "License collection failed ($LASTEXITCODE)" }

    Copy-Item README.md -Destination 'dist/MD8800 VFD Studio'
    Copy-Item docs -Recurse -Destination 'dist/MD8800 VFD Studio/docs'
    Compress-Archive -Path 'dist/MD8800 VFD Studio' `
        -DestinationPath 'dist/MD8800-VFD-Studio-windows.zip' -Force
} finally {
    Pop-Location
}
