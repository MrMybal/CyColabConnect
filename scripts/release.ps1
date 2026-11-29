<# Build locally in GitHub mode. Publication is explicit and uses the maintainer's gh authentication. #>
param(
    [Parameter(Mandatory = $true)][string]$Engine,
    [string]$Previous,
    [Parameter(Mandatory = $true)][string]$LinuxRelease,
    [switch]$Publish
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
& "$PSScriptRoot/package.ps1" -Engine $Engine -Previous $Previous
$version = (& "$root/backend/.venv/Scripts/python.exe" -c 'from colabconnect import __version__; print(__version__)').Trim()
$assembleArgs = @("$PSScriptRoot/assemble_release.py", '--engine', $Engine, '--version', $version)
if ($Previous) { $assembleArgs += @('--previous', $Previous) }
$assembleArgs += @("$root/out/v$version-win-x64", $LinuxRelease)
& "$root/backend/.venv/Scripts/python.exe" @assembleArgs
if ($LASTEXITCODE -ne 0) { throw 'Release assembly failed.' }
if ($Publish) {
    $version = (& "$root/backend/.venv/Scripts/python.exe" -c 'from colabconnect import __version__; print(__version__)').Trim()
    $assets = @(Get-ChildItem -LiteralPath "$root/out/v$version" -File | Select-Object -ExpandProperty FullName)
    & gh release create "v$version" @assets --repo 'MrMybal/CyColabConnect' --title "CyColabConnect v$version" --notes-file "$root/out/v$version-notes.md"
    if ($LASTEXITCODE -ne 0) { throw 'GitHub publication failed.' }
}
