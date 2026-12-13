param([string]$DistPath = 'dist', [switch]$Standalone, [switch]$IncludeQwen)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Run the installer first.' }
if (-not (Test-Path -LiteralPath 'models\pose_landmarker_lite.task')) { throw 'Download the model first.' }
if (-not (Test-Path -LiteralPath 'models\face_landmarker.task')) { throw 'Download the face model first.' }
$env:MPLCONFIGDIR = Join-Path $projectRoot 'tmp\mpl-build'
$env:MPLBACKEND = 'Agg'
$distRoot = [System.IO.Path]::GetFullPath((Join-Path $projectRoot $DistPath))
if (-not $distRoot.StartsWith($projectRoot + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) { throw 'Build output must stay inside the project.' }
if ($Standalone) {
    $version = & $pythonPath -c 'from sitwell import __version__; print(__version__)'
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') { throw 'Could not read application version.' }
    $variant = if ($IncludeQwen) { 'WithQwen' } else { 'NoQwen' }
    $name = "SitWell-$version-Windows-x64-$variant"
    $workRoot = Join-Path $projectRoot ('tmp\standalone-' + $version + '-' + $variant)
    $licenseRoot = Join-Path $workRoot 'THIRD_PARTY_LICENSES'
    & $pythonPath tools/collect_notices.py --destination $licenseRoot
    if ($LASTEXITCODE -ne 0) { throw 'Could not collect third-party notices.' }
    $bundleArgs = @('--standalone-name', $name, '--notices', $licenseRoot)
    if ($IncludeQwen) { $bundleArgs += '--include-qwen' }
    & $pythonPath -m PyInstaller --noconfirm --distpath $distRoot --workpath (Join-Path $workRoot 'build') SitWell.spec -- @bundleArgs
    if ($LASTEXITCODE -ne 0) { throw 'Standalone packaging failed.' }
    Write-Host ('Built ' + (Join-Path $distRoot ($name + '.exe'))) -ForegroundColor Green
    return
}
$portableRoot = Join-Path $distRoot 'SitWell'
$portableData = Join-Path $portableRoot 'data'
$dataBackup = $null
if (Test-Path -LiteralPath $portableData) {
    $dataBackup = Join-Path $projectRoot ('Backup\' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '-build-data')
    New-Item -ItemType Directory -Path $dataBackup -Force | Out-Null
    Copy-Item -LiteralPath $portableData -Destination (Join-Path $dataBackup 'data') -Recurse
    Write-Host ('Preserved existing user data: ' + $dataBackup)
}
try {
    & $pythonPath -m PyInstaller --noconfirm --distpath $distRoot SitWell.spec
    if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
} finally {
    if ($dataBackup) {
        New-Item -ItemType Directory -Path $portableRoot -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $dataBackup 'data') -Destination $portableRoot -Recurse -Force
        Write-Host 'Restored existing user data.'
    }
}
$reviewModel = Join-Path $projectRoot 'review-model'
if ($IncludeQwen) {
    if (-not (Test-Path -LiteralPath (Join-Path $reviewModel 'qwen3-0.6b-q4.gguf'))) { throw 'Qwen model missing.' }
    Copy-Item -LiteralPath $reviewModel -Destination (Join-Path $portableRoot '_internal') -Recurse -Force
}
Copy-Item -LiteralPath 'README.md','TESTING.md','THIRD_PARTY_NOTICES.md','TEST_REPORT.md' -Destination $portableRoot -Force
# Use a Unicode code-point filename so this script also works in Windows PowerShell 5.
$quickStartName = ([char]0x5148).ToString() + [char]0x770B + [char]0x8FD9 + [char]0x91CC + '.txt'
Copy-Item -LiteralPath $quickStartName -Destination $portableRoot -Force
& $pythonPath tools/collect_notices.py --destination (Join-Path $portableRoot 'THIRD_PARTY_LICENSES')
if ($LASTEXITCODE -ne 0) { throw 'Could not collect third-party notices.' }
Write-Host ('Built ' + (Join-Path $portableRoot 'SitWell.exe') + '. Keep the entire SitWell folder together.') -ForegroundColor Green
