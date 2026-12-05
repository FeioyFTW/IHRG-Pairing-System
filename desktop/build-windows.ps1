# Builds desktop\dist\IHRG Swiss Manager.exe. Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1
# Needs Python 3.10-3.12 from python.org (the "py" launcher or "python" on PATH).
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $here ".venv"
$py = Join-Path $venv "Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "Creating the build environment in $venv"
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv $venv } else { python -m venv $venv }
    if ($LASTEXITCODE -ne 0) { throw "Couldn't create the virtual environment" }
}
& $py -m pip install --disable-pip-version-check -q -r (Join-Path $here "requirements-desktop.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

& $py -m PyInstaller --noconfirm --clean `
    --workpath (Join-Path $here "build") `
    --distpath (Join-Path $here "dist") `
    (Join-Path $here "ihrg-swiss-manager.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host ""
Write-Host "Built: $(Join-Path $here 'dist\IHRG Swiss Manager.exe')"
