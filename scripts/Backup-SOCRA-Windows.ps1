param(
    [string]$DatabaseName = "socra",
    [string]$OutputDirectory = ".\backups"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "Docker CLI introuvable. Démarre Docker Desktop puis réessaie."
    }
    New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $file = Join-Path $OutputDirectory "$DatabaseName-$stamp.sql"
    $envFile = Join-Path $root ".env"
    $dbUser = "socra"
    if (Test-Path $envFile) {
        $line = Get-Content $envFile | Where-Object { $_ -match '^POSTGRES_USER=' } | Select-Object -First 1
        if ($line) { $dbUser = $line.Substring('POSTGRES_USER='.Length).Trim() }
    }

    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = "docker"
    $psi.Arguments = "compose exec -T db sh -lc `"pg_dump -U '$dbUser' '$DatabaseName' --no-owner --no-acl`""
    $psi.WorkingDirectory = $root
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $process = [System.Diagnostics.Process]::new()
    $process.StartInfo = $psi
    if (-not $process.Start()) { throw "Impossible de démarrer pg_dump." }
    $stderrTask = $process.StandardError.ReadToEndAsync()
    $stream = [System.IO.File]::Create((Join-Path $root $file))
    try { $process.StandardOutput.BaseStream.CopyTo($stream) } finally { $stream.Dispose() }
    $process.WaitForExit()
    $stderr = $stderrTask.GetAwaiter().GetResult()
    if ($process.ExitCode -ne 0) {
        Remove-Item -Force (Join-Path $root $file) -ErrorAction SilentlyContinue
        throw "pg_dump a échoué (code $($process.ExitCode)) : $stderr"
    }
    $length = (Get-Item (Join-Path $root $file)).Length
    if ($length -lt 100) { throw "La sauvegarde semble vide ou incomplète : $file" }
    Write-Host "Sauvegarde créée : $file ($length octets)" -ForegroundColor Green
}
finally { Pop-Location }
