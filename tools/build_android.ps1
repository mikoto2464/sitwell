param(
    [Parameter(Mandatory=$true)][string]$Jdk,
    [Parameter(Mandatory=$true)][string]$PlatformJar,
    [Parameter(Mandatory=$true)][string]$BuildTools,
    [Parameter(Mandatory=$true)][string]$ZxingJar
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$Jdk = (Resolve-Path -LiteralPath $Jdk).Path
$PlatformJar = (Resolve-Path -LiteralPath $PlatformJar).Path
$BuildTools = (Resolve-Path -LiteralPath $BuildTools).Path
$ZxingJar = (Resolve-Path -LiteralPath $ZxingJar).Path
$sourceDir = Join-Path $root 'android'
$version = ([xml](Get-Content -LiteralPath (Join-Path $sourceDir 'AndroidManifest.xml') -Raw)).manifest.GetAttribute('versionName', 'http://schemas.android.com/apk/res/android')
$work = Join-Path $root ('tmp\android-build-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
$classes = Join-Path $work 'classes'
$dex = Join-Path $work 'dex'
$signing = Join-Path $root 'tmp\android-signing'
$output = Join-Path $root 'output'
New-Item -ItemType Directory -Path $classes,$dex,$signing,$output -Force | Out-Null

function Invoke-BuildStep($executable, [string[]]$arguments) {
    & $executable @arguments
    if ($LASTEXITCODE -ne 0) { throw "Build step failed: $executable" }
}

$java = Join-Path $Jdk 'bin\java.exe'
$jar = Join-Path $Jdk 'bin\jar.exe'
$keystore = Join-Path $signing 'sitwell-local-test.p12'
if (-not (Test-Path -LiteralPath $keystore)) {
    Invoke-BuildStep (Join-Path $Jdk 'bin\keytool.exe') @('-genkeypair','-keystore',$keystore,'-storepass','android','-keypass','android','-alias','sitwell','-dname','CN=SitWell Local Test','-keyalg','RSA','-keysize','2048','-validity','3650')
}
$sources = @(Get-ChildItem -LiteralPath (Join-Path $sourceDir 'src') -Recurse -Filter '*.java' | ForEach-Object FullName)
Invoke-BuildStep (Join-Path $Jdk 'bin\javac.exe') (@('--release','8','-encoding','UTF-8','-classpath',"$PlatformJar;$ZxingJar",'-d',$classes) + $sources)
$program = Join-Path $work 'program.jar'
Invoke-BuildStep $jar @('cf',$program,'-C',$classes,'.')
Invoke-BuildStep $java @('-cp',(Join-Path $BuildTools 'lib\d8.jar'),'com.android.tools.r8.D8','--min-api','24','--lib',$PlatformJar,'--output',$dex,$program,$ZxingJar)
$unsigned = Join-Path $work 'unsigned.apk'
$aligned = Join-Path $work 'aligned.apk'
$apk = Join-Path $output "SitWell-$version-Android.apk"
Invoke-BuildStep (Join-Path $BuildTools 'aapt2.exe') @('link','-I',$PlatformJar,'--manifest',(Join-Path $sourceDir 'AndroidManifest.xml'),'-A',(Join-Path $sourceDir 'assets'),'-o',$unsigned)
Invoke-BuildStep $jar @('ufM',$unsigned,'-C',$dex,'classes.dex')
Invoke-BuildStep (Join-Path $BuildTools 'zipalign.exe') @('-f','4',$unsigned,$aligned)
$signer = Join-Path $BuildTools 'lib\apksigner.jar'
Invoke-BuildStep $java @('-jar',$signer,'sign','--ks',$keystore,'--ks-pass','pass:android','--ks-key-alias','sitwell','--out',$apk,$aligned)
Invoke-BuildStep $java @('-jar',$signer,'verify','--verbose',$apk)
Invoke-BuildStep (Join-Path $BuildTools 'aapt2.exe') @('dump','badging',$apk)
Write-Output $apk
