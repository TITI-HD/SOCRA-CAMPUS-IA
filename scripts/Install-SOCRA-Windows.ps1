param(
    [switch]$SkipModelDownload,
    [switch]$SkipSeed
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function New-RandomSecret([int]$Bytes = 32) {
    $buffer = New-Object byte[] $Bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($buffer)
    $rng.Dispose()
    return [Convert]::ToBase64String($buffer).TrimEnd('=').Replace('+','A').Replace('/','B')
}

Write-Host "`n=== Installation SOCRA SIGEC Local ===" -ForegroundColor Cyan
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI introuvable. Installe Docker Desktop, démarre-le, puis relance ce script."
}
docker compose version | Out-Host
if ($LASTEXITCODE -ne 0) { throw "Docker Compose v2 n'est pas disponible." }

if (-not (Test-Path '.env')) {
    Copy-Item '.env.example' '.env'
    $content = Get-Content '.env' -Raw
    $adminPassword = 'S0cra-' + (New-RandomSecret 18)
    $replacements = @{
      'CHANGE_ME_DB_PASSWORD' = New-RandomSecret 32
      'CHANGE_ME_OPENMAIC_PASSWORD' = New-RandomSecret 32
      'CHANGE_ME_LONG_RANDOM_SECRET_AT_LEAST_32_CHARS' = New-RandomSecret 48
      'CHANGE_ME_ADMIN_PASSWORD' = $adminPassword
      'CHANGE_ME_OPENMAIC_SECRET' = New-RandomSecret 48
      'CHANGE_ME_WITH_A_LONG_RANDOM_SECRET' = New-RandomSecret 48
      'CHANGE_ME_ACCESS_CODE' = New-RandomSecret 16
    }
    foreach ($key in $replacements.Keys) { $content = $content.Replace($key, $replacements[$key]) }
    $utf8NoBom = New-Object System.Text.UTF8Encoding -ArgumentList $false
    [System.IO.File]::WriteAllText((Join-Path $Root '.env'), $content, $utf8NoBom)
    Write-Host "Compte administrateur initial : admin@socra.local" -ForegroundColor Yellow
    Write-Host "Mot de passe initial (conserve-le) : $adminPassword" -ForegroundColor Yellow
} else {
    Write-Host ".env existe déjà : les secrets existants sont conservés." -ForegroundColor Green
}

Write-Host "Construction et démarrage des services..." -ForegroundColor Cyan
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw "Échec de docker compose up." }

Write-Host "Attente de l'API..." -ForegroundColor Cyan
$healthy = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $response = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 3
        if ($response.database) { $healthy = $true; break }
    } catch { Start-Sleep -Seconds 3 }
}
if (-not $healthy) { throw "L'API n'est pas prête. Consulte docker compose logs backend db." }

if (-not $SkipModelDownload) {
    Write-Host "Téléchargement initial des modèles configurés dans .env (plusieurs Go possibles)..." -ForegroundColor Cyan
    docker compose --profile models run --rm ollama-init
    if ($LASTEXITCODE -ne 0) { throw "Le téléchargement des modèles Ollama a échoué. Vérifie Internet ou relance avec -SkipModelDownload pour utiliser des modèles déjà présents." }
}

if (-not $SkipSeed) {
    Write-Host "Création du cours pilote SIGEC et du QCM source (15 questions)..." -ForegroundColor Cyan
    docker compose exec -T backend python -m app.seed_demo
    if ($LASTEXITCODE -ne 0) { throw "Le seed SIGEC a échoué. Consulte docker compose logs backend." }
}
Write-Host "`nInstallation terminée." -ForegroundColor Green
Write-Host "Interface : http://localhost:8080"
Write-Host "API / Swagger : http://localhost:8000/docs"
Write-Host "Santé : http://localhost:8000/health"
Write-Host "Pour l'accès depuis d'autres appareils du Wi-Fi, définis BIND_ADDRESS=0.0.0.0 dans .env puis autorise les ports sur le pare-feu. Ne publie pas ces ports sur Internet."
