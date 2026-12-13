$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$kitRoot = Join-Path $PSScriptRoot 'android-build-kit'
$jdk = Join-Path $kitRoot 'jdk'
$buildTools = Join-Path $kitRoot 'build-tools'
$platformJar = Join-Path $kitRoot 'platform\android.jar'
$zxingJar = Join-Path $kitRoot 'zxing-core-3.5.3.jar'

foreach ($path in @($jdk, $buildTools, $platformJar, $zxingJar)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Bundled Android build dependency is missing: $path" }
}

& (Join-Path $PSScriptRoot 'build_android.ps1') `
    -Jdk $jdk `
    -PlatformJar $platformJar `
    -BuildTools $buildTools `
    -ZxingJar $zxingJar
