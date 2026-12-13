# Build the Windows package with uv + PyInstaller.
#   pwsh -File apps/desktop/scripts/build.ps1                    # portable folder dist\SitWell
#   pwsh -File apps/desktop/scripts/build.ps1 -IncludeQwen       # ... with the local AI review model
#   pwsh -File apps/desktop/scripts/build.ps1 -Standalone -IncludeQwen -DistPath output
# DistPath is relative to apps/desktop and must stay inside it.
param([string]$DistPath = 'dist', [switch]$Standalone, [switch]$IncludeQwen)
$ErrorActionPreference = 'Stop'
$desktopRoot = Split-Path -Parent $PSScriptRoot
$repoRoot = Split-Path -Parent (Split-Path -Parent $desktopRoot)
$specPath = Join-Path $desktopRoot 'packaging\SitWell.spec'
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'uv is required. Install it from https://docs.astral.sh/uv/ and run scripts\install.ps1.' }
Set-Location -LiteralPath $repoRoot
# The workspace root is virtual: extras must be requested across workspace members.
& uv sync --all-packages --extra build
if ($LASTEXITCODE -ne 0) { throw 'uv sync --all-packages --extra build failed.' }
$models = Join-Path $desktopRoot 'assets\models'
if (-not (Test-Path -LiteralPath (Join-Path $models 'pose_landmarker_lite.task'))) { throw 'Download the pose model first (scripts\install.ps1).' }
if (-not (Test-Path -LiteralPath (Join-Path $models 'face_landmarker.task'))) { throw 'Download the face model first (scripts\install.ps1).' }
$env:MPLCONFIGDIR = Join-Path $desktopRoot 'tmp\mpl-build'
$env:MPLBACKEND = 'Agg'
$distRoot = [System.IO.Path]::GetFullPath((Join-Path $desktopRoot $DistPath))
if (-not $distRoot.StartsWith($desktopRoot + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) { throw 'Build output must stay inside apps\desktop.' }
$collectNotices = Join-Path $PSScriptRoot 'collect_notices.py'
$specArgs = @()
if ($IncludeQwen) { $specArgs += '--include-qwen' }
if ($Standalone) {
    $version = & uv run --no-sync python -c 'from sitwell_desktop import __version__; print(__version__)'
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') { throw 'Could not read application version.' }
    $variant = if ($IncludeQwen) { 'WithQwen' } else { 'NoQwen' }
    $name = "SitWell-$version-Windows-x64-$variant"
    $workRoot = Join-Path $desktopRoot ('tmp\standalone-' + $version + '-' + $variant)
    $licenseRoot = Join-Path $workRoot 'THIRD_PARTY_LICENSES'
    & uv run --no-sync python $collectNotices --destination $licenseRoot
    if ($LASTEXITCODE -ne 0) { throw 'Could not collect third-party notices.' }
    $specArgs += @('--standalone-name', $name, '--notices', $licenseRoot)
    & uv run --no-sync pyinstaller --noconfirm --distpath $distRoot --workpath (Join-Path $workRoot 'build') $specPath -- @specArgs
    if ($LASTEXITCODE -ne 0) { throw 'Standalone packaging failed.' }
    Write-Host ('Built ' + (Join-Path $distRoot ($name + '.exe'))) -ForegroundColor Green
    return
}
$portableRoot = Join-Path $distRoot 'SitWell'
$portableData = Join-Path $portableRoot 'data'
$dataBackup = $null
if (Test-Path -LiteralPath $portableData) {
    $dataBackup = Join-Path $desktopRoot ('Backup\' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '-build-data')
    New-Item -ItemType Directory -Path $dataBackup -Force | Out-Null
    Copy-Item -LiteralPath $portableData -Destination (Join-Path $dataBackup 'data') -Recurse
    Write-Host ('Preserved existing user data: ' + $dataBackup)
}
try {
    & uv run --no-sync pyinstaller --noconfirm --distpath $distRoot --workpath (Join-Path $desktopRoot 'tmp\build') $specPath -- @specArgs
    if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
} finally {
    if ($dataBackup) {
        New-Item -ItemType Directory -Path $portableRoot -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $dataBackup 'data') -Destination $portableRoot -Recurse -Force
        Write-Host 'Restored existing user data.'
    }
}
foreach ($doc in 'README.md', 'THIRD_PARTY_NOTICES.md') {
    $docPath = Join-Path $repoRoot $doc
    if (Test-Path -LiteralPath $docPath) { Copy-Item -LiteralPath $docPath -Destination $portableRoot -Force }
}
# The help file is bundled into _internal for the app; also place a visible copy
# next to the EXE. Unicode code points keep Windows PowerShell 5 happy.
$quickStartName = ([char]0x5148).ToString() + [char]0x770B + [char]0x8FD9 + [char]0x91CC + '.txt'
Copy-Item -LiteralPath (Join-Path $desktopRoot ('packaging\' + $quickStartName)) -Destination $portableRoot -Force
& uv run --no-sync python $collectNotices --destination (Join-Path $portableRoot 'THIRD_PARTY_LICENSES')
if ($LASTEXITCODE -ne 0) { throw 'Could not collect third-party notices.' }
Write-Host ('Built ' + (Join-Path $portableRoot 'SitWell.exe') + '. Keep the entire SitWell folder together.') -ForegroundColor Green
