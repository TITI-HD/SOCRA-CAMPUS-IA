    $ErrorActionPreference = 'Stop'
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Ouvre PowerShell en tant qu’administrateur pour modifier le fichier hosts.'
    }
    $hostsPath = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
    $content = Get-Content $hostsPath -Raw
    $entries = @(
        @{ Name = 'socra.test'; Line = '127.0.0.1 socra.test' },
        @{ Name = 'openmaic.socra.test'; Line = '127.0.0.1 openmaic.socra.test' }
    )
    foreach ($entry in $entries) {
        if ($content -notmatch "(?im)^\s*127\.0\.0\.1\s+.*\b$([regex]::Escape($entry.Name))\b") {
            Add-Content -Path $hostsPath -Value $entry.Line -Encoding ascii
            Write-Host "Ajouté : $($entry.Line)" -ForegroundColor Green
        } else { Write-Host "$($entry.Name) existe déjà." }
    }
    Clear-DnsClientCache
    foreach ($entry in $entries) {
        $resolved = [System.Net.Dns]::GetHostAddresses($entry.Name) | ForEach-Object { $_.IPAddressToString }
        if ($resolved -notcontains '127.0.0.1') { throw "Résolution locale incorrecte pour $($entry.Name) : $($resolved -join ', ')" }
        Write-Host "$($entry.Name) -> $($resolved -join ', ') : OK" -ForegroundColor Green
    }
    Write-Host 'Ces noms sont locaux à ce PC ; aucun enregistrement DNS public n’a été créé.' -ForegroundColor Yellow
