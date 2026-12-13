$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    $created = $false
    $launcherCommand = Get-Command py -ErrorAction SilentlyContinue
    if ($launcherCommand) {
        & py -3.12 -c "import sys, platform; raise SystemExit(0 if sys.version_info[:2] == (3, 12) and platform.architecture()[0] == '64bit' else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            & py -3.12 -m venv .venv
            $created = ($LASTEXITCODE -eq 0)
        }
    }
    if (-not $created) {
        $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
        if ($pythonCommand) {
            $pythonCheck = & python -c "import sys, platform; print(f'{sys.version_info.major}.{sys.version_info.minor}|{platform.architecture()[0]}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $pythonCheck -eq '3.12|64bit') {
                & python -m venv .venv
                $created = ($LASTEXITCODE -eq 0)
            }
        }
    }
    if (-not $created) {
        throw '64-bit Python 3.12 is required to rebuild the Windows package. Install Python 3.12 and ensure py -3.12 works.'
    }
}
& $pythonPath -m ensurepip --upgrade
if ($LASTEXITCODE -ne 0) { throw 'pip installation failed.' }
& $pythonPath -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check network access.' }
& $pythonPath tools/download_model.py
if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Check network access to storage.googleapis.com.' }
Write-Host 'Ready. Run the application launcher.' -ForegroundColor Green
