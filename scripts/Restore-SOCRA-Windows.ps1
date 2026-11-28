param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,
    [string]$DatabaseName = "socra"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $path = (Resolve-Path $BackupFile).Path
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "Docker CLI introuvable. Démarre Docker Desktop puis réessaie."
    }
    Write-Warning "La restauration injecte le contenu SQL dans la base cible. Fais une sauvegarde de sécurité avant de continuer."
    $confirm = Read-Host "Tape RESTAURER pour continuer"
    if ($confirm -cne "RESTAURER") { throw "Restauration annulée." }

    $dbUser = "socra"
    $envFile = Join-Path $root ".env"
    if (Test-Path $envFile) {
        $line = Get-Content $envFile | Where-Object { $_ -match '^POSTGRES_USER=' } | Select-Object -First 1
        if ($line) { $dbUser = $line.Substring('POSTGRES_USER='.Length).Trim() }
    }
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = "docker"
    $psi.Arguments = "compose exec -T db sh -lc `"psql -v ON_ERROR_STOP=1 -U '$dbUser' -d '$DatabaseName'`""
    $psi.WorkingDirectory = $root
    $psi.UseShellExecute = $false
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $process = [System.Diagnostics.Process]::new()
    $process.StartInfo = $psi
    if (-not $process.Start()) { throw "Impossible de démarrer psql." }
    $stdoutTask = $process.StandardOutput.ReadToEndAsync()
    $stderrTask = $process.StandardError.ReadToEndAsync()
    $input = [System.IO.File]::OpenRead($path)
    try { $input.CopyTo($process.StandardInput.BaseStream) } finally { $input.Dispose(); $process.StandardInput.Close() }
    $process.WaitForExit()
    $stdout = $stdoutTask.GetAwaiter().GetResult()
    $stderr = $stderrTask.GetAwaiter().GetResult()
    if ($process.ExitCode -ne 0) { throw "Restauration psql échouée : $stderr" }
    Write-Host "Restauration terminée dans la base $DatabaseName." -ForegroundColor Green
}
finally { Pop-Location }
