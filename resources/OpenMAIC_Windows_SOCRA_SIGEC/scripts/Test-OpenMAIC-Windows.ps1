[CmdletBinding()]
param([string]$RepoPath = (Join-Path $HOME 'OpenMAIC'))
$ErrorActionPreference = 'Continue'
$failed = $false
function Check($label, $ok, $detail) {
    if ($ok) { Write-Host "[OK]   $label — $detail" -ForegroundColor Green }
    else { Write-Host "[NON]  $label — $detail" -ForegroundColor Red; $script:failed = $true }
}
$node = (node --version 2>$null)
$nodeOk = $false
if ($node) { try { $nodeOk = ([version]$node.TrimStart('v') -ge [version]'22.19.0') } catch {} }
if (-not $node) { $node = 'introuvable' }; Check 'Node.js' $nodeOk $node
$pnpm = (pnpm --version 2>$null)
if (-not $pnpm) { $pnpm = 'introuvable' }; Check 'pnpm 10.28.0' ($pnpm -eq '10.28.0') $pnpm
Check 'Git' ([bool](Get-Command git -ErrorAction SilentlyContinue)) 'commande git disponible'
$pg = Test-NetConnection -ComputerName '127.0.0.1' -Port 5432 -WarningAction SilentlyContinue
Check 'PostgreSQL TCP 5432' $pg.TcpTestSucceeded 'service local joignable'
Check 'Dépôt OpenMAIC' (Test-Path (Join-Path $RepoPath 'package.json')) $RepoPath
Check 'node_modules' (Test-Path (Join-Path $RepoPath 'node_modules')) 'dépendances installées'
Check '.env.local' (Test-Path (Join-Path $RepoPath '.env.local')) 'configuration environnement présente'
Check 'openmaic.yml' (Test-Path (Join-Path $RepoPath 'openmaic.yml')) 'configuration modèles présente'
if ($failed) { Write-Host 'Au moins un contrôle échoue. Corrigez les points [NON] avant de démarrer.' -ForegroundColor Yellow; exit 1 }
Write-Host 'Contrôles préalables réussis. Cela ne remplace pas un test de génération de cours depuis le navigateur.' -ForegroundColor Green
