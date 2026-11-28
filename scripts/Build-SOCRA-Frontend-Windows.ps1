[CmdletBinding()]
param([switch]$Offline)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Front = Join-Path $Root 'frontend'
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Node.js absent.' }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'npm absent.' }
$nodeText = (& node --version).Trim()
if ([version]$nodeText.TrimStart('v') -lt [version]'22.19.0') { throw "Node.js $nodeText trop ancien ; 22.19.0+ est requis pour OpenMAIC." }
Push-Location $Front
try {
    $needsInstall = (-not (Test-Path 'node_modules\react\package.json')) -or (-not (Test-Path 'node_modules\vite\bin\vite.js')) -or (-not (Test-Path 'node_modules\typescript\bin\tsc'))
    if ($needsInstall) {
        if ($Offline) { & npm install --offline } else { & npm install }
        if ($LASTEXITCODE -ne 0) { throw 'Installation frontend impossible. Vérifie le DNS npm ou le cache local npm.' }
    }
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Build React/Vite échoué. Consulte les erreurs TypeScript ci-dessus.' }
    if (-not (Test-Path 'dist\index.html')) { throw 'Le build a terminé sans frontend\dist\index.html.' }
    Write-Host 'Build React/Vite terminé : frontend\dist.' -ForegroundColor Green
} finally { Pop-Location }
