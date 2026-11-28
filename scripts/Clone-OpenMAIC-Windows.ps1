[CmdletBinding()]
param(
    [string]$Ref = 'v1.5.0',
    [string]$SourceZip,
    [switch]$Offline,
    [switch]$InstallDependencies
)
$ErrorActionPreference = 'Stop'
$installer = Join-Path $PSScriptRoot 'Install-OpenMAIC-Hybrid-Windows.ps1'
if (-not (Test-Path $installer)) { throw "Script d'installation introuvable : $installer" }
$params = @{ Ref = $Ref }
if ($SourceZip) { $params.SourceZip = $SourceZip }
if ($Offline) { $params.Offline = $true }
if (-not $InstallDependencies) { $params.SkipDependencyInstall = $true }
& $installer @params
if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "Installation OpenMAIC échouée (code $LASTEXITCODE)." }
