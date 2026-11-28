[CmdletBinding()]
param([switch]$StartOpenMAIC, [switch]$Development)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Environnement Python absent. Exécute Install-SOCRA-Hybrid-Windows.ps1.' }
if (-not (Test-Path (Join-Path $Root 'frontend\node_modules\react\package.json')) -or -not (Test-Path (Join-Path $Root 'frontend\node_modules\vite\bin\vite.js'))) { throw 'Dépendances frontend absentes ou incomplètes. Exécute scripts\Build-SOCRA-Frontend-Windows.ps1.' }
if (-not $Development -and -not (Test-Path (Join-Path $Root 'frontend\dist\index.html'))) { throw 'Build SOCRA absent. Exécute scripts\Build-SOCRA-Frontend-Windows.ps1.' }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'npm introuvable. Réinstalle Node.js puis rouvre PowerShell.' }

$openRoot = Join-Path $Root 'vendor\OpenMAIC'
if ($StartOpenMAIC) {
    if (-not (Test-Path (Join-Path $openRoot 'package.json'))) { throw 'Code OpenMAIC absent. Exécute Install-OpenMAIC-Hybrid-Windows.ps1.' }
    if (-not (Test-Path (Join-Path $openRoot 'node_modules'))) { throw 'Dépendances OpenMAIC absentes. Exécute Install-OpenMAIC-Hybrid-Windows.ps1.' }
    if (-not $Development -and -not (Test-Path (Join-Path $openRoot '.next\BUILD_ID'))) { throw 'Build OpenMAIC absent. Exécute scripts\Build-OpenMAIC-Hybrid-Windows.ps1.' }
    $openEnv = Join-Path $openRoot '.env.local'
    if (-not (Test-Path $openEnv)) { throw '.env.local OpenMAIC absent. Exécute l’installation OpenMAIC.' }
    $openEnvText = Get-Content $openEnv -Raw
    if ($openEnvText -notmatch '(?m)^ACCESS_CODE=[A-Za-z0-9._-]{1,128}$') { throw 'ACCESS_CODE absent ou invalide dans OpenMAIC\.env.local.' }
    if ($openEnvText -notmatch '(?m)^OWNER_SINGLE_USER=false$' -or $openEnvText -notmatch '(?m)^PERSISTENCE_SHARED_OWNER_ID=[A-Za-z0-9._-]{1,128}$') { throw 'Propriétaire d’équipe OpenMAIC absent ou contradictoire. Relance Prepare-OpenMAIC-Postgres-Windows.ps1.' }
    $openPkg = Get-Content (Join-Path $openRoot 'package.json') -Raw | ConvertFrom-Json
    if ($openEnvText -notmatch ('(?m)^SOCRA_OPENMAIC_TARGET_VERSION=' + [regex]::Escape([string]$openPkg.version) + '$')) { throw 'Version cible OpenMAIC de .env.local différente de package.json. Relance Install-OpenMAIC-Hybrid-Windows.ps1.' }
    $dbMatch = [regex]::Match($openEnvText, '(?m)^DATABASE_URL=(?<url>postgres(?:ql)?://[^\r\n]+)')
    if (-not $dbMatch.Success) { throw 'DATABASE_URL absent ou invalide dans OpenMAIC\.env.local. Lance scripts\Prepare-OpenMAIC-Postgres-Windows.ps1.' }
    try { $dbUri = [Uri]$dbMatch.Groups['url'].Value } catch { throw 'DATABASE_URL OpenMAIC invalide.' }
    $dbHost = $dbUri.Host
    $dbPort = if ($dbUri.Port -gt 0) { $dbUri.Port } else { 5432 }
    $pg = Test-NetConnection $dbHost -Port $dbPort -WarningAction SilentlyContinue
    if (-not $pg.TcpTestSucceeded) { throw "PostgreSQL ne répond pas sur ${dbHost}:$dbPort ; OpenMAIC a besoin de PostgreSQL 16+." }
}

New-Item -ItemType Directory -Force -Path (Join-Path $Root 'logs'), (Join-Path $Root 'run'), (Join-Path $Root 'data') | Out-Null
$env:PYTHONPATH = Join-Path $Root 'backend'

function Start-Logged([string]$Name, [string]$FilePath, [string[]]$Arguments, [string]$WorkingDirectory) {
    $pidFile = Join-Path $Root "run\$Name.pid"
    if (Test-Path $pidFile) {
        $oldId = 0
        [void][int]::TryParse((Get-Content $pidFile -Raw).Trim(), [ref]$oldId)
        if ($oldId -gt 0 -and (Get-Process -Id $oldId -ErrorAction SilentlyContinue)) {
            Write-Host "$Name déjà démarré (PID $oldId)."
            return
        }
        Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
    }
    $outLog = Join-Path $Root "logs\$Name.out.log"
    $errLog = Join-Path $Root "logs\$Name.err.log"
    $proc = Start-Process -FilePath $FilePath -ArgumentList $Arguments -WorkingDirectory $WorkingDirectory -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    Set-Content -Path $pidFile -Value $proc.Id
    Write-Host "$Name lancé (PID $($proc.Id))." -ForegroundColor Green
}

# Ollama doit rester lié au loopback ; ne pas l'exposer sur le réseau local.
$ollamaReady = $false
try {
    $tags = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2
    $ollamaReady = $true
    Write-Host 'Ollama répond déjà.' -ForegroundColor Green
} catch {
    $ollama = Get-Command ollama -ErrorAction SilentlyContinue
    if ($ollama) {
        Start-Logged 'ollama' $ollama.Source @('serve') $Root
        for ($i = 0; $i -lt 20; $i++) {
            Start-Sleep -Seconds 2
            try { $tags = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; $ollamaReady = $true; break } catch {}
        }
    } else {
        Write-Warning 'Ollama absent : SOCRA démarre, mais les fonctions IA resteront indisponibles.'
    }
}
if ($ollamaReady) {
    $modelNames = @($tags.models | ForEach-Object { [string]$_.name })
    foreach ($model in @('qwen3:8b','nomic-embed-text')) {
        if ($modelNames -notcontains $model -and $modelNames -notcontains "$model`:latest") {
            Write-Warning "Modèle $model absent. Lance scripts\Pull-Models-Windows.ps1."
        }
    }
}

Start-Logged 'backend' $python @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000') $Root
Start-Logged 'worker' $python @('-m','app.workers.document_worker') $Root
$comspec = $env:ComSpec
if ($Development) {
    Start-Logged 'frontend' $comspec @('/c','npm run dev -- --host 127.0.0.1 --port 5173 --strictPort') (Join-Path $Root 'frontend')
} else {
    Start-Logged 'frontend' $comspec @('/c','npm run preview -- --host 127.0.0.1 --port 5173 --strictPort') (Join-Path $Root 'frontend')
}

if ($StartOpenMAIC) {
    if ($Development) { Start-Logged 'openmaic' $comspec @('/c','pnpm dev -- --hostname 127.0.0.1 --port 3000') $openRoot }
    else { Start-Logged 'openmaic' $comspec @('/c','pnpm start -- --hostname 127.0.0.1 --port 3000') $openRoot }
}

Start-Sleep -Seconds 3
Write-Host ''
Write-Host 'SOCRA : http://127.0.0.1:5173 (ou http://socra.test:5173 après configuration hosts)' -ForegroundColor Cyan
Write-Host 'API : http://127.0.0.1:8000/docs ; santé : http://127.0.0.1:8000/health'
if ($StartOpenMAIC) { Write-Host 'OpenMAIC : http://127.0.0.1:3000 (ou http://openmaic.socra.test:3000 après configuration hosts)' }
if ($Development) { Write-Host 'Mode développement activé : rechargement à chaud.' -ForegroundColor Yellow } else { Write-Host 'Mode build : frontend/dist et OpenMAIC/.next sont servis.' -ForegroundColor Green }
Write-Host 'Journaux : .\logs\ ; arrêt : scripts\Stop-SOCRA-Hybrid-Windows.ps1'
Write-Host 'Après démarrage, exécute scripts\Test-SOCRA-Hybrid-Windows.ps1 pour tester les vraies générations Ollama.'
