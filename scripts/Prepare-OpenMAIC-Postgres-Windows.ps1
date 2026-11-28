[CmdletBinding()]
param(
    [string]$PostgresHost = '127.0.0.1',
    [int]$PostgresPort = 5432,
    [string]$PostgresAdminUser = 'postgres'
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$OpenRoot = Join-Path $Root 'vendor\OpenMAIC'
if (-not (Test-Path (Join-Path $OpenRoot 'package.json'))) { throw 'Clone d’abord OpenMAIC avec Install-OpenMAIC-Hybrid-Windows.ps1.' }
foreach ($cmd in @('psql','createdb')) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "$cmd introuvable. Installe PostgreSQL 16+ et ajoute son dossier bin au PATH." }
}
$tcp = Test-NetConnection -ComputerName $PostgresHost -Port $PostgresPort -WarningAction SilentlyContinue
if (-not $tcp.TcpTestSucceeded) { throw "PostgreSQL ne répond pas sur ${PostgresHost}:$PostgresPort. Démarre le service Windows PostgreSQL." }

$psqlVersion = (& psql --version 2>&1 | Out-String)
if ($psqlVersion -notmatch 'PostgreSQL\)\s+(\d+)') { throw "Version PostgreSQL illisible : $psqlVersion" }
if ([int]$Matches[1] -lt 16) { throw "PostgreSQL 16+ requis ; version détectée : $psqlVersion" }

$secure = Read-Host "Mot de passe du compte PostgreSQL administrateur '$PostgresAdminUser'" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $adminPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
$env:PGPASSWORD = $adminPassword

function New-Secret([int]$Bytes = 36) {
    $b = New-Object byte[] $Bytes
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($b) } finally { $rng.Dispose() }
    return [Convert]::ToBase64String($b).TrimEnd('=').Replace('+','A').Replace('/','B')
}
function Remove-EnvLine([string]$Path, [string]$Name) {
    if (-not (Test-Path $Path)) { return }
    $text = Get-Content $Path -Raw
    $pattern = '(?m)^[ \t]*' + [regex]::Escape($Name) + '=[^\r\n]*(?:\r?\n|$)'
    $text = [regex]::Replace($text, $pattern, '')
    $utf8 = New-Object System.Text.UTF8Encoding -ArgumentList $false
    [IO.File]::WriteAllText($Path, $text, $utf8)
}

try {
    $role = (& psql -h $PostgresHost -p $PostgresPort -U $PostgresAdminUser -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='openmaic';" 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) { throw "Connexion PostgreSQL refusée : $role" }
    $db = (& psql -h $PostgresHost -p $PostgresPort -U $PostgresAdminUser -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='openmaic';" 2>&1 | Out-String).Trim()
    if ($role -eq '1' -or $db -eq '1') {
        throw 'Le rôle ou la base openmaic existe déjà. Pour protéger les données, le script ne les modifie pas. Fournis plutôt le DATABASE_URL existant dans .env.local.'
    }

    $dbPassword = New-Secret 36
    & psql -h $PostgresHost -p $PostgresPort -U $PostgresAdminUser -d postgres -v ON_ERROR_STOP=1 -c "CREATE ROLE openmaic LOGIN PASSWORD '$dbPassword';"
    if ($LASTEXITCODE -ne 0) { throw 'Création du rôle PostgreSQL impossible.' }
    & createdb -h $PostgresHost -p $PostgresPort -U $PostgresAdminUser -O openmaic -E UTF8 openmaic
    if ($LASTEXITCODE -ne 0) { throw 'Création de la base OpenMAIC impossible. Le rôle openmaic a été créé ; vérifie PostgreSQL avant de relancer.' }

    $envFile = Join-Path $OpenRoot '.env.local'
    if (-not (Test-Path $envFile)) {
        $example = Join-Path $OpenRoot '.env.example'
        if (Test-Path $example) { Copy-Item $example $envFile } else { New-Item -ItemType File -Path $envFile | Out-Null }
    }
    $content = Get-Content $envFile -Raw
    $openPackage = Get-Content (Join-Path $OpenRoot 'package.json') -Raw | ConvertFrom-Json
    $values = [ordered]@{
        SOCRA_OPENMAIC_TARGET_VERSION = [string]$openPackage.version
        DATABASE_URL = "postgres://openmaic:$dbPassword@${PostgresHost}:$PostgresPort/openmaic"
        OLLAMA_BASE_URL = 'http://127.0.0.1:11434/v1'
        OPENMAIC_CONFIG = 'openmaic.yml'
        ALLOW_LOCAL_NETWORKS = 'true'
        COOKIE_SECURE = '0'
        OWNER_SINGLE_USER = 'false'
    }
    if ($content -notmatch '(?m)^PERSISTENCE_SHARED_OWNER_ID=.+') { $values.PERSISTENCE_SHARED_OWNER_ID = 'socra-sigec-team' }
    if ($content -notmatch '(?m)^OPENMAIC_SECRET_KEY=.+') { $values.OPENMAIC_SECRET_KEY = New-Secret 48 }
    $generatedAccessCode = $null
    if ($content -notmatch '(?m)^ACCESS_CODE=.+') { $generatedAccessCode = New-Secret 18; $values.ACCESS_CODE = $generatedAccessCode }
    foreach ($entry in $values.GetEnumerator()) {
        $line = [regex]::Escape($entry.Key) + '=.*'
        if ($content -match "(?m)^$line$") {
            $content = [regex]::Replace($content, "(?m)^$line$", ($entry.Key + '=' + $entry.Value))
        } else {
            $content = $content.TrimEnd() + "`r`n" + $entry.Key + '=' + $entry.Value + "`r`n"
        }
    }
    $utf8 = New-Object System.Text.UTF8Encoding -ArgumentList $false
    [IO.File]::WriteAllText($envFile, $content, $utf8)
    Remove-EnvLine $envFile 'OWNER_SINGLE_USER_ID'
    Write-Host 'Base PostgreSQL OpenMAIC créée et .env.local renseigné.' -ForegroundColor Green
    Write-Host "DATABASE_URL : postgres://openmaic:(masqué)@${PostgresHost}:$PostgresPort/openmaic"
    Write-Warning 'Le mot de passe PostgreSQL et les secrets sont conservés uniquement dans vendor\OpenMAIC\.env.local. Ne partage pas ce fichier.'
    Write-Warning 'PERSISTENCE_SHARED_OWNER_ID=socra-sigec-team : les visiteurs ayant ACCESS_CODE partagent la même bibliothèque ; ce mode ne fournit pas de comptes ou d’historique nominatif par apprenant.'
    if ($generatedAccessCode) { Write-Host "Code d'accès OpenMAIC initial (à conserver) : $generatedAccessCode" -ForegroundColor Yellow }
} finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    $adminPassword = $null
    $secure.Dispose()
}
