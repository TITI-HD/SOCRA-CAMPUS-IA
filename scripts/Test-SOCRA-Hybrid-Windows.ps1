[CmdletBinding()]
param([switch]$RequireInternet, [switch]$RequireOpenMAIC)
$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$failed = $false
$warnings = 0
$internetWarnings = 0

function Check([string]$Label, [scriptblock]$Action, [switch]$WarningOnly) {
    try {
        $result = & $Action
        Write-Host "[OK] $Label — $result" -ForegroundColor Green
    } catch {
        if ($WarningOnly) {
            $script:warnings++
            if ($Label -like 'DNS externe *') { $script:internetWarnings++ }
            Write-Host "[AVERTISSEMENT] $Label — $($_.Exception.Message)" -ForegroundColor Yellow
        } else {
            $script:failed = $true
            Write-Host "[ÉCHEC] $Label — $($_.Exception.Message)" -ForegroundColor Red
        }
    }
}

Write-Host '=== Recette locale SOCRA hybride ===' -ForegroundColor Cyan
Check 'DNS local socra.test (alias facultatif)' {
    $ips = @([System.Net.Dns]::GetHostAddresses('socra.test') | ForEach-Object { $_.IPAddressToString })
    if ($ips -notcontains '127.0.0.1') { throw "Résultat obtenu : $($ips -join ', ')" }
    '127.0.0.1'
} -WarningOnly
Check 'DNS local openmaic.socra.test (alias facultatif)' {
    $ips = @([System.Net.Dns]::GetHostAddresses('openmaic.socra.test') | ForEach-Object { $_.IPAddressToString })
    if ($ips -notcontains '127.0.0.1') { throw "Résultat obtenu : $($ips -join ', ')" }
    '127.0.0.1'
} -WarningOnly
Check 'API SOCRA' {
    $r = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 8
    if ($r.status -ne 'ok' -or -not $r.database) { throw 'API/base indisponible.' }
    "HTTP 200; database=$($r.database); pgvector=$($r.pgvector); ollama=$($r.ollama)"
}
Check 'Frontend local (Vite/preview)' {
    $r = Invoke-WebRequest 'http://127.0.0.1:5173' -TimeoutSec 8
    if ($r.StatusCode -ne 200 -or $r.Content -notmatch 'SOCRA') { throw 'Réponse inattendue.' }
    'HTTP 200'
}
Check 'Ollama daemon et modèle chat' {
    $tags = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 5
    $names = @($tags.models | ForEach-Object { [string]$_.name })
    if ($names -notcontains 'qwen3:8b' -and $names -notcontains 'qwen3:8b:latest') { throw 'qwen3:8b absent.' }
    'qwen3:8b installé'
}
Check 'Ollama inference réelle' {
    $body = @{ model='qwen3:8b'; messages=@(@{role='user';content='Réponds uniquement par le mot SOCRA.'}); stream=$false; options=@{temperature=0;num_predict=16} } | ConvertTo-Json -Depth 8
    $r = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/chat' -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 180
    if (-not $r.message.content) { throw 'Aucun texte généré.' }
    "Génération reçue : $($r.message.content.Substring(0,[Math]::Min(80,$r.message.content.Length)))"
}
Check 'Ollama tool calling (agent OpenMAIC)' {
    $body = @{
        model = 'qwen3:8b'
        messages = @(@{ role='user'; content='Use the socra_probe function exactly once with code equal to SOCRA. Do not answer directly.' })
        tools = @(@{
            type='function'
            function=@{
                name='socra_probe'
                description='A harmless local capability test for the assistant.'
                parameters=@{
                    type='object'
                    properties=@{ code=@{ type='string'; description='The literal probe code.' } }
                    required=@('code')
                }
            }
        })
        stream = $false
        temperature = 0
        max_tokens = 128
    } | ConvertTo-Json -Depth 12
    $r = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/v1/chat/completions' -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 180
    $calls = @($r.choices[0].message.tool_calls)
    if (-not $r.choices[0].message.tool_calls -or $calls.Count -lt 1) { throw 'Qwen3 n’a pas renvoyé de tool_calls. Vérifie que le modèle chargé accepte le function calling.' }
    if ($calls[0].function.name -ne 'socra_probe') { throw "Outil inattendu : $($calls[0].function.name)." }
    $arguments = [string]$calls[0].function.arguments | ConvertFrom-Json
    if ($arguments.code -ne 'SOCRA') { throw 'Arguments de fonction inattendus ; la sortie Qwen3 ne satisfait pas le contrat de l’agent.' }
    'qwen3:8b a invoqué socra_probe via /v1/chat/completions'
}
Check 'Ollama embeddings réels (768 dimensions)' {
    $body = @{ model='nomic-embed-text'; input=@('test local SOCRA') } | ConvertTo-Json -Depth 5
    $r = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/embed' -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 90
    if (-not $r.embeddings -or $r.embeddings.Count -ne 1) { throw 'Aucun embedding retourné.' }
    $size = $r.embeddings[0].Count
    if ($size -ne 768) { throw "Dimension reçue : $size (attendu : 768)." }
    "Vecteur de $size dimensions"
}

foreach ($hostName in @('github.com','registry.npmjs.org','pypi.org')) {
    Check "DNS externe $hostName" {
        $answer = @(Resolve-DnsName $hostName -Type A -DnsOnly -ErrorAction Stop | Where-Object { $_.IPAddress })
        if (-not $answer.Count) { throw 'Aucun enregistrement A.' }
        ($answer.IPAddress -join ', ')
    } -WarningOnly
}

if ($RequireInternet -and $internetWarnings -gt 0) { $failed = $true }
if ($RequireOpenMAIC) {
    Check 'Code source OpenMAIC présent' {
        $p = Join-Path $Root 'vendor\OpenMAIC\package.json'
        if (-not (Test-Path $p)) { throw 'Le dépôt OpenMAIC n’est pas cloné.' }
        $pkg = Get-Content $p -Raw | ConvertFrom-Json
        "package=$($pkg.name); version=$($pkg.version)"
    }
    Check 'Identité OpenMAIC partagée et protégée' {
        $envPath = Join-Path $Root 'vendor\OpenMAIC\.env.local'
        if (-not (Test-Path $envPath)) { throw '.env.local absent.' }
        $envText = Get-Content $envPath -Raw
        if ($envText -notmatch '(?m)^ACCESS_CODE=[A-Za-z0-9._-]{1,128}$') { throw 'ACCESS_CODE manquant ou invalide.' }
        if ($envText -notmatch '(?m)^OPENMAIC_SECRET_KEY=.{32,}$') { throw 'OPENMAIC_SECRET_KEY absent ou trop court.' }
        if ($envText -notmatch '(?m)^COOKIE_SECURE=0$' -or $envText -notmatch '(?m)^ALLOW_LOCAL_NETWORKS=true$' -or $envText -notmatch '(?m)^OLLAMA_BASE_URL=http://127\.0\.0\.1:11434/v1$' -or $envText -notmatch '(?m)^OPENMAIC_CONFIG=openmaic\.yml$') { throw 'Variables runtime OpenMAIC non conformes au profil loopback/Ollama.' }
        if ($envText -notmatch '(?m)^OWNER_SINGLE_USER=false$') { throw 'OWNER_SINGLE_USER doit rester false pour le propriétaire partagé de SOCRA.' }
        if ($envText -notmatch '(?m)^PERSISTENCE_SHARED_OWNER_ID=[A-Za-z0-9._-]{1,128}$') { throw 'PERSISTENCE_SHARED_OWNER_ID manquant ou invalide.' }
        $pkg = Get-Content (Join-Path $Root 'vendor\OpenMAIC\package.json') -Raw | ConvertFrom-Json
        if ($envText -notmatch ('(?m)^SOCRA_OPENMAIC_TARGET_VERSION=' + [regex]::Escape([string]$pkg.version) + '$')) { throw 'Le marqueur de version de .env.local ne correspond pas à package.json ; relance Install-OpenMAIC-Hybrid-Windows.ps1.' }
        "ACCESS_CODE présent ; bibliothèque d’équipe partagée ; version cible $($pkg.version)"
    }
    Check 'Build OpenMAIC présent' {
        $buildId = Join-Path $Root 'vendor\OpenMAIC\.next\BUILD_ID'
        if (-not (Test-Path $buildId)) { throw 'Build production absent ; exécute scripts\Build-OpenMAIC-Hybrid-Windows.ps1.' }
        (Get-Content $buildId -Raw).Trim()
    }
    Check 'Profil IA OpenMAIC verrouillé local' {
        $configPath = Join-Path $Root 'vendor\OpenMAIC\openmaic.yml'
        if (-not (Test-Path $configPath)) { throw 'openmaic.yml absent.' }
        $cfg = Get-Content $configPath -Raw
        if ($cfg -notmatch '(?m)^\s*lock:\s*all\s*$' -or $cfg -notmatch '(?m)^\s*allowUserKeys:\s*false\s*$' -or $cfg -notmatch 'OLLAMA_BASE_URL' -or $cfg -notmatch '(?m)^\s*classroom:\s*local:qwen3:8b\s*$') { throw 'Profil OpenMAIC non conforme au mode local verrouillé.' }
        foreach ($disabledSlot in @('course.research','webSearch','webFetch','image','tts','video','asr','document')) {
            $pattern = '(?m)^\s*' + [regex]::Escape($disabledSlot) + ':\s*null\s*$'
            if ($cfg -notmatch $pattern) { throw "Le slot distant/localement désactivé '$disabledSlot' n’est pas null dans openmaic.yml." }
        }
        if ($cfg -match '(?im)api\.openai\.com|apiKey:\s*[^\s]+') { throw 'Un fournisseur ou une clé cloud est présent dans openmaic.yml.' }
        'Ollama local ; classe/cours/agent assignés ; aucun fournisseur utilisateur ; lock=all'
    }
    Check 'PostgreSQL OpenMAIC' {
        $envText = Get-Content (Join-Path $Root 'vendor\OpenMAIC\.env.local') -Raw
        $m = [regex]::Match($envText, '(?m)^DATABASE_URL=(?<url>postgres(?:ql)?://[^\r\n]+)')
        if (-not $m.Success) { throw 'DATABASE_URL absent de vendor\OpenMAIC\.env.local.' }
        $u = [Uri]$m.Groups['url'].Value
        $port = if ($u.Port -gt 0) { $u.Port } else { 5432 }
        $c = Test-NetConnection $u.Host -Port $port -WarningAction SilentlyContinue
        if (-not $c.TcpTestSucceeded) { throw "PostgreSQL ne répond pas sur $($u.Host):$port." }
        "TCP $($u.Host):$port"
    }
    Check 'Serveur OpenMAIC' {
        $r = Invoke-WebRequest 'http://127.0.0.1:3000' -TimeoutSec 8
        if ($r.StatusCode -ne 200) { throw "HTTP $($r.StatusCode)" }
        'HTTP 200'
    }
}

if ($failed) {
    Write-Host "Recette échouée. Avertissements DNS externes : $internetWarnings. Voir logs\ et le diagnostic DNS." -ForegroundColor Red
    exit 1
}
Write-Host "Recette terminée. Avertissements DNS externes : $internetWarnings." -ForegroundColor Green
