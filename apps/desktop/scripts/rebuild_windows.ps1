# One-step rebuild of the standalone Windows EXE with the bundled Qwen review model.
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'install.ps1')
& (Join-Path $PSScriptRoot 'build.ps1') -Standalone -IncludeQwen -DistPath output
