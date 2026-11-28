    $ErrorActionPreference = 'Continue'
    $Root = Split-Path -Parent $PSScriptRoot
    $runDir = Join-Path $Root 'run'
    if (-not (Test-Path $runDir)) { Write-Host 'Aucun PID local enregistré.'; exit 0 }
    Get-ChildItem $runDir -Filter '*.pid' | ForEach-Object {
        $id = 0
        [void][int]::TryParse((Get-Content $_.FullName -Raw).Trim(), [ref]$id)
        if ($id -gt 0 -and (Get-Process -Id $id -ErrorAction SilentlyContinue)) {
            & taskkill.exe /PID $id /T /F | Out-Null
            Write-Host "Arrêt demandé : $($_.BaseName) (PID $id)."
        }
        Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue
    }
