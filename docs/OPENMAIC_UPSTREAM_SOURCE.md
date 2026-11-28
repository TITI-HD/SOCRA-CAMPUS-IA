# Source upstream OpenMAIC — référence contrôlée

La connexion GitHub a permis de lire les fichiers du dépôt public upstream et de vérifier le commit. L’arbre officiel contient 5 181 entrées, dont 4 501 blobs totalisant environ 136,7 Mo non compressés ; la release ne publie aucun asset binaire. L’archive source complète n’a pas pu être téléchargée dans l’espace de compilation local, donc le moteur OpenMAIC complet n’est toujours pas embarqué dans ce ZIP SOCRA.

## Référence exacte

- Dépôt : https://github.com/THU-MAIC/OpenMAIC
- Dernière release stable vérifiée au 28 novembre 2026 : `v1.5.0`, publiée le 24 novembre 2026
- Commit du tag : `98a57ebedc3e311e669de17366adb1c20129b7cc`
- Version `package.json` : `1.5.0`
- Licence indiquée par `package.json` : MIT
- Node.js minimum : `>=22.19.0`
- Gestionnaire imposé par `package.json` : `pnpm@10.28.0`
- Archive ZIP officielle : https://github.com/THU-MAIC/OpenMAIC/archive/refs/tags/v1.5.0.zip
- Release notes : https://github.com/THU-MAIC/OpenMAIC/releases/tag/v1.5.0

Le script `Install-OpenMAIC-Hybrid-Windows.ps1` vérifie `name=openmaic`, la version attendue, `pnpm-lock.yaml`, `.env.example`, `openmaic.example.yml`, `packages/` et `app/` avant d'installer les dépendances ou de compiler.

## Fichiers upstream consultés

- `package.json` : scripts `postinstall`, `build:packages`, `build`, `start`, prérequis Node et pnpm.
- `openmaic.example.yml` : structure de `providers`, `slots`, `lock` et `allowUserKeys` ; exemple officiel OpenAI-compatible vers Ollama.
- `.env.example` : `DATABASE_URL` requis, `OLLAMA_BASE_URL`, `ALLOW_LOCAL_NETWORKS`, `COOKIE_SECURE`, `OWNER_SINGLE_USER`, `PERSISTENCE_SHARED_OWNER_ID` et `ACCESS_CODE`.
- `packages/docs/content/docs/configuration.mdx` : slots, dont `classroom`, `course.content`, `course.outline`, `agent`, `asr`, `document`, `image`, `tts`, `video`, `webFetch` et `webSearch` ; fournisseurs sans clé pour endpoints locaux.
- `packages/docs/content/docs/supported-models.mdx` : presets de chat dont `ollama` et `openai-compatible`.
- `next.config.ts` : configuration Next.js de la release.
- Documentation Ollama : https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx et https://github.com/ollama/ollama/blob/main/docs/capabilities/tool-calling.mdx ; le protocole OpenAI-compatible documente `tools` sur `/v1/chat/completions`, que le profil OpenMAIC utilise pour l’agent.

## Profil SOCRA fourni

Le profil `openmaic.windows.yml` configure un fournisseur OpenAI-compatible local via `${OLLAMA_BASE_URL}` et le modèle `qwen3:8b`. Il affecte le chat, la salle de classe, le plan et le contenu des cours, et l'agent. Il désactive explicitement la recherche de cours, les capacités web (`webSearch`, `webFetch`), extraction documentaire distante, ASR, image, TTS et vidéo, interdit les clés utilisateur et verrouille les slots avec `lock: all`.

Le profil `openmaic.yml` pour Compose utilise l'alias réseau Docker `http://ollama:11434/v1`.

## Persistance et propriétaire d'équipe

`DATABASE_URL` doit pointer vers PostgreSQL 16+. Le profil natif met `OWNER_SINGLE_USER=false`, configure `PERSISTENCE_SHARED_OWNER_ID=socra-sigec-team` et génère un `ACCESS_CODE` si celui-ci est absent : les navigateurs autorisés partagent alors une bibliothèque unique, sans attribution par apprenant. `ACCESS_CODE` est un code d'accès commun, pas une authentification. Ce mode correspond au profil Compose SOCRA, mais ne remplace pas un SSO ou des comptes nominatifs. L'accès aux ports reste limité à `127.0.0.1` par les scripts de démarrage.

`COOKIE_SECURE=0` est configuré uniquement pour l'accès local HTTP sur loopback ; il ne doit pas être repris tel quel sur une adresse réseau publique sans TLS.

## Migration 1.4.x vers 1.5.0

Les release notes 1.5.0 indiquent une migration de sessions agent à sens unique : arrêter toutes les instances 1.4.x avant migration ; pour revenir en arrière, restaurer la base sauvegardée. La procédure SOCRA standard crée une base neuve et le script `Prepare-OpenMAIC-Postgres-Windows.ps1` refuse de réutiliser un rôle ou une base existants. L'option `-DatabaseUrl` pour une base personnalisée exige désormais `-AllowExistingDatabaseUpgrade` et un avertissement explicite ; tout `DATABASE_URL` actif préexistant est bloqué par défaut. Ne pas migrer de données existantes sans sauvegarde PostgreSQL complète.

La nouvelle interface Workbench de v1.5.0 est contrôlée par `NEXT_PUBLIC_WORKBENCH_ENABLED` et reste désactivée par défaut upstream ; elle peut être activée avant compilation si elle est souhaitée.

## Limite de la livraison

La connexion GitHub a servi à vérifier l'identité du dépôt, le tag, le commit et les fichiers de configuration. L’arbre GitHub contrôlé contient 5 181 entrées, dont 4 501 blobs totalisant environ 136,7 Mo de contenu non compressé ; la release v1.5.0 n’a aucun asset binaire attaché. La lecture des fichiers GitHub ne remet pas l’archive source binaire complète. Pour une compilation réelle, l'archive ZIP officielle ci-dessus doit être téléchargée sur le PC Windows (ou un poste connecté), puis importée avec `-SourceZip`. L'installation pnpm et le build nécessitent encore un cache complet ou l'accès à `registry.npmjs.org`.
