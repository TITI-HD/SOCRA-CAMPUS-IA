[CmdletBinding()]
param(
    [string]$InstallPath = (Join-Path $HOME 'OpenMAIC'),
    [string]$Ref = 'v1.4.2',
    [switch]$SkipDependencyInstall
)

$ErrorActionPreference = 'Stop'
$KitRoot = Split-Path -Parent $PSScriptRoot

function Get-CommandVersion([string]$Command, [string[]]$Arguments) {
    $cmd = Get-Command $Command -ErrorAction SilentlyContinue
    if (-not $cmd) { return $null }
    $value = (& $Command @Arguments 2>&1 | Select-Object -First 1).ToString().Trim()
    return $value
}

Write-Host '=== Installation locale OpenMAIC pour Windows (sans Docker) ===' -ForegroundColor Cyan
Write-Host "Version visée : $Ref"

$nodeText = Get-CommandVersion 'node' @('--version')
if (-not $nodeText) { throw 'Node.js est absent. Installez Node.js >= 22.19.0 puis relancez ce script.' }
$nodeVersion = [version]($nodeText.TrimStart('v'))
if ($nodeVersion -lt [version]'22.19.0') {
    throw "Node.js $nodeText est trop ancien. OpenMAIC demande >= 22.19.0. Installez une version plus récente."
}
Write-Host "Node.js : $nodeText OK" -ForegroundColor Green

$gitText = Get-CommandVersion 'git' @('--version')
if (-not $gitText) { throw 'Git est absent. Installez Git for Windows puis relancez ce script.' }
Write-Host "Git : $gitText OK" -ForegroundColor Green

$pnpmText = Get-CommandVersion 'pnpm' @('--version')
if ($pnpmText -ne '10.28.0') {
    Write-Host 'Installation de pnpm 10.28.0 via npm...' -ForegroundColor Yellow
    & npm install --global pnpm@10.28.0
    if ($LASTEXITCODE -ne 0) { throw 'Échec de l’installation de pnpm. Vérifiez la connexion npm puis réessayez.' }
    $pnpmText = Get-CommandVersion 'pnpm' @('--version')
}
if ($pnpmText -ne '10.28.0') { throw "Version pnpm attendue 10.28.0 ; trouvée : $pnpmText. Fermez puis rouvrez PowerShell et relancez." }
Write-Host "pnpm : $pnpmText OK" -ForegroundColor Green

$pgTest = Test-NetConnection -ComputerName '127.0.0.1' -Port 5432 -WarningAction SilentlyContinue
if (-not $pgTest.TcpTestSucceeded) {
    Write-Warning 'Aucun PostgreSQL ne répond sur 127.0.0.1:5432. Installez/démarrez PostgreSQL 16+ et créez la base openmaic avant le premier démarrage.'
} else {
    Write-Host 'PostgreSQL répond sur 127.0.0.1:5432.' -ForegroundColor Green
}

$parent = Split-Path -Parent $InstallPath
if ($parent -and -not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
if (-not (Test-Path (Join-Path $InstallPath '.git'))) {
    if (Test-Path $InstallPath) {
        $items = Get-ChildItem -Force $InstallPath
        if ($items.Count -gt 0) { throw "Le dossier $InstallPath existe et n'est pas un dépôt Git. Choisissez un autre -InstallPath." }
    } else {
        New-Item -ItemType Directory -Path $InstallPath -Force | Out-Null
    }
    Write-Host "Récupération du dépôt officiel ($Ref)..." -ForegroundColor Cyan
    & git clone --branch $Ref --depth 1 https://github.com/THU-MAIC/OpenMAIC.git $InstallPath
    if ($LASTEXITCODE -ne 0) { throw 'Échec du clonage GitHub. Vérifiez Internet, DNS et accès à github.com.' }
} else {
    Write-Host "Dépôt déjà présent : $InstallPath" -ForegroundColor Yellow
}

Push-Location $InstallPath
try {
    $envExample = Join-Path $InstallPath '.env.example'
    $yamlExample = Join-Path $InstallPath 'openmaic.example.yml'
    if (-not (Test-Path $envExample)) { throw 'Le dépôt ne contient pas .env.example ; vérifiez le tag téléchargé.' }
    if (-not (Test-Path $yamlExample)) { throw 'Le dépôt ne contient pas openmaic.example.yml ; vérifiez le tag téléchargé.' }
    if (-not (Test-Path '.env.local')) {
        Copy-Item '.env.example' '.env.local'
        Write-Host 'Créé .env.local à partir de .env.example.'
    } else { Write-Host '.env.local existe déjà : conservé.' }

    # Ajoute des emplacements de configuration uniquement s'ils manquent.
    $localEnv = Get-Content '.env.local' -Raw
    if ($localEnv -notmatch '(?m)^\s*DATABASE_URL\s*=') {
        Add-Content '.env.local' "`r`nDATABASE_URL=postgres://openmaic:CHANGE_ME@127.0.0.1:5432/openmaic"
        Write-Host 'Ajout du modèle DATABASE_URL dans .env.local ; remplacez CHANGE_ME.'
    }
    $localEnv = Get-Content '.env.local' -Raw
    if ($localEnv -notmatch '(?m)^\s*OPENAI_API_KEY\s*=') {
        Add-Content '.env.local' "`r`nOPENAI_API_KEY="
        Write-Host 'Ajout du champ OPENAI_API_KEY vide dans .env.local.'
    }

    if (-not (Test-Path 'openmaic.yml')) {
        $kitConfig = Join-Path $KitRoot 'config\openmaic.yml'
        if (Test-Path $kitConfig) {
            Copy-Item $kitConfig 'openmaic.yml'
            Write-Host 'Créé openmaic.yml à partir du modèle minimal de ce kit.'
        } else {
            Copy-Item 'openmaic.example.yml' 'openmaic.yml'
            Write-Host 'Créé openmaic.yml à partir de openmaic.example.yml.'
        }
    } else { Write-Host 'openmaic.yml existe déjà : conservé.' }

    if (-not $SkipDependencyInstall) {
        Write-Host 'Installation des dépendances pnpm (connexion Internet requise)...' -ForegroundColor Cyan
        & pnpm install --frozen-lockfile
        if ($LASTEXITCODE -ne 0) { throw 'pnpm install a échoué. Consultez le message ci-dessus ; vérifiez notamment l’accès au registre npm.' }
    }
} finally {
    Pop-Location
}

Write-Host ''
Write-Host 'Préparation terminée. Il reste à :' -ForegroundColor Green
Write-Host "1. Créer le rôle et la base avec database/create-openmaic.sql (voir la documentation du paquet)."
Write-Host "2. Renseigner DATABASE_URL et OPENAI_API_KEY dans $InstallPath\.env.local."
Write-Host "3. Vérifier openmaic.yml : le fournisseur/modèle doit correspondre à votre clé."
Write-Host "4. Lancer scripts/Start-OpenMAIC-Windows.ps1 avec -RepoPath `"$InstallPath`"."
