# Audit de correction — SOCRA hybride / OpenMAIC / IA locale
Date : 28 novembre 2026

## Résultat en bref

Le noyau SOCRA a été lancé dans l'environnement de préparation avec SQLite ; son backend passe maintenant **36/36 tests**. Le profil de configuration OpenMAIC a été corrigé sur la base du fichier officiel du tag `v1.5.0` : les slots de cette version sont configurés explicitement (`llm`, `classroom`, `course.outline`, `course.content`, `agent` (tool calling), `course.research: null`, et capacités désactivées `webSearch`, `webFetch`, `image`, `tts`, `video`, `asr`, `document`), les capacités distantes sont désactivées, les clés utilisateur sont interdites et `lock: all` empêche de sélectionner un autre fournisseur.

**Cette livraison n'est pas encore une fusion exécutée de bout en bout.** Les deux archives sources ne contiennent pas le dépôt OpenMAIC. La connexion GitHub a permis de contrôler le tag v1.5.0, son commit, son package.json, sa configuration et ses prérequis ; l’arbre complet compte 4 501 blobs (environ 136,7 Mo non compressés) et la release ne publie aucun asset binaire. L’archive source complète n’a pas pu être matérialisée dans le ZIP SOCRA. L’environnement de préparation ne peut pas résoudre les DNS externes, et ne dispose ni de `node_modules`, ni d'Ollama, ni de modèles, ni de PostgreSQL, ni de Docker ni de PowerShell Windows. Ces limites empêchent le téléchargement du moteur tiers, le build React complet et les tests d'inférence réels.

## Contrôles réellement exécutés

| Contrôle | Résultat |
|---|---|
| Extraction et inventaire des 2 archives sources | Réussi ; le kit OpenMAIC contient des scripts, configs, prompts et ressources SIGEC, pas le moteur upstream |
| Backend Python | **36 passed** (`PYTHONPATH=backend python -m pytest -q backend/tests`, 5,38 s) |
| Compilation Python | Réussie (`python -m compileall -q backend/app backend/migrations backend/tests`) |
| Contrats client Ollama | 3 tests simulés réussis : inspect/chat sur loopback, embeddings, rejet de mauvaise dimension ; aucun daemon réel |
| Fichiers YAML SOCRA/OpenMAIC/Compose | Chargement PyYAML réussi |
| Profil de slots OpenMAIC v1.5.0 | Assertions réussies contre les slots attestés dans le fichier upstream taggé |
| Transpilation syntaxique TSX avec TypeScript global 5.8.3 | Réussie pour `App.tsx`, `api.ts`, `main.tsx`, `vite.config.ts` |
| Démarrage FastAPI + migrations SQLite + `/health` | Réussi à nouveau : HTTP 200, base SQLite active, `pgvector=false`, `ollama=false` |
| Build complet React/Vite | **Échec ici** : React, React DOM, lucide-react et types React absents ; aucun réseau/cache npm exploitable |
| Archive source OpenMAIC v1.5.0 | Non matérialisée ici : connecteur GitHub a confirmé la release et lu les fichiers texte ; archive binaire complète non téléchargée ; résolution DNS shell toujours absente |
| Inférence Ollama et embeddings réels | Non exécutés : daemon Ollama et poids des modèles absents |
| PostgreSQL 16+ / pgvector | Non exécutés : serveur et outils `psql` absents |
| Scripts PowerShell Windows | Non exécutés : l'environnement de préparation est Linux, sans `pwsh` |

## Corrections apportées dans cette version

1. `Pull-Models-Windows.ps1` utilise Ollama natif par défaut, démarre le service si nécessaire, télécharge `qwen3:8b` et `nomic-embed-text`, puis vérifie leurs tags. L'option `-Docker` conserve le chemin Compose.
2. `Install-OpenMAIC-Hybrid-Windows.ps1` vérifie DNS/Git pour le clonage, exige `openmaic@1.5.0` et le layout complet, accepte aussi `-SourceZip` pour importer une archive officielle locale, conserve le tag explicite v1.5.0, exige Node >=22.19 et pnpm 10.28.0, installe les dépendances verrouillées (cache pnpm complet requis hors ligne), configure l'endpoint Ollama `127.0.0.1:11434/v1`, vide la clé OpenAI et verrouille le profil sans cloud.
3. Les profils `openmaic.windows.yml` et `openmaic.yml` sont alignés sur les slots documentés dans la configuration et le changelog upstream v1.5.0 : `llm`, `classroom`, `course.outline`, `course.content`, `agent`, `course.research: null`, ainsi que les racines de capacités désactivées `webSearch`, `webFetch`, `image`, `tts`, `video`, `asr`, `document`. Recherche de cours/web, extraction web, image, voix et vidéo sont désactivées ; seuls les appels de texte passent par Ollama.
4. `Prepare-OpenMAIC-Postgres-Windows.ps1` crée une base et un rôle OpenMAIC dédiés dans PostgreSQL 16+, refuse d'écraser les objets existants, et écrit les secrets localement dans `.env.local`.
5. `Install-Node-Windows.ps1` installe ou met à niveau la branche Node.js LTS via winget et vérifie le seuil >=22.19. `Install-Ollama-Windows.ps1` installe Ollama via winget (ou détecte une installation existante), démarre et vérifie l'API locale ; `Pull-Models-Windows.ps1` télécharge puis vérifie les deux modèles. `Install-SOCRA-Hybrid-Windows.ps1` compile le frontend après npm install ; `Build-SOCRA-Frontend-Windows.ps1` permet de relancer ce build et vérifie `dist/index.html`.
6. `Build-OpenMAIC-Hybrid-Windows.ps1` lance le build workspace + Next.js, puis vérifie `.next/BUILD_ID` et peut lancer les tests unitaires OpenMAIC. `Start-SOCRA-Hybrid-Windows.ps1` distingue mode production compilé et mode développement, lit le port PostgreSQL depuis `DATABASE_URL` et lie les serveurs applicatifs au loopback. `Test-SOCRA-Hybrid-Windows.ps1` teste réellement les endpoints Ollama, dont le function calling Qwen3 requis par le slot agent `/api/chat`, `/v1/chat/completions` avec appel d’outil Qwen3 et `/api/embed` lorsqu'un daemon et les modèles sont présents ; il vérifie aussi les services HTTP, les alias `.test` facultatifs, PostgreSQL et OpenMAIC selon les options.
7. `Diagnose-SOCRA-DNS-Windows.ps1` distingue DNS public et alias locaux, contrôle le DNS direct et TCP/443 ; le changement vers Cloudflare est optionnel et avertit des risques pour les réseaux d'entreprise/VPN. `Install-SOCRA-Hosts-Windows.ps1` n'ajoute que les alias de loopback, pas d'enregistrements DNS Internet.
8. `Clone-OpenMAIC-Windows.ps1` prépare uniquement le dépôt pour le build Docker (pas de dépendances Node sur l’hôte) et ne supprime pas un dossier cible non vide.
9. `COOKIE_SECURE=0` est ajouté uniquement au profil de développement sur loopback HTTP ; ne pas reprendre ce réglage tel quel derrière un réseau public ou sans TLS. Le code d'accès initial est affiché une seule fois lors de sa génération.
10. Le rapport des tests inclut les 36 tests ainsi que les limites exactes.

## OpenMAIC : version, source et compatibilité

Le kit fourni cible `v1.5.0`. Le script conserve ce tag pour ne pas effectuer une montée de version silencieuse. La page officielle des versions annonce `v1.5.0` publiée le 24 novembre 2026, avec des changements de comportement et une migration potentiellement non réversible pour certaines sessions agent ; la mise à niveau vers v1.5.0 est donc distincte et doit être testée avec sauvegarde.

Le tag upstream `v1.5.0` pointe exactement vers le commit `98a57ebedc3e311e669de17366adb1c20129b7cc` (`package.json` version 1.5.0, licence MIT). Le fichier `openmaic.example.yml` du tag `v1.5.0` valide le principe du fournisseur `openai-compatible`, de `baseUrl`, de la liste `models`, de `slots`, de `lock: all` et de `allowUserKeys`. Son `.env.example` documente `OLLAMA_BASE_URL`, `ALLOW_LOCAL_NETWORKS=true`, `DATABASE_URL` obligatoire et `COOKIE_SECURE=0` pour un service HTTP local. Les prérequis affichés pour le tag sont Node.js >=22.19 et pnpm 10.28.0.

Sources upstream consultées :
- Release OpenMAIC : https://github.com/THU-MAIC/OpenMAIC/releases
- Modèle de configuration v1.5.0 : https://raw.githubusercontent.com/THU-MAIC/OpenMAIC/v1.5.0/openmaic.example.yml
- Référence de la source et commit contrôlés : `docs/OPENMAIC_UPSTREAM_SOURCE.md`
- Variables d'environnement v1.5.0 : https://raw.githubusercontent.com/THU-MAIC/OpenMAIC/v1.5.0/.env.example
- Démarrage et prérequis : https://github.com/THU-MAIC/OpenMAIC/blob/main/packages/docs/content/docs/getting-started.mdx

## DNS et accès local

- `socra.test` et `openmaic.socra.test` sont des alias machine locale vers `127.0.0.1`, ajoutés par le fichier Windows `hosts`. Ils ne sont pas des domaines publics.
- Les téléchargements GitHub/npm/pip exigent une connexion Internet fonctionnelle et la résolution DNS de `github.com`, `registry.npmjs.org` et `pypi.org`.
- Le script de diagnostic peut essayer un résolveur public et, avec `-SetPublicDns`, basculer les adaptateurs actifs vers Cloudflare. Ce n'est pas recommandé sur un réseau professionnel/VPN et cela ne peut pas réparer une absence de connexion physique ou de route.
- Aucun DNS public, domaine de production, certificat TLS ou enregistrement DNS externe n'a été créé ou validé.

## Procédure Windows à exécuter sur un poste connecté

1. Installer Python 3.12/3.13, mettre Node.js LTS à niveau avec `scripts\Install-Node-Windows.ps1`, installer Git for Windows, Ollama avec `scripts\Install-Ollama-Windows.ps1` et PostgreSQL 16+.
2. Diagnostiquer le DNS : `scripts\Diagnose-SOCRA-DNS-Windows.ps1`.
3. Préparer SOCRA : `scripts\Install-SOCRA-Hybrid-Windows.ps1`.
4. Installer/démarrer Ollama : `scripts\Install-Ollama-Windows.ps1`, puis récupérer les modèles réels : `scripts\Pull-Models-Windows.ps1`.
5. Le build React/Vite est exécuté automatiquement par l'installateur SOCRA ; pour le relancer : `scripts\Build-SOCRA-Frontend-Windows.ps1`.
6. Récupérer et installer OpenMAIC : `scripts\Install-OpenMAIC-Hybrid-Windows.ps1`.
7. Préparer sa base : `scripts\Prepare-OpenMAIC-Postgres-Windows.ps1`.
8. Compiler OpenMAIC : `scripts\Build-OpenMAIC-Hybrid-Windows.ps1`.
9. Ajouter les alias locaux avec PowerShell administrateur : `scripts\Install-SOCRA-Hosts-Windows.ps1`.
10. Démarrer : `scripts\Start-SOCRA-Hybrid-Windows.ps1 -StartOpenMAIC`.
11. Recetter les vrais services : `scripts\Test-SOCRA-Hybrid-Windows.ps1 -RequireOpenMAIC -RequireInternet`.

Le mode natif configure `PERSISTENCE_SHARED_OWNER_ID=socra-sigec-team` avec `OWNER_SINGLE_USER=false` : les navigateurs qui connaissent `ACCESS_CODE` partagent une bibliothèque unique sans attribution nominative. La fusion des comptes/SSO entre SOCRA et OpenMAIC n'est pas incluse. Les cours OpenMAIC sont dans sa propre base PostgreSQL ; ils ne sont pas fusionnés dans le modèle de données SOCRA automatiquement.

## Conclusion

Le socle backend SOCRA est testé à 36/36 sous SQLite, les profils YAML sont vérifiés, et les scripts de correction pour Windows hybride sont livrés. En revanche, ce poste ne peut pas télécharger le dépôt OpenMAIC et npm, ni exécuter Ollama/PostgreSQL/PowerShell. Par conséquent, je ne peux pas déclarer les trois problèmes résolus en conditions réelles dans cet environnement. La livraison réduit les corrections restantes à une recette Windows avec accès Internet ou à l'apport d'un export source OpenMAIC complet et des caches de dépendances préalablement téléchargés.


La release 1.5.0 inclut une migration agent-session à sens unique depuis 1.4.x. La procédure standard prépare une base neuve et refuse les bases/roles existants. Tout `DATABASE_URL` actif déjà présent requiert `-AllowExistingDatabaseUpgrade` après arrêt de toutes les instances 1.4.x et sauvegarde PostgreSQL complète ; un rollback exige la restauration de cette sauvegarde.
