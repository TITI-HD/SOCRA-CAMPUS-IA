param([switch]$SkipFrontendBuild)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Require-Command([string]$Name, [string]$Hint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) { throw "$Name est introuvable. $Hint" }
}

Require-Command 'py' 'Installe Python 3.12 depuis https://www.python.org/downloads/windows/.'
Require-Command 'node' 'Installe Node.js 22 LTS depuis https://nodejs.org/.'
Require-Command 'npm' 'npm est fourni avec Node.js.'

$PythonVersion = & py -3.12 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 est requis.' }
$NodeMajor = [int]((& node -p "process.versions.node.split('.')[0]").Trim())
if ($NodeMajor -lt 22) { throw "Node.js 22 ou supérieur est requis (version détectée : $NodeMajor)." }

if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env'; Write-Host '.env créé. Vérifie ses secrets avant le lancement.' -ForegroundColor Yellow }

$Backend = Join-Path $Root 'backend'
$VenvPython = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPython)) {
    & py -3.12 -m venv (Join-Path $Backend '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Création de backend\.venv impossible.' }
}
Push-Location $Backend
try {
    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw 'Mise à jour de pip impossible.' }
    & $VenvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Installation des dépendances backend impossible.' }
} finally { Pop-Location }

if (-not $SkipFrontendBuild) {
    Push-Location (Join-Path $Root 'frontend')
    try {
        & npm install
        if ($LASTEXITCODE -ne 0) { throw 'Installation des dépendances frontend impossible.' }
        & npm run build
        if ($LASTEXITCODE -ne 0) { throw 'Le build React/TypeScript a échoué.' }
    } finally { Pop-Location }
}

Write-Host ''
Write-Host 'Environnement développeur préparé.' -ForegroundColor Green
Write-Host 'Backend : backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload' -ForegroundColor Cyan
Write-Host 'Frontend : dans frontend, npm run dev' -ForegroundColor Cyan
Write-Host 'Docker : docker compose up -d --build' -ForegroundColor Cyan
