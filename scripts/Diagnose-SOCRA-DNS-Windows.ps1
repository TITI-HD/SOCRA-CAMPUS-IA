[CmdletBinding()]
param(
    [switch]$SetPublicDns,
    [string[]]$DnsServers = @('1.1.1.1', '1.0.0.1')
)
$ErrorActionPreference = 'Continue'

function Write-Check([string]$Label, [bool]$Ok, [string]$Detail) {
    $prefix = if ($Ok) { '[OK]' } else { '[ÉCHEC]' }
    $color = if ($Ok) { 'Green' } else { 'Red' }
    Write-Host "$prefix $Label — $Detail" -ForegroundColor $color
}

Write-Host '=== Diagnostic DNS / réseau SOCRA ===' -ForegroundColor Cyan
Write-Host 'Le DNS des noms .test est local (fichier hosts) ; GitHub et npm exigent une connexion Internet.' -ForegroundColor Yellow

$adapters = @(Get-NetIPConfiguration | Where-Object { $_.NetAdapter.Status -eq 'Up' -and $_.IPv4DefaultGateway })
if ($adapters.Count -eq 0) {
    Write-Check 'Route IPv4 active' $false 'Aucune interface active avec passerelle IPv4. Vérifie Wi-Fi/Ethernet.'
} else {
    foreach ($adapter in $adapters) {
        $dns = @(Get-DnsClientServerAddress -InterfaceIndex $adapter.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | ForEach-Object { $_.ServerAddresses })
        Write-Host ("Interface : {0} | Passerelle : {1} | DNS : {2}" -f $adapter.InterfaceAlias, (($adapter.IPv4DefaultGateway.NextHop) -join ','), ($dns -join ', '))
    }
}

foreach ($hostName in @('github.com','registry.npmjs.org','pypi.org')) {
    try {
        $answer = @(Resolve-DnsName -Name $hostName -Type A -DnsOnly -ErrorAction Stop | Where-Object { $_.IPAddress } | ForEach-Object { $_.IPAddress })
        Write-Check "Résolution $hostName" ($answer.Count -gt 0) ($answer -join ', ')
    } catch {
        Write-Check "Résolution $hostName" $false $_.Exception.Message
    }
}

foreach ($server in $DnsServers) {
    try {
        $answer = @(Resolve-DnsName -Name 'github.com' -Type A -Server $server -DnsOnly -ErrorAction Stop | Where-Object { $_.IPAddress } | ForEach-Object { $_.IPAddress })
        Write-Check "DNS direct $server" ($answer.Count -gt 0) ($answer -join ', ')
    } catch {
        Write-Check "DNS direct $server" $false $_.Exception.Message
    }
}

foreach ($endpoint in @(@{Host='github.com';Port=443},@{Host='registry.npmjs.org';Port=443},@{Host='pypi.org';Port=443})) {
    $ok = $false
    $detail = 'Connexion TCP impossible'
    try {
        $test = Test-NetConnection -ComputerName $endpoint.Host -Port $endpoint.Port -WarningAction SilentlyContinue
        $ok = [bool]$test.TcpTestSucceeded
        $detail = "TCP $($endpoint.Port) : $ok"
    } catch { $detail = $_.Exception.Message }
    Write-Check "Accès $($endpoint.Host)" $ok $detail
}

if ($SetPublicDns) {
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Relance PowerShell en administrateur pour modifier les DNS.'
    }
    if ($adapters.Count -eq 0) { throw 'Aucune interface réseau active : impossible de modifier les DNS.' }
    Write-Warning "Cette action remplace les DNS des interfaces actives par : $($DnsServers -join ', '). Ne l'utilise pas sur un réseau d'entreprise/VPN qui impose ses propres DNS."
    foreach ($adapter in $adapters) {
        Set-DnsClientServerAddress -InterfaceIndex $adapter.InterfaceIndex -ServerAddresses $DnsServers
        Write-Host "DNS modifié pour $($adapter.InterfaceAlias)." -ForegroundColor Yellow
    }
    Clear-DnsClientCache
    Write-Host 'Relance ensuite ce diagnostic sans -SetPublicDns.' -ForegroundColor Cyan
}

Write-Host '=== Fin du diagnostic ===' -ForegroundColor Cyan
