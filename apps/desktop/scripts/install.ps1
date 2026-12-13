# Install the desktop app's dependencies with uv and download the MediaPipe models.
$ErrorActionPreference = 'Stop'
$desktopRoot = Split-Path -Parent $PSScriptRoot
$repoRoot = Split-Path -Parent (Split-Path -Parent $desktopRoot)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is required. Install it from https://docs.astral.sh/uv/ (e.g. powershell -c "irm https://astral.sh/uv/install.ps1 | iex"), then rerun this script.'
}
Set-Location -LiteralPath $repoRoot
# uv provisions a 64-bit Python 3.12 automatically if none is installed.
& uv sync
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check network access.' }
& uv run python (Join-Path $PSScriptRoot 'download_model.py')
if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Check network access to storage.googleapis.com.' }
Write-Host 'Ready. Run the application launcher.' -ForegroundColor Green
