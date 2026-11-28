# IA locale et résolution DNS — guide de diagnostic

## Ce qui est local et ce qui nécessite Internet

| Action | Internet requis ? |
|---|---:|
| SOCRA API + SQLite après installation | Non |
| Frontend Vite après installation des paquets npm | Non |
| Inference Qwen3 via Ollama après téléchargement du modèle | Non |
| Embeddings Nomic via Ollama après téléchargement du modèle | Non |
| Clone Git du dépôt OpenMAIC | Oui, sauf si le code source a déjà été copié dans `vendor/OpenMAIC` |
| Installation initiale des paquets npm/pnpm/Python | Oui, sauf cache ou wheelhouse complet |
| `ollama pull qwen3:8b` et `ollama pull nomic-embed-text` | Oui, sauf import préalable des modèles |
| Noms `socra.test` et `openmaic.socra.test` | Non : résolution locale via le fichier Windows `hosts` |

## Diagnostic

```powershell
./scripts/Diagnose-SOCRA-DNS-Windows.ps1
```

Le script distingue trois causes : absence de passerelle réseau, serveur DNS inaccessible et connexion HTTPS bloquée. Modifier les DNS ne rétablit pas une connexion Internet absente.

Pour appliquer explicitement les DNS Cloudflare (PowerShell administrateur) :

```powershell
./scripts/Diagnose-SOCRA-DNS-Windows.ps1 -SetPublicDns
```

Cette option ne doit pas être utilisée sur un réseau d'entreprise ou un VPN qui impose ses DNS.

## Modèles Ollama

Le serveur est lié au loopback `127.0.0.1:11434`, pas à toutes les interfaces. Les modèles sont téléchargés une fois avec `scripts/Pull-Models-Windows.ps1`. Vérifie ensuite l'inférence et les dimensions d'embedding avec `scripts/Test-SOCRA-Hybrid-Windows.ps1`. Le test fait une vraie requête chat et une vraie requête embedding. Il ne remplace pas un parcours pédagogique complet, mais il valide le protocole et les modèles locaux configurés.

## OpenMAIC

Le profil Windows copie `openmaic.windows.yml` dans le dépôt cloné et configure :

- Un seul fournisseur LLM `local`, adossé à Ollama.
- Le modèle local est déclaré pour le chat, la salle de classe, le plan et le contenu des cours et l’agent ; la recherche de cours est coupée (`course.research: null`) ; les slots sont limités à ceux attestés par la documentation officielle v1.5.0.
- `allowUserKeys: false` et `lock: all` pour empêcher le remplacement par un fournisseur utilisateur.
- `image`, `video`, `tts`, `webSearch` et `webFetch` désactivés dans ce profil local.
- `ALLOW_LOCAL_NETWORKS=true` pour autoriser l'endpoint Ollama loopback dans la validation réseau d'OpenMAIC.
- PostgreSQL 16+ dans une base dédiée `openmaic`.

Les identifiants et secrets sont écrits dans `vendor/OpenMAIC/.env.local` et ne doivent pas être ajoutés au ZIP ni partagés. Le code `ACCESS_CODE` initial est affiché une seule fois lors de sa création. `COOKIE_SECURE=0` n’est employé que pour le test HTTP sur loopback ; ne pas exposer ce profil sans TLS. Le SSO SOCRA/OpenMAIC n'est pas inclus : les comptes restent séparés à ce stade.


## Préparer une installation sans Internet

Le mode hors ligne n'inclut pas les dépendances tierces ou les poids IA dans le ZIP. Prépare les caches sur un PC Windows connecté de même architecture/versions, puis transfère-les par disque USB :

1. Source OpenMAIC : télécharge `https://github.com/THU-MAIC/OpenMAIC/archive/refs/tags/v1.5.0.zip` et copie le ZIP à côté du projet.
2. Python : depuis la racine SOCRA, exécute `python -m pip download -r backend/requirements-dev.txt -d vendor/wheels`. Le script d'installation utilise ensuite `--find-links vendor/wheels`.
3. Frontend SOCRA : exécute `npm install` dans `frontend/`, puis transfère le dossier `frontend/node_modules` complet. Avec `-Offline`, l'installateur le conserve et lance le build sans tenter un accès npm.
4. OpenMAIC : sur le PC connecté, installe la version `v1.5.0` et exécute `pnpm install` avec pnpm `10.28.0`. Transfère le dossier `vendor/OpenMAIC` avec son `node_modules` et la totalité du store pnpm (chemin obtenu par `pnpm store path`). Sur le PC isolé, configure pnpm pour utiliser ce store, puis exécute le build. Ne transfère jamais `.env.local` contenant des secrets ; régénère les secrets localement.
5. Ollama : sur un Windows connecté, installe Ollama et exécute `ollama pull qwen3:8b` et `ollama pull nomic-embed-text`. Arrête Ollama et transfère son dossier de modèles `%USERPROFILE%\.ollama\models` vers le même emplacement sous le compte Windows cible (ou configure `OLLAMA_MODELS` avant le démarrage).
6. PostgreSQL : transfère l'installateur PostgreSQL 16+ et installe le serveur localement avant `Prepare-OpenMAIC-Postgres-Windows.ps1`.

Le script `Install-SOCRA-Hybrid-Windows.ps1 -Offline` utilise les wheels/caches et saute `npm install` si `node_modules` complet existe. `Install-OpenMAIC-Hybrid-Windows.ps1 -SourceZip ... -Offline` évite GitHub, mais le store pnpm 10.28.0 doit déjà contenir toutes les dépendances. L'inférence IA est locale après transfert des modèles.
