[CmdletBinding()]
param(
    [string]$InstallPath = (Join-Path (Split-Path -Parent $PSScriptRoot) 'vendor\OpenMAIC'),
    [string]$Ref = 'v1.5.0',
    [string]$DatabaseUrl,
    [switch]$AllowExistingDatabaseUpgrade,
    [string]$SourceZip,
    [switch]$SkipDependencyInstall,
    [switch]$Offline
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot

function New-Secret([int]$Bytes = 36) {
    $buffer = New-Object byte[] $Bytes
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($buffer) } finally { $rng.Dispose() }
    return [Convert]::ToBase64String($buffer).TrimEnd('=').Replace('+','A').Replace('/','B')
}
function Set-EnvValue([string]$Path, [string]$Name, [string]$Value) {
    $content = if (Test-Path $Path) { Get-Content $Path -Raw } else { '' }
    $pattern = '(?m)^[ \t]*' + [regex]::Escape($Name) + '=.*$'
    $line = $Name + '=' + $Value
    if ($content -match $pattern) { $content = [regex]::Replace($content, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{ param($m) $line }) }
    else { $content = $content.TrimEnd() + "`r`n" + $line + "`r`n" }
    $utf8 = New-Object System.Text.UTF8Encoding -ArgumentList $false
    [IO.File]::WriteAllText($Path, $content, $utf8)
}
function Get-Version([string]$Command, [string[]]$Arguments) {
    if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) { return $null }
    $output = & $Command @Arguments 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $output) { return $null }
    return ($output | Select-Object -First 1).ToString().Trim()
}
function Remove-EnvLine([string]$Path, [string]$Name) {
    if (-not (Test-Path $Path)) { return }
    $content = Get-Content $Path -Raw
    $pattern = '(?m)^[ \t]*' + [regex]::Escape($Name) + '=[^\r\n]*(?:\r?\n|$)'
    $content = [regex]::Replace($content, $pattern, '')
    $utf8 = New-Object System.Text.UTF8Encoding -ArgumentList $false
    [IO.File]::WriteAllText($Path, $content, $utf8)
}

Write-Host "=== Préparation OpenMAIC $Ref / Ollama local ===" -ForegroundColor Cyan
if (-not $SkipDependencyInstall) {
    $nodeText = Get-Version 'node' @('--version')
    if (-not $nodeText) { throw 'Node.js absent. Installe Node.js >= 22.19.0 puis rouvre PowerShell.' }
    if ([version]$nodeText.TrimStart('v') -lt [version]'22.19.0') { throw "Node.js $nodeText trop ancien. OpenMAIC exige Node.js >= 22.19.0." }
}
if (-not $SourceZip -and -not $Offline -and -not (Test-Path (Join-Path $InstallPath 'package.json')) -and -not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git for Windows est requis pour cloner OpenMAIC. Pour importer une archive locale, utilise -SourceZip.' }

if (-not (Test-Path (Join-Path $InstallPath 'package.json'))) {
    $useSourceZip = -not [string]::IsNullOrWhiteSpace($SourceZip)
    if (-not $useSourceZip -and $Offline) {
        throw "Mode hors ligne : le code OpenMAIC n'est pas présent dans $InstallPath. Télécharge sur une machine connectée l'archive officielle https://github.com/THU-MAIC/OpenMAIC/archive/refs/tags/$Ref.zip, copie-la sur ce PC et relance avec -SourceZip <chemin> -Offline."
    }

    $tempSource = $null
    if ($useSourceZip) {
        $resolvedZip = Resolve-Path -LiteralPath $SourceZip -ErrorAction SilentlyContinue
        if (-not $resolvedZip) { throw "Archive source OpenMAIC introuvable : $SourceZip" }
        $tempSource = Join-Path ([IO.Path]::GetTempPath()) ('SOCRA_OpenMAIC_' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Force -Path $tempSource | Out-Null
        try {
            Expand-Archive -LiteralPath $resolvedZip.Path -DestinationPath $tempSource -Force
            $sourceRoots = @(Get-ChildItem -LiteralPath $tempSource -Directory -Force | Where-Object { Test-Path (Join-Path $_.FullName 'package.json') })
            if ($sourceRoots.Count -ne 1) { throw 'Archive invalide : un seul dossier racine avec package.json est attendu.' }
            $sourceRoot = $sourceRoots[0].FullName
            foreach ($required in @('package.json','pnpm-lock.yaml','.env.example','packages')) {
                if (-not (Test-Path (Join-Path $sourceRoot $required))) { throw "Archive source incomplète : élément requis absent : $required" }
            }

            if (Test-Path $InstallPath) {
                $existing = @(Get-ChildItem -Force $InstallPath -ErrorAction SilentlyContinue)
                $onlyKnownPlaceholder = ($existing.Count -eq 1 -and $existing[0].Name -eq 'README_REQUIRED.md' -and -not $existing[0].PSIsContainer)
                if ($onlyKnownPlaceholder) {
                    $placeholderText = Get-Content $existing[0].FullName -Raw -ErrorAction SilentlyContinue
                    if ($placeholderText -notmatch 'Code source OpenMAIC requis') { throw "Le fichier $($existing[0].FullName) n'est pas le placeholder attendu ; aucune suppression effectuée." }
                    Remove-Item $existing[0].FullName -Force
                } elseif ($existing.Count -gt 0) {
                    throw "Le dossier $InstallPath contient déjà des fichiers ; aucune suppression effectuée. Déplace-le ou choisis -InstallPath vers un dossier vide."
                }
            }
            New-Item -ItemType Directory -Force -Path $InstallPath | Out-Null
            Get-ChildItem -LiteralPath $sourceRoot -Force | Copy-Item -Destination $InstallPath -Recurse -Force
            Write-Host "Source OpenMAIC importée depuis l'archive locale : $resolvedZip" -ForegroundColor Green
        } finally {
            if ($tempSource -and (Test-Path $tempSource)) { Remove-Item $tempSource -Recurse -Force -ErrorAction SilentlyContinue }
        }
    } else {
        try { Resolve-DnsName github.com -Type A -DnsOnly -ErrorAction Stop | Out-Null }
        catch { throw "DNS GitHub indisponible. Lance scripts\Diagnose-SOCRA-DNS-Windows.ps1. Autre voie : télécharge https://github.com/THU-MAIC/OpenMAIC/archive/refs/tags/$Ref.zip sur une machine connectée puis relance avec -SourceZip. " }
        if (Test-Path $InstallPath) {
            $existing = @(Get-ChildItem -Force $InstallPath -ErrorAction SilentlyContinue)
            $onlyKnownPlaceholder = ($existing.Count -eq 1 -and $existing[0].Name -eq 'README_REQUIRED.md' -and $existing[0].PSIsContainer -eq $false)
            if ($onlyKnownPlaceholder) {
                $placeholderText = Get-Content $existing[0].FullName -Raw -ErrorAction SilentlyContinue
                if ($placeholderText -notmatch 'Code source OpenMAIC requis') { throw "Le fichier $($existing[0].FullName) n'est pas le placeholder attendu ; aucune suppression effectuée." }
                Remove-Item $existing[0].FullName -Force
                Remove-Item $InstallPath -Force
            } elseif ($existing.Count -gt 0) {
                throw "Le dossier $InstallPath n'est pas vide et ne contient pas package.json. Son contenu est conservé ; déplace-le manuellement avant de cloner."
            } else {
                Remove-Item $InstallPath -Force
            }
        }
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $InstallPath) | Out-Null
        & git clone --depth 1 --branch $Ref https://github.com/THU-MAIC/OpenMAIC.git $InstallPath
        if ($LASTEXITCODE -ne 0) { throw "Clonage OpenMAIC $Ref impossible. Vérifie DNS, proxy et accès HTTPS à github.com." }
    }
}
$packagePath = Join-Path $InstallPath 'package.json'
if (-not (Test-Path $packagePath)) { throw 'package.json absent : le dossier ne contient pas le dépôt OpenMAIC complet.' }
$package = Get-Content $packagePath -Raw | ConvertFrom-Json
$expectedVersion = $Ref.TrimStart('v')
if ($package.name -ne 'openmaic' -or $package.version -ne $expectedVersion) {
    throw "Source OpenMAIC incorrecte : package=$($package.name), version=$($package.version), attendu=openmaic@$expectedVersion. Aucun build lancé."
}
foreach ($requiredPath in @('pnpm-lock.yaml','.env.example','openmaic.example.yml','packages','app')) {
    if (-not (Test-Path (Join-Path $InstallPath $requiredPath))) { throw "Dépôt OpenMAIC incomplet : $requiredPath est absent." }
}
if (Get-Command git -ErrorAction SilentlyContinue) {
    Push-Location $InstallPath
    try {
        $tag = (& git describe --tags --exact-match HEAD 2>$null | Select-Object -First 1)
        if ($tag -and $tag.Trim() -ne $Ref) { throw "Version Git détectée $tag ; version demandée $Ref. Ne mélange pas deux versions." }
    } finally { Pop-Location }
}

if (-not $SkipDependencyInstall) {
    $pnpmCommand = Get-Command pnpm -ErrorAction SilentlyContinue
    $pnpmText = if ($pnpmCommand) { Get-Version 'pnpm' @('--version') } else { $null }
    if ($pnpmText -ne '10.28.0') {
        if ($Offline) { throw 'pnpm 10.28.0 absent et mode hors ligne actif. Préinstalle pnpm 10.28.0 sur cette machine.' }
        if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'npm introuvable. Réinstalle Node.js LTS puis rouvre PowerShell.' }
        Write-Host 'Installation de pnpm 10.28.0...' -ForegroundColor Cyan
        & npm install --global pnpm@10.28.0
        if ($LASTEXITCODE -ne 0) { throw 'Installation de pnpm échouée. Vérifie le DNS de registry.npmjs.org.' }
        $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
        $pnpmCommand = Get-Command pnpm -ErrorAction SilentlyContinue
        $pnpmText = if ($pnpmCommand) { Get-Version 'pnpm' @('--version') } else { $null }
    }
    if ($pnpmText -ne '10.28.0') { throw "pnpm 10.28.0 requis ; version détectée : $pnpmText." }
}

$example = Join-Path $InstallPath '.env.example'
if (-not (Test-Path $example)) { throw 'Le dépôt officiel ne contient pas .env.example.' }
$localEnv = Join-Path $InstallPath '.env.local'
if (-not (Test-Path $localEnv)) { Copy-Item $example $localEnv }
if ($DatabaseUrl -and -not $AllowExistingDatabaseUpgrade) {
    throw "DATABASE_URL personnalisé non appliqué pour OpenMAIC $expectedVersion : utilise une base neuve, ou sauvegarde et arrête toutes les instances de l’ancienne version avant -AllowExistingDatabaseUpgrade."
}
if ($DatabaseUrl) {
    Set-EnvValue $localEnv 'DATABASE_URL' $DatabaseUrl
}
$currentEnv = Get-Content $localEnv -Raw
$existingDbUrl = [regex]::Match($currentEnv, '(?m)^DATABASE_URL=postgres(?:ql)?://[^\r\n]+')
$versionMarker = [regex]::Match($currentEnv, '(?m)^SOCRA_OPENMAIC_TARGET_VERSION=(?<version>[^\r\n]+)$')
$databaseAlreadyMarkedAtTarget = ($versionMarker.Success -and $versionMarker.Groups['version'].Value.Trim() -eq $expectedVersion)
if ($existingDbUrl.Success -and -not $AllowExistingDatabaseUpgrade -and -not $databaseAlreadyMarkedAtTarget) {
    throw "Un DATABASE_URL actif existe déjà sans marqueur de version cible pour OpenMAIC $expectedVersion. La migration depuis une ancienne version peut être non réversible. Arrête les anciennes instances, sauvegarde PostgreSQL, puis relance avec -AllowExistingDatabaseUpgrade."
}
if ($existingDbUrl.Success -and $AllowExistingDatabaseUpgrade) {
    Write-Warning "Migration potentielle d'une base existante vers OpenMAIC $expectedVersion : confirme qu’une sauvegarde PostgreSQL complète a été faite et que toutes les instances de l’ancienne version sont arrêtées."
} elseif (-not $existingDbUrl.Success) {
    Write-Warning 'DATABASE_URL n’est pas encore défini. Installe PostgreSQL 16+, puis lance scripts\Prepare-OpenMAIC-Postgres-Windows.ps1 avant de démarrer OpenMAIC.'
}
Set-EnvValue $localEnv 'SOCRA_OPENMAIC_TARGET_VERSION' $expectedVersion
Set-EnvValue $localEnv 'OLLAMA_BASE_URL' 'http://127.0.0.1:11434/v1'
Set-EnvValue $localEnv 'OPENMAIC_CONFIG' 'openmaic.yml'
Set-EnvValue $localEnv 'ALLOW_LOCAL_NETWORKS' 'true'
Set-EnvValue $localEnv 'COOKIE_SECURE' '0'
Set-EnvValue $localEnv 'OWNER_SINGLE_USER' 'false'
Remove-EnvLine $localEnv 'OWNER_SINGLE_USER_ID'
if ($currentEnv -notmatch '(?m)^PERSISTENCE_SHARED_OWNER_ID=.+') { Set-EnvValue $localEnv 'PERSISTENCE_SHARED_OWNER_ID' 'socra-sigec-team' }
Set-EnvValue $localEnv 'OPENAI_API_KEY' ''
if ($currentEnv -notmatch '(?m)^OPENMAIC_SECRET_KEY=.+') { Set-EnvValue $localEnv 'OPENMAIC_SECRET_KEY' (New-Secret 48) }
$generatedAccessCode = $null
if ($currentEnv -notmatch '(?m)^ACCESS_CODE=.+') {
    $generatedAccessCode = New-Secret 18
    Set-EnvValue $localEnv 'ACCESS_CODE' $generatedAccessCode
}
Copy-Item (Join-Path $Root 'openmaic.windows.yml') (Join-Path $InstallPath 'openmaic.yml') -Force

if (-not $SkipDependencyInstall) {
    Push-Location $InstallPath
    try {
        Write-Host 'Installation des dépendances verrouillées...' -ForegroundColor Cyan
        if ($Offline) { & pnpm install --frozen-lockfile --offline }
        else { & pnpm install --frozen-lockfile }
        if ($LASTEXITCODE -ne 0) { throw 'pnpm install a échoué. En mode hors ligne, le magasin pnpm doit déjà contenir toutes les dépendances.' }
    } finally { Pop-Location }
}

Write-Host "OpenMAIC $Ref présent et configuré." -ForegroundColor Green
Write-Host "Configuration locale OpenMAIC $expectedVersion : Ollama qwen3:8b ; clés cloud vides ; classroom/cours/agent locaux ; webFetch/webSearch/media désactivés ; allowUserKeys=false ; lock=all."
Write-Warning 'PERSISTENCE_SHARED_OWNER_ID=socra-sigec-team : les navigateurs autorisés partagent la même bibliothèque ; ACCESS_CODE est un code d’accès commun, pas une authentification nominative.'
if ($generatedAccessCode) { Write-Host "Code d'accès OpenMAIC initial (à conserver) : $generatedAccessCode" -ForegroundColor Yellow }
Write-Host 'Teste les modèles avec scripts\Pull-Models-Windows.ps1 puis lance Test-SOCRA-Hybrid-Windows.ps1 -RequireOpenMAIC.'
