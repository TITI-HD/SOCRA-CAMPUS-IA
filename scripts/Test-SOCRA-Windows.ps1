$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "Docker CLI introuvable. Installe et démarre Docker Desktop."
    }

    Write-Host "[1/5] Vérification de la configuration Docker Compose..." -ForegroundColor Cyan
    docker compose config --quiet
    if ($LASTEXITCODE -ne 0) { throw "La configuration Compose est invalide. Vérifie le fichier .env." }

    Write-Host "[2/5] Vérification de l'état des conteneurs..." -ForegroundColor Cyan
    docker compose ps

    Write-Host "[3/5] Vérification de la base et des extensions..." -ForegroundColor Cyan
    $health = Invoke-RestMethod "http://127.0.0.1:8000/health" -TimeoutSec 10
    if (-not $health.database) { throw "La base de données ne répond pas à /health." }
    if (-not $health.pgvector) { throw "pgvector n'est pas actif sur PostgreSQL. Vérifie l'image pgvector/pgvector:pg17." }

    Write-Host "[4/5] Vérification des services IA et OCR..." -ForegroundColor Cyan
    if (-not $health.ollama) {
        Write-Warning "Ollama ou l'un des deux modèles requis n'est pas prêt. Lance docker compose exec ollama ollama list."
    } else {
        Write-Host "Ollama et les modèles requis : OK" -ForegroundColor Green
    }
    if (-not $health.ocr) {
        Write-Warning "OCR non prêt. Vérifie pypdfium2, pytesseract, Tesseract et les langues fra+eng."
    } else {
        Write-Host "OCR : OK" -ForegroundColor Green
    }

    Write-Host "[5/5] Vérification de l'interface web..." -ForegroundColor Cyan
    $front = Invoke-WebRequest "http://127.0.0.1:8080" -TimeoutSec 10
    if ($front.StatusCode -ne 200 -or $front.Content -notmatch "SOCRA") {
        throw "L'interface web ne renvoie pas la page SOCRA attendue."
    }

    Write-Host "Contrôle terminé. Base, pgvector et interface web sont accessibles." -ForegroundColor Green
    Write-Host "Attention : ce contrôle ne remplace pas un vrai parcours utilisateur ni un test de réunion BigBlueButton."
    Write-Host ("Ollama prêt : {0} | OCR prêt : {1} | BBB configuré : {2}" -f $health.ollama, $health.ocr, $health.bbb_configured)
}
finally {
    Pop-Location
}
