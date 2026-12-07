# Builds desktop\dist\IHRG Swiss Manager.exe. Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1
# Needs Python 3.10, 3.11 or 3.12 from python.org. Any of these is found: the "py" launcher
# (installed with python.org Python) or "python" on PATH. The Microsoft Store "python" shortcut
# that only opens the Store is skipped. To use a particular Python, pass its path:
#   powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1 -Python "C:\Python312\python.exe"
param([string]$Python = "")
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $here ".venv"
$py = Join-Path $venv "Scripts\python.exe"
$supported = @("3.12", "3.11", "3.10")

# Runs a Python command line (exe + leading args) and returns its "major.minor", or $null.
function Get-PyVersion([string[]]$cmd) {
    try {
        $exe = $cmd[0]
        $rest = @()
        if ($cmd.Length -gt 1) { $rest = $cmd[1..($cmd.Length - 1)] }
        $out = & $exe @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) { return ([string]$out).Trim() }
    } catch { }
    return $null
}

# The first Python 3.10-3.12 found, as an exe plus arguments.
function Find-Python {
    $tried = @()
    if ($Python) {
        $v = Get-PyVersion @($Python)
        if ($v -and $supported -contains $v) { return ,@($Python) }
        if (-not $v) { $v = "not working" }
        throw "The Python given with -Python ($Python) is $v. Use Python 3.10, 3.11 or 3.12."
    }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($s in $supported) {
            $v = Get-PyVersion @("py", "-$s")
            if ($v -eq $s) { return ,@("py", "-$s") }
        }
        $found = Get-PyVersion @("py", "-3")
        if (-not $found) { $found = "no Python" }
        $tried += "py launcher (found: $found)"
    }
    foreach ($name in @("python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        if ($cmd.Source -like "*\WindowsApps\*") { $tried += "$name (Microsoft Store shortcut, skipped)"; continue }
        $v = Get-PyVersion @($cmd.Source)
        if ($v -and $supported -contains $v) { return ,@($cmd.Source) }
        if (-not $v) { $v = "unknown" }
        $tried += "$name at $($cmd.Source) (version $v)"
    }
    $msg = "No Python 3.10, 3.11 or 3.12 found."
    if ($tried.Count) { $msg += " Checked: " + ($tried -join "; ") + "." }
    $msg += " Install Python 3.12 from https://www.python.org/downloads/windows/ (tick 'Add python.exe to PATH'), open a new PowerShell window and run this again."
    throw $msg
}

# A build environment from an earlier, failed attempt (or another Python version) is rebuilt.
if ((Test-Path $venv) -and -not ((Test-Path $py) -and ($supported -contains (Get-PyVersion @($py))))) {
    Write-Host "Removing the incomplete build environment in $venv"
    Remove-Item -Recurse -Force $venv
}

if (-not (Test-Path $py)) {
    $base = Find-Python
    $exe = $base[0]
    $rest = @()
    if ($base.Length -gt 1) { $rest = $base[1..($base.Length - 1)] }
    Write-Host "Creating the build environment in $venv with Python $(Get-PyVersion $base) ($($base -join ' '))"
    & $exe @rest -m venv $venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $py)) {
        if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }
        throw "Couldn't create the virtual environment with '$($base -join ' ')'. See the messages above. If the folder is inside OneDrive or a synced folder, copy the project to a plain folder such as C:\IHRG and try again."
    }
}

Write-Host "Installing the build tools (the first time takes a few minutes)"
& $py -m pip install --disable-pip-version-check -q -r (Join-Path $here "requirements-desktop.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed: check the internet connection, then run this again." }

& $py -m PyInstaller --noconfirm --clean `
    --workpath (Join-Path $here "build") `
    --distpath (Join-Path $here "dist") `
    (Join-Path $here "ihrg-swiss-manager.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed: see the messages above." }

Write-Host ""
Write-Host "Built: $(Join-Path $here 'dist\IHRG Swiss Manager.exe')"
