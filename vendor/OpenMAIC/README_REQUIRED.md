# Code source OpenMAIC requis

Ce dossier est un emplacement réservé : **le moteur OpenMAIC n'est pas inclus** dans les archives sources reçues.

Le script de livraison cible la release officielle v1.5.0. Sur Windows avec Internet/DNS fonctionnel :

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\Install-OpenMAIC-Hybrid-Windows.ps1
.\scripts\Prepare-OpenMAIC-Postgres-Windows.ps1
.\scripts\Build-OpenMAIC-Hybrid-Windows.ps1
```

En cas de DNS GitHub indisponible, télécharge sur une machine connectée l'archive officielle `https://github.com/THU-MAIC/OpenMAIC/archive/refs/tags/v1.5.0.zip`, transfère-la, puis lance `Install-OpenMAIC-Hybrid-Windows.ps1 -SourceZip .\OpenMAIC-v1.5.0.zip`. Le mode `-Offline` exige que le cache pnpm 10.28.0 contienne toutes les dépendances.

Le script contrôle `package.json` (`openmaic@1.5.0`) et les fichiers clés avant installation. Pour une base existante 1.4.x, lis le changelog et sauvegarde PostgreSQL avant toute migration vers 1.5.0 ; elle peut être irréversible pour les sessions agent.
