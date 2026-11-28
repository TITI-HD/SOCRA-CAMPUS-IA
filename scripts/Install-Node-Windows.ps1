[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$MinimumNode = [version]'22.19.0'

function Get-NodeVersion {
    $cmd = Get-Command node -ErrorAction SilentlyContinue
    if (-not $cmd) { return $null }
    $raw = (& $cmd.Source --version 2>$null | Select-Object -First 1)
    if ($LASTEXITCODE -ne 0 -or -not $raw) { return $null }
    try { return [version]$raw.Trim().TrimStart('v') } catch { return $null }
}

$current = Get-NodeVersion
if ($current -and $current -ge $MinimumNode) {
    Write-Host "Node.js $current est déjà compatible (>= $MinimumNode)." -ForegroundColor Green
    exit 0
}

$winget = Get-Command winget -ErrorAction SilentlyContinue
if (-not $winget) {
    throw "Node.js $MinimumNode minimum est requis. winget est absent ; installe une version LTS depuis https://nodejs.org/en/download, puis rouvre PowerShell."
}
Write-Host "Node.js actuel : $(if ($current) {$current} else {'absent'}). Installation/mise à niveau de la branche LTS..." -ForegroundColor Cyan
& $winget.Source install --id OpenJS.NodeJS.LTS --exact --accept-source-agreements --accept-package-agreements
$installExit = $LASTEXITCODE

function Refresh-NodePath {
    $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = @($machinePath, $userPath) -join ';'
}
Refresh-NodePath
$current = Get-NodeVersion
if ($installExit -ne 0 -or -not $current -or $current -lt $MinimumNode) {
    Write-Warning 'Installation initiale absente ou version encore trop ancienne ; tentative de mise à niveau du paquet Node.js LTS existant.'
    & $winget.Source upgrade --id OpenJS.NodeJS.LTS --exact --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) { throw 'Installation/mise à niveau Node.js échouée. Vérifie le DNS, winget et les droits Windows.' }
    Refresh-NodePath
    $current = Get-NodeVersion
}
if (-not $current -or $current -lt $MinimumNode) {
    throw "Node.js est installé mais la session détecte encore '$current'. Ferme/réouvre PowerShell, vérifie Get-Command node, puis relance ce script."
}
Write-Host "Node.js $current prêt ; npm $((& npm --version).Trim())." -ForegroundColor Green
