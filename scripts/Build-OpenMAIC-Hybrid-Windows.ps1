[CmdletBinding()]
param([switch]$RunTests)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$OpenRoot = Join-Path $Root 'vendor\OpenMAIC'
if (-not (Test-Path (Join-Path $OpenRoot 'package.json'))) { throw 'Code OpenMAIC absent. Exécute Install-OpenMAIC-Hybrid-Windows.ps1.' }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Node.js absent.' }
if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) { throw 'pnpm absent ; installe pnpm 10.28.0.' }
$nodeText = (& node --version).Trim()
if ([version]$nodeText.TrimStart('v') -lt [version]'22.19.0') { throw "Node.js $nodeText trop ancien ; 22.19.0+ requis." }
$pnpmText = (& pnpm --version).Trim()
if ($pnpmText -ne '10.28.0') { throw "pnpm 10.28.0 requis ; version détectée $pnpmText." }
$envFile = Join-Path $OpenRoot '.env.local'
if (-not (Test-Path $envFile)) { throw '.env.local absent. Exécute d’abord Install-OpenMAIC-Hybrid-Windows.ps1.' }
$envContent = Get-Content $envFile -Raw
$pkg = Get-Content (Join-Path $OpenRoot 'package.json') -Raw | ConvertFrom-Json
if ($envContent -notmatch ('(?m)^SOCRA_OPENMAIC_TARGET_VERSION=' + [regex]::Escape([string]$pkg.version) + '$')) { throw 'Le marqueur de version OpenMAIC ne correspond pas à package.json. Relance l’installation OpenMAIC avant le build.' }
$dbMatch = [regex]::Match($envContent, '(?m)^DATABASE_URL=(?<url>postgres(?:ql)?://[^\r\n]+)')
if (-not $dbMatch.Success) { throw 'DATABASE_URL absent. Exécute Prepare-OpenMAIC-Postgres-Windows.ps1.' }
try { $dbUri = [Uri]$dbMatch.Groups['url'].Value } catch { throw 'DATABASE_URL invalide dans .env.local.' }
$dbHost = $dbUri.Host
$dbPort = if ($dbUri.Port -gt 0) { $dbUri.Port } else { 5432 }
$pg = Test-NetConnection $dbHost -Port $dbPort -WarningAction SilentlyContinue
if (-not $pg.TcpTestSucceeded) { throw "PostgreSQL ne répond pas sur ${dbHost}:$dbPort (DATABASE_URL)." }
if (-not (Test-Path (Join-Path $OpenRoot 'node_modules'))) { throw 'Dépendances pnpm absentes. Exécute Install-OpenMAIC-Hybrid-Windows.ps1.' }
Push-Location $OpenRoot
try {
    Write-Host 'Compilation OpenMAIC : build des packages workspace puis Next.js...' -ForegroundColor Cyan
    & pnpm build
    if ($LASTEXITCODE -ne 0) { throw 'pnpm build a échoué. Consulte les erreurs TypeScript/Next.js affichées.' }
    if (-not (Test-Path '.next\BUILD_ID')) { throw 'Build terminé sans .next\BUILD_ID ; compilation incomplète.' }
    Write-Host 'Build OpenMAIC réussi (.next\BUILD_ID présent).' -ForegroundColor Green
    if ($RunTests) {
        Write-Host 'Exécution de la suite unitaire OpenMAIC...' -ForegroundColor Cyan
        & pnpm test
        if ($LASTEXITCODE -ne 0) { throw 'La suite de tests OpenMAIC a échoué.' }
        Write-Host 'Tests OpenMAIC réussis.' -ForegroundColor Green
    }
} finally { Pop-Location }
