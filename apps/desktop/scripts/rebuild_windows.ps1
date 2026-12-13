$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot

$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    & (Join-Path $PSScriptRoot 'install.ps1')
}

& (Join-Path $PSScriptRoot 'build.ps1') -Standalone -IncludeQwen -DistPath output
