[CmdletBinding()]
param([string]$RepoPath = (Join-Path $HOME 'OpenMAIC'), [switch]$Production)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path (Join-Path $RepoPath 'package.json'))) { throw "Dépôt OpenMAIC introuvable dans $RepoPath. Exécutez Install-OpenMAIC-Windows.ps1 d'abord." }
if (-not (Test-Path (Join-Path $RepoPath '.env.local'))) { throw 'Fichier .env.local absent.' }
if (-not (Test-Path (Join-Path $RepoPath 'openmaic.yml'))) { throw 'Fichier openmaic.yml absent.' }
$envText = Get-Content (Join-Path $RepoPath '.env.local') -Raw
if ($envText -notmatch '(?m)^\s*DATABASE_URL\s*=\s*\S+') { throw 'DATABASE_URL manque dans .env.local. OpenMAIC exige PostgreSQL.' }
if ($envText -match '(?m)^\s*DATABASE_URL\s*=\s*postgres://openmaic:(MOT_DE_PASSE|CHANGE_ME)') { throw 'Remplacez le mot de passe fictif dans DATABASE_URL par le mot de passe PostgreSQL réel.' }
$pg = Test-NetConnection -ComputerName '127.0.0.1' -Port 5432 -WarningAction SilentlyContinue
if (-not $pg.TcpTestSucceeded) { throw 'PostgreSQL ne répond pas sur 127.0.0.1:5432. Démarrez le service PostgreSQL Windows.' }
Push-Location $RepoPath
try {
    if ($Production) {
        Write-Host 'Construction de production...' -ForegroundColor Cyan
        & pnpm build
        if ($LASTEXITCODE -ne 0) { throw 'pnpm build a échoué.' }
        & pnpm start
    } else {
        Write-Host 'Démarrage du serveur de développement...' -ForegroundColor Cyan
        & pnpm dev
    }
    if ($LASTEXITCODE -ne 0) { throw 'Le processus OpenMAIC s’est arrêté avec une erreur.' }
} finally { Pop-Location }
