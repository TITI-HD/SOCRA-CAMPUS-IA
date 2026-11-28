    [CmdletBinding()]
    param(
        [switch]$SkipDependencyInstall,
        [switch]$InstallOpenMAIC,
        [switch]$Offline
    )
    $ErrorActionPreference = 'Stop'
    $Root = Split-Path -Parent $PSScriptRoot
    Set-Location $Root

    function New-RandomSecret([int]$Bytes = 48) {
        $buffer = New-Object byte[] $Bytes
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($buffer) } finally { $rng.Dispose() }
        return [Convert]::ToBase64String($buffer).TrimEnd('=').Replace('+','A').Replace('/','B')
    }
    function Get-Version([string]$Command, [string[]]$Arguments) {
        if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) { return $null }
        $result = & $Command @Arguments 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $result) { return $null }
        return ($result | Select-Object -First 1).ToString().Trim()
    }

    Write-Host '=== Préparation SOCRA hybride (Windows natif + services optionnels) ===' -ForegroundColor Cyan
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCommand) { throw 'Python 3.12 ou 3.13 est requis. Installe Python puis relance.' }
    $pythonVersionText = (& python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')").Trim()
    $pythonVersion = [version]($pythonVersionText + '.0')
    if ($pythonVersion -lt [version]'3.12.0' -or $pythonVersion -ge [version]'3.14.0') {
        throw "Python $pythonVersionText détecté. Cette livraison cible Python 3.12 ou 3.13."
    }
    Write-Host "Python $pythonVersionText : OK" -ForegroundColor Green

    if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Node.js absent. Installe Node.js >= 22.19.0 puis relance.' }
    $nodeText = Get-Version 'node' @('--version')
    if (-not $nodeText) { throw 'Impossible de lire la version Node.js.' }
    $nodeVersion = [version]($nodeText.TrimStart('v'))
    if ($nodeVersion -lt [version]'22.19.0') { throw "Node.js $nodeText est trop ancien. OpenMAIC demande aussi >= 22.19.0." }
    Write-Host "Node.js $nodeText : OK" -ForegroundColor Green

    if (-not (Test-Path '.env')) {
        Copy-Item '.env.windows.example' '.env'
        $content = Get-Content '.env' -Raw
        $adminPassword = 'S0cra-' + (New-RandomSecret 24)
        $content = $content.Replace('GENERATE_ME_JWT_SECRET', (New-RandomSecret 48))
        $content = $content.Replace('GENERATE_ME_ADMIN_PASSWORD', $adminPassword)
        $content = $content.Replace('GENERATE_ME_BBB_SECRET', (New-RandomSecret 48))
        $utf8NoBom = New-Object System.Text.UTF8Encoding -ArgumentList $false
        [System.IO.File]::WriteAllText((Join-Path $Root '.env'), $content, $utf8NoBom)
        Write-Host 'Fichier .env créé avec des secrets aléatoires.' -ForegroundColor Green
        Write-Host 'Compte administrateur : admin@socra.test' -ForegroundColor Yellow
        Write-Host "Mot de passe initial (à conserver) : $adminPassword" -ForegroundColor Yellow
    } else {
        Write-Host '.env existe déjà : ses secrets ne sont pas remplacés.' -ForegroundColor Green
    }

    New-Item -ItemType Directory -Force -Path (Join-Path $Root 'data'), (Join-Path $Root 'logs'), (Join-Path $Root 'run') | Out-Null
    if (-not (Test-Path '.venv\Scripts\python.exe')) {
        & python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Création de .venv échouée.' }
    }

    if (-not $SkipDependencyInstall) {
        Write-Host 'Installation des dépendances Python (Internet ou cache pip nécessaire)...' -ForegroundColor Cyan
        if (-not $Offline) {
            & .\.venv\Scripts\python.exe -m pip install --upgrade pip
            if ($LASTEXITCODE -ne 0) { throw 'Mise à niveau pip échouée.' }
            & .\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
        } else {
            $wheelDir = Join-Path $Root 'vendor\wheels'
            if (Test-Path $wheelDir) {
                & .\.venv\Scripts\python.exe -m pip install --no-index --find-links $wheelDir -r backend\requirements-dev.txt
            } else {
                & .\.venv\Scripts\python.exe -m pip install --no-index -r backend\requirements-dev.txt
            }
        }
        if ($LASTEXITCODE -ne 0) { throw 'Installation des dépendances Python échouée. En mode hors ligne, place les wheels dans vendor\wheels ou préremplis le cache pip.' }

        Write-Host 'Vérification et installation des dépendances frontend npm...' -ForegroundColor Cyan
        Push-Location (Join-Path $Root 'frontend')
        try {
            $frontDepsReady = (Test-Path 'node_modules\react\package.json') -and (Test-Path 'node_modules\vite\bin\vite.js') -and (Test-Path 'node_modules\typescript\bin\tsc')
            if ($Offline -and $frontDepsReady) {
                Write-Host 'Dépendances frontend déjà transférées : npm install ignoré en mode hors ligne.' -ForegroundColor Green
            } else {
                if ($Offline) { & npm install --offline } else { & npm install }
                if ($LASTEXITCODE -ne 0) { throw 'npm install a échoué. En mode hors ligne, transfère frontend\node_modules ou préremplis le cache npm.' }
            }
            Write-Host 'Compilation frontend React/TypeScript/Vite...' -ForegroundColor Cyan
            & npm run build
            if ($LASTEXITCODE -ne 0) { throw 'Build frontend échoué. Corrige les erreurs TypeScript/Vite avant le démarrage.' }
            if (-not (Test-Path 'dist\index.html')) { throw 'Le build frontend ne contient pas dist\index.html.' }
        } finally { Pop-Location }
    } else {
        Write-Warning 'Dépendances ignorées : vérifie que .venv et frontend\node_modules sont déjà complets.'
    }

    if ($InstallOpenMAIC) {
        if ($Offline) { throw 'Pour installer OpenMAIC hors ligne, termine d’abord SOCRA puis exécute Install-OpenMAIC-Hybrid-Windows.ps1 -SourceZip <archive> -Offline.' }
        & (Join-Path $PSScriptRoot 'Install-OpenMAIC-Hybrid-Windows.ps1')
        & (Join-Path $PSScriptRoot 'Prepare-OpenMAIC-Postgres-Windows.ps1')
        & (Join-Path $PSScriptRoot 'Build-OpenMAIC-Hybrid-Windows.ps1')
    }

    Write-Host ''
    Write-Host 'Préparation SOCRA terminée.' -ForegroundColor Green
    Write-Host 'Étape suivante : installer/démarrer Ollama, puis exécuter scripts\Start-SOCRA-Hybrid-Windows.ps1.'
    Write-Host 'Modèles à récupérer une seule fois : ollama pull qwen3:8b ; ollama pull nomic-embed-text.'
    Write-Host 'Lancer scripts\Install-SOCRA-Hosts-Windows.ps1 en PowerShell administrateur pour activer les noms locaux .test.'
