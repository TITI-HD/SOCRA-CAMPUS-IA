$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
docker compose up -d
if ($LASTEXITCODE -ne 0) { throw 'Impossible de démarrer SOCRA SIGEC.' }
Write-Host 'SOCRA est démarré : http://localhost:8080' -ForegroundColor Green
