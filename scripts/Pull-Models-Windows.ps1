[CmdletBinding()]
param(
    [string]$ChatModel = 'qwen3:8b',
    [string]$EmbeddingModel = 'nomic-embed-text',
    [switch]$Docker
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if ($Docker) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker CLI introuvable.' }
    docker compose --profile models run --rm ollama-init
    if ($LASTEXITCODE -ne 0) { throw 'Le téléchargement des modèles dans le conteneur Ollama a échoué.' }
    Write-Host 'Modèles téléchargés dans le volume Docker Ollama.' -ForegroundColor Green
    exit 0
}

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollama) {
    throw 'Ollama CLI introuvable. Installe Ollama pour Windows depuis https://ollama.com/download/windows, rouvre PowerShell puis relance ce script.'
}

function Test-Ollama([string]$Uri) {
    try { Invoke-RestMethod -Uri $Uri -TimeoutSec 3 | Out-Null; return $true }
    catch { return $false }
}

if (-not (Test-Ollama 'http://127.0.0.1:11434/api/tags')) {
    Write-Host 'Démarrage du serveur Ollama local...' -ForegroundColor Cyan
    $existing = Get-Process -Name 'ollama' -ErrorAction SilentlyContinue
    if (-not $existing) {
        Start-Process -FilePath $ollama.Source -ArgumentList 'serve' -WindowStyle Hidden
    }
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 2
        if (Test-Ollama 'http://127.0.0.1:11434/api/tags') { $ready = $true; break }
    }
    if (-not $ready) { throw 'Ollama ne répond pas sur 127.0.0.1:11434. Vérifie le service Windows et le pare-feu.' }
}

Write-Host "Téléchargement du modèle conversationnel $ChatModel..." -ForegroundColor Cyan
& $ollama.Source pull $ChatModel
if ($LASTEXITCODE -ne 0) { throw "Le téléchargement de $ChatModel a échoué. Vérifie Internet/DNS et l'espace disque." }

Write-Host "Téléchargement du modèle d'embeddings $EmbeddingModel..." -ForegroundColor Cyan
& $ollama.Source pull $EmbeddingModel
if ($LASTEXITCODE -ne 0) { throw "Le téléchargement de $EmbeddingModel a échoué. Vérifie Internet/DNS et l'espace disque." }

$tags = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 10
$names = @($tags.models | ForEach-Object { [string]$_.name })
if ($names -notcontains $ChatModel -and $names -notcontains "$ChatModel`:latest") { throw "Modèle conversationnel absent après téléchargement : $ChatModel" }
if ($names -notcontains $EmbeddingModel -and $names -notcontains "$EmbeddingModel`:latest") { throw "Modèle d'embeddings absent après téléchargement : $EmbeddingModel" }

Write-Host 'Les deux modèles sont installés dans le stockage local Ollama.' -ForegroundColor Green
Write-Host 'Aucun modèle cloud ni clé API n’est utilisé.' -ForegroundColor Green
