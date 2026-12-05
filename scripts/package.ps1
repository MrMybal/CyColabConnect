<# Build a standalone Windows x64 application and a GitHub-mode CyInstaller release. #>
param(
    [Parameter(Mandatory = $true)][string]$Engine,
    [string]$Previous,
    [string]$OutputRoot,
    [switch]$SkipTests,
    [switch]$SkipWebBuild,
    [switch]$ReuseAnalysis
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$Engine = (Resolve-Path -LiteralPath $Engine).Path
if (-not (Test-Path -LiteralPath (Join-Path (Split-Path $Engine) 'cyinstall-ui.exe'))) {
    throw 'The matching cyinstall-ui.exe must be beside the CLI.'
}
if ($Previous) { $Previous = (Resolve-Path -LiteralPath $Previous).Path }
function Invoke-Checked([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command failed ($LASTEXITCODE)" }
}
if (-not $env:COLABCONNECT_CYMCP_BUNDLE) {
    $nativeArgs = @('-S', 'integrations/cymcp', '-B', 'build/native-release', '-DCYMCP_BUILD_CODE_MODE=ON', '-DBUILD_TESTING=OFF', '-DCMAKE_BUILD_TYPE=Release')
    if ($env:COLABCONNECT_CYMCP_SOURCE_DIR) { $nativeArgs += "-DCOLABCONNECT_CYMCP_SOURCE_DIR=$env:COLABCONNECT_CYMCP_SOURCE_DIR" }
    if ($env:CYMCP_QUICKJS_SOURCE_DIR) { $nativeArgs += "-DCYMCP_QUICKJS_SOURCE_DIR=$env:CYMCP_QUICKJS_SOURCE_DIR" }
    Invoke-Checked 'cmake' $nativeArgs
    Invoke-Checked 'cmake' @('--build', 'build/native-release', '--config', 'Release', '--parallel', '4')
    Invoke-Checked 'cmake' @('--install', 'build/native-release', '--config', 'Release', '--prefix', 'build/native-install')
    $env:COLABCONNECT_CYMCP_BUNDLE = "$root/build/native-install"
}
Push-Location backend
try { Invoke-Checked 'uv' @('sync', '--locked', '--group', 'build') } finally { Pop-Location }
$python = "$root/backend/.venv/Scripts/python.exe"
$verifyArgs = @('scripts/verify_cyinstaller.py', '--engine', $Engine, '--platform', 'win-x64')
if ($Previous) { $verifyArgs += @('--previous', $Previous) }
Invoke-Checked $python $verifyArgs
Invoke-Checked $Engine @('--json', 'manifest', 'validate', '.cyinstaller/cyinstaller.json')
if (-not $SkipWebBuild) {
Push-Location .CyDocBuild
try {
    Invoke-Checked 'npm.cmd' @('ci', '--cache', "$root/.cache/npm")
    Invoke-Checked 'npm.cmd' @('run', 'check')
} finally { Pop-Location }
Push-Location frontend
try {
    Invoke-Checked 'npm.cmd' @('ci', '--cache', "$root/.cache/npm")
    Invoke-Checked 'npm.cmd' @('run', 'build')
} finally { Pop-Location }
}
if (-not (Test-Path Documentation/Documentation.html) -or -not (Test-Path frontend/dist/index.html)) {
    throw 'Build the frontend and documentation before packaging.'
}
Push-Location backend
try {
    if (-not $SkipTests) { Invoke-Checked 'uv' @('run', '--locked', '--group', 'build', 'pytest', '-q', '-p', 'no:cacheprovider') }
} finally { Pop-Location }
$python = "$root/backend/.venv/Scripts/python.exe"
$version = (& $python -c 'from colabconnect import __version__; print(__version__)').Trim()
if (-not $OutputRoot) { $OutputRoot = "$root/out" }
$output = "$OutputRoot/v$version-win-x64"
if (Test-Path -LiteralPath $output) { throw "Release destination already exists: $output" }
$env:PYINSTALLER_CONFIG_DIR = "$root/.cache/pyinstaller"
$pyinstallerArgs = @('-m', 'PyInstaller', '--noconfirm')
if (-not $ReuseAnalysis) { $pyinstallerArgs += '--clean' }
$pyinstallerArgs += @(
    '--distpath', 'dist/win-x64', '--workpath', 'build/pyinstaller', 'scripts/ColabConnect.spec'
)
Invoke-Checked $python $pyinstallerArgs
$payload = "$root/dist/win-x64/CyColabConnect"
foreach ($file in @('README.md', 'README.fr.md', 'LICENSE', 'NOTICE', 'CHANGELOG.md')) {
    Copy-Item -LiteralPath "$root/$file" -Destination $payload
}
Copy-Item -LiteralPath "$root/docs" -Destination "$payload/docs" -Recurse -Force
Copy-Item -LiteralPath "$root/Documentation" -Destination "$payload/Documentation" -Recurse -Force
Copy-Item -LiteralPath "$root/integrations" -Destination "$payload/integrations" -Recurse -Force
Invoke-Checked $python @('scripts/verify_standalone.py', "$payload/CyColabConnect.exe")
$releaseArgs = @('release', '--manifest', '.cyinstaller/cyinstaller.json', '--changelog', 'CHANGELOG.md',
    '--app-dir', $payload, '--version', $version, '--out', $output,
    '--platform', 'win-x64', '--notes-file', "$OutputRoot/v$version-notes.md")
if ($Previous) { $releaseArgs += @('--previous', $Previous) }
Invoke-Checked $Engine $releaseArgs
Write-Host "GitHub-mode release: $output"
