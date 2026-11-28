[CmdletBinding()]
param([switch]$PullModels)
$ErrorActionPreference = 'Stop'
Write-Host '=== Installation Ollama natif Windows ===' -ForegroundColor Cyan
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollama) {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw 'winget est absent. Installe Ollama depuis https://ollama.com/download/windows, puis rouvre PowerShell.'
    }
    Write-Host 'Installation Ollama via Windows Package Manager...' -ForegroundColor Cyan
    & winget install --id Ollama.Ollama --exact --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) { throw 'winget n’a pas installé Ollama. Vérifie le DNS, Microsoft Store Source et les droits Windows.' }
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
    $ollama = Get-Command ollama -ErrorAction SilentlyContinue
}
if (-not $ollama) {
    $candidatePaths = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'),
        (Join-Path $env:ProgramFiles 'Ollama\ollama.exe')
    ) | Where-Object { $_ -and (Test-Path $_) }
    if ($candidatePaths.Count -gt 0) { $ollamaPath = $candidatePaths[0] } else {
        throw 'Ollama semble installé mais ollama.exe est introuvable. Ferme et rouvre PowerShell, puis vérifie Get-Command ollama.'
    }
} else { $ollamaPath = $ollama.Source }
Write-Host "Ollama : $ollamaPath" -ForegroundColor Green
try { Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 2 | Out-Null }
catch {
    $running = Get-Process -Name ollama -ErrorAction SilentlyContinue
    if (-not $running) { Start-Process -FilePath $ollamaPath -ArgumentList 'serve' -WindowStyle Hidden }
    $ready = $false
    for ($i=0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 2
        try { Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 2 | Out-Null; $ready = $true; break } catch {}
    }
    if (-not $ready) { throw 'Ollama est installé mais son API ne répond pas sur 127.0.0.1:11434.' }
}
$version = Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 5
Write-Host "Serveur Ollama opérationnel (version $($version.version))." -ForegroundColor Green
if ($PullModels) { & (Join-Path $PSScriptRoot 'Pull-Models-Windows.ps1') }
else { Write-Host 'Étape suivante : scripts\Pull-Models-Windows.ps1 (qwen3:8b et nomic-embed-text).' -ForegroundColor Yellow }
