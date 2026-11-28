# Rapport de tests — Fusion SOCRA + Campus IA

Date de mise à jour : 28 novembre 2026.

## Résultats exécutés

La version de départ comptait 21 tests. Le moteur IA local, son garde-fou de configuration, le diagnostic matériel et l endpoint de diagnostic ont ajouté des tests ciblés.

Commandes lancées depuis `backend/` :

```bash
PYTHONPATH=. python -m pytest -q
python -m compileall -q app migrations tests
```

**Résultat actuel : 36 tests réussis.** La compilation syntaxique Python est également réussie. Les tests backend utilisent SQLite et des réponses simulées/déterministes ; les trois tests ajoutés valident le contrat HTTP de l’adaptateur Ollama, mais ne remplacent pas un essai avec le vrai daemon et les vrais modèles.

| Contrôle | Résultat |
|---|---|
| Authentification : PBKDF2 SOCRA | Réussi |
| Compatibilité des empreintes Campus IA scrypt | Réussi ; paramètres Campus connus et bornés |
| Mise à niveau d'un hash Campus après authentification | Réussi ; rehash en PBKDF2 SOCRA |
| Chiffrement AES-GCM des secrets BBB et lecture des anciennes valeurs | Réussi |
| Limitation des connexions avec stockage DB partagé | Réussi via tests SQLite |
| Cookie HttpOnly, SameSite, déconnexion et contrôle d'origine | Réussi via tests API |
| Migration Alembic neuve et adoption de base legacy | Réussi sous SQLite |
| Migration versionnée 0002 vers 0003_multi_document_chat | Réussi ; seules les tables de chat et leurs index sont ajoutés |
| Conservation des tables SOCRA existantes lors de la migration 0003 | Réussi dans le test de migration |
| Upload PDF borné, signature et SHA-256 | Réussi |
| Mise en file PDF, réponse 202 et job persistant | Réussi |
| Worker d'ingestion sur PDF de test | Réussi sous SQLite avec embeddings déterministes |
| Recherche RAG et classement hybride RRF | Réussi sur SQLite |
| Validation des dimensions et valeurs numériques des embeddings | Réussi ; dimensions invalides et NaN rejetés |
| Progression collective et seuils de quiz | Réussi ; dernières tentatives par apprenant, échantillon minimum et seuil 60 % testés |
| Génération quiz ciblée | Réussi avec faux client IA |
| Leçons, tuteur, notes et cartes mémoire | Parcours API réussis avec faux client IA |
| Conversations générales et multi-documents | Réussi ; sélection de documents, historique et sources vérifiés |
| Confidentialité des conversations | Réussi ; un utilisateur ne peut pas lire la session d'un autre |
| Administration et équipe de cours | Parcours API testés |
| Moteur IA strictement local : rejet du mode API, fournisseur non Ollama et fallback cloud | Réussi (6 cas de configuration) |
| Diagnostic matériel : CPU, RAM, disque, GPU et limites de détection | Réussi via test de structure |
| Reconnaissance Ollama des tags explicites et du tag implicite `:latest` | Réussi |
| Refus des URL Ollama publiques et autorisation des adresses locales/privées | Réussi via tests ciblés |
| Endpoint diagnostic IA : mode local, confidentialité et modèles | Réussi via test API |
| Benchmark : modèles absents signalés sans fallback distant | Réussi via test API |
| Compilation syntaxique Python (`compileall`) | Réussie |
| Transpilation syntaxique de `App.tsx` et `api.ts` | Réussie avec TypeScript global |

## Limites de validation

| Composant | État | À effectuer sur la machine cible |
|---|---|---|
| Docker Compose | Fichier présent ; Docker CLI/daemon indisponible ici | `docker compose config`, puis `docker compose up -d --build` et contrôle des logs/volumes |
| PostgreSQL 17 + pgvector | Non exécuté dans cet environnement | Tester les migrations, l'extension vector, l'index HNSW et les requêtes SQL de recherche |
| Worker PDF multi-processus sur PostgreSQL | Tests SQLite exécutés ; concurrence PostgreSQL et `SKIP LOCKED` non vérifiés ici | Envoyer plusieurs PDF en parallèle sur une base de test dédiée |
| Ollama et modèles réels | Non testés ; faux client utilisé pour les tests | Télécharger les modèles configurés puis tester les réponses et embeddings sur le corpus réel |
| OCR | Paquets prévus dans l'image ; exécution réelle non validée | Importer des PDF scannés en français/anglais et contrôler les pages extraites |
| React / Vite | Syntaxe TSX contrôlée ; build complet non exécuté | Installer les dépendances, lancer `npm run build`, corriger les éventuelles erreurs de typage puis tester dans le navigateur |
| BigBlueButton | Aucun serveur externe disponible | Tester création/entrée de salle, permissions, audio et vidéo |
| OpenMAIC | Code source absent des deux archives d’origine ; connecteur GitHub utilisé pour vérifier v1.5.0, package.json, configuration, prérequis et commit ; archive binaire complète non matérialisée | Télécharger l’archive officielle v1.5.0 et l’importer avec `-SourceZip`, ou cloner depuis Windows connecté |
| Import des données réelles Campus IA | Impossible avec les fichiers reçus : aucun dump PostgreSQL ni dossier `storage/pdfs` dans l'archive | Fournir un dump et les fichiers pour établir les correspondances ID, chemins, utilisateurs et relations avant migration |
| Sauvegarde/restauration Windows | Scripts présents, non exécutés sous Windows ici | Tester sur une base et un volume de fichiers de test |

## Conclusion

Les **36/36 tests** couvrent le backend sous SQLite, notamment la conversation multi-documents, la séparation avec le tuteur socratique, la protection des sessions et la migration additive 0003_multi_document_chat. Ils ne certifient pas PostgreSQL/pgvector, Docker, Ollama, l'OCR réel, le build React complet ou les services externes.

La fusion porte sur le code et les fonctionnalités visibles dans les deux archives. Elle ne signifie pas que les données d'une instance Campus IA en production ont été importées : l'archive source ne contenait pas de sauvegarde de base ni de fichiers PDF utilisateurs. Les volumes SOCRA existants doivent être sauvegardés avant déploiement, et aucun `docker compose down -v` ne doit être utilisé lors de la mise à niveau.


## Compléments de recette locale exécutée le 28 novembre 2026

| Contrôle complémentaire | Résultat |
|---|---|
| `PYTHONPATH=backend python -m pytest -q backend/tests` relancé depuis la racine | 36 passed en 5,38 s |
| `python -m compileall -q app migrations` | Réussi |
| Transpilation syntaxique `App.tsx`, `api.ts`, `main.tsx`, `vite.config.ts` avec TypeScript global 5.8.3 | Réussie pour les 4 fichiers |
| Démarrage Uvicorn + SQLite temporaire | Réussi |
| Création admin via `BOOTSTRAP_ADMIN_*`, login JSON et cookie HttpOnly, lecture `/auth/me` | Réussi : login HTTP 200 et session HTTP 200 |
| Migrations 0001, 0002, 0003 au premier démarrage | Réussies |
| `GET /health` | HTTP 200 ; `status=ok`, `database=true`, `pgvector=false`, `ollama=false` |
| Build complet `npm run build` relancé | Échec attendu dans cet environnement : `react`, `react-dom`, `lucide-react` et `@types/react` absents ; DNS npm indisponible, aucun cache npm local |
| DNS externe | Échec de résolution de `github.com`, `pypi.org` et `registry.npmjs.org` depuis l'environnement de préparation |
| DNS local Windows | Scripts ajoutés pour mapper `socra.test` et `openmaic.socra.test` sur `127.0.0.1` ; non exécutables ici car environnement Linux sans PowerShell |

Les modifications de cette livraison ajoutent un profil hybride Windows (backend/worker/frontend/Ollama natifs, PostgreSQL optionnel), un profil OpenMAIC local Ollama, des scripts de gestion DNS/hosts et un diagnostic Windows. Les scripts PowerShell doivent encore être exécutés sur une vraie machine Windows avant de considérer la recette Windows comme validée. Le script de recette teste le vrai function calling Qwen3 via `/v1/chat/completions`, mais ce test n’a pas été exécuté ici faute de daemon Ollama et de modèle téléchargé.


## Compléments de correction — profil hybride et intégration OpenMAIC

| Contrôle / correction | Résultat |
|---|---|
| 3 tests de contrat du client Ollama local (chat, embeddings 768, rejet de dimension invalide) | Réussis avec HTTP simulé ; pas un test d'inférence réelle |
| Chargement YAML de `openmaic.yml`, `openmaic.windows.yml` et `compose.yaml` | Réussi avec PyYAML |
| Vérification du profil OpenMAIC v1.5.0 | Les slots utilisés sont alignés sur les noms confirmés dans la configuration upstream taggée : `llm`, `classroom`, `course.outline`, `course.content`, `agent`, `course.research`, `webSearch`, `webFetch`, `image`, `tts`, `video`, `asr`, `document` ; les capacités distantes sont nulles, `allowUserKeys=false`, `lock=all` |
| Script `Pull-Models-Windows.ps1` | Corrigé : Ollama natif par défaut ; option `-Docker` pour Compose ; vérification de présence des deux modèles |
| Script `Install-OpenMAIC-Hybrid-Windows.ps1` | Corrigé : tag explicite v1.5.0, contrôle DNS, Node >=22.19, pnpm 10.28, .env.local, fournisseur OpenAI-compatible local Ollama, aucune clé cloud, code d'accès généré affiché une seule fois |
| Script `Prepare-OpenMAIC-Postgres-Windows.ps1` | Ajouté : contrôle PostgreSQL 16+, rôle/base dédiés, protection contre l'écrasement d'une base existante, écriture du DATABASE_URL |
| Script `Build-SOCRA-Frontend-Windows.ps1` | Ajouté : installation dépendances, `npm run build`, vérification `frontend/dist/index.html` |
| Scripts DNS Windows | Ajoutés : diagnostic des résolveurs, test HTTPS/DNS externe et installation des alias `.test` dans le fichier hosts |
| Scripts PowerShell | Non exécutés ici : PowerShell Windows n'est pas présent dans l'environnement Linux de préparation |

## Blocages matériels/réseau non résolus dans l'environnement de préparation

- Résolution DNS externe indisponible pour `github.com`, `registry.npmjs.org` et `pypi.org`; les connexions HTTPS ne peuvent pas télécharger les sources ou paquets.
- Pas de code OpenMAIC dans les deux archives reçues : `vendor/OpenMAIC` ne contient qu'un README de réservation. Le kit Windows contient les scripts, configurations et ressources SIGEC, pas le dépôt upstream.
- Pas de `node_modules` et pas de cache npm exploitable : le build React échoue au stade TypeScript parce que React et les types ne sont pas installés. La transpilation syntaxique avec le TypeScript global avait réussi pour les fichiers TSX.
- Ollama n'est pas installé ici ; `qwen3:8b` et `nomic-embed-text` ne sont donc pas téléchargés et aucune inférence réelle n'a pu être exécutée.
- PostgreSQL/psql et Docker ne sont pas installés ; aucune base OpenMAIC ni pgvector n'a été lancée.

La documentation officielle du tag v1.5.0 confirme le modèle de configuration `openmaic.yml`, l'usage d'Ollama via un endpoint OpenAI-compatible, le besoin de `ALLOW_LOCAL_NETWORKS=true` pour les URL privées et la nécessité de `DATABASE_URL` PostgreSQL. Elle indique également que Node >=22.19 est requis. Voir les liens dans `AUDIT_FINAL_FUSION_2026-11-28.md`.


## Correctifs de la livraison hybride ajoutés le 28 novembre 2026

- `Install-Node-Windows.ps1` installe ou met à niveau Node.js LTS avec winget et exige >=22.19. `Install-Ollama-Windows.ps1` installe Ollama via winget si disponible, démarre le service sur loopback et vérifie l'API locale ; `-PullModels` enchaîne le téléchargement des deux modèles.
- `Pull-Models-Windows.ps1` fonctionne nativement sans Docker par défaut ; `-Docker` reste une option explicite.
- `Install-SOCRA-Hybrid-Windows.ps1` effectue le build React/Vite après `npm install` et arrête l'installation si le build échoue. `Build-SOCRA-Frontend-Windows.ps1` permet de refaire cette opération séparément.
- `Install-OpenMAIC-Hybrid-Windows.ps1` accepte `-SourceZip` pour importer une archive officielle du tag épinglé si GitHub est inaccessible ; en `-Offline`, les dépendances pnpm doivent déjà être dans le cache local.
- `Build-OpenMAIC-Hybrid-Windows.ps1` exécute le vrai `pnpm build` puis vérifie `.next/BUILD_ID` ; les scripts de build, démarrage et recette lisent l'hôte/port PostgreSQL depuis `DATABASE_URL` au lieu de présumer le port 5432.
- Les alias `.test` sont facultatifs lors de la recette locale ; `-RequireInternet` ne traite comme bloquants que les échecs DNS externes.

**Ces scripts PowerShell sont fournis mais ne sont pas exécutés ici** : l'environnement de préparation est Linux, ne possède pas PowerShell Windows, ne peut pas résoudre les domaines externes, et n'a ni Ollama, ni modèles, ni PostgreSQL, ni paquets npm en cache. Le résultat 36/36 concerne uniquement les tests backend (dont 3 tests Ollama simulés). Il ne certifie donc pas une compilation React, un build OpenMAIC ou une inférence locale réelle.


Le tag upstream OpenMAIC v1.5.0 a également été inspecté via GitHub : commit `98a57ebedc3e311e669de17366adb1c20129b7cc`, version package `1.5.0`, Node >=22.19 et pnpm 10.28.0. Les détails et l'archive source exacte figurent dans `docs/OPENMAIC_UPSTREAM_SOURCE.md`.

Le profil OpenMAIC mis à jour cible la release stable v1.5.0 (tag commit `98a57ebedc3e311e669de17366adb1c20129b7cc`, publiée le 24/11/2026). Les prérequis Node >=22.19 et pnpm 10.28.0 restent identiques ; le profil bloque `course.research`, `webSearch` et `webFetch`, en plus des services média et documentaires distants. La migration agent-session depuis 1.4.x est à sens unique ; les scripts protègent les bases existantes.


GitHub source inspection (tag v1.5.0): dépôt et package version 1.5.0 confirmés, commit `98a57ebedc3e311e669de17366adb1c20129b7cc`, 4 501 blobs dans l’arbre du dépôt (environ 136,7 Mo non compressés), aucun asset binaire publié sur la release. Le code source complet n’a donc pas été intégré dans cette archive ; l’installateur permet de le cloner ou d’importer le ZIP officiel fourni séparément.
La recette Windows contient désormais un appel d’outil Qwen3 via `/v1/chat/completions` (agent OpenMAIC), mais il n’a pas été exécuté dans l’environnement Linux de préparation sans Ollama.


## Contrôle source upstream OpenMAIC v1.5.0 via GitHub

- Dernière release stable au 28/11/2026 : v1.5.0, publiée le 24/11/2026 ; commit `98a57ebedc3e311e669de17366adb1c20129b7cc`.
- `package.json` indique `openmaic@1.5.0`, Node >=22.19.0, pnpm 10.28.0 et licence MIT.
- L'arbre upstream lu via GitHub comporte 5 181 entrées, 4 501 blobs (environ 136,7 Mo non compressés) ; la release ne publie aucun asset binaire. Le ZIP source n'a donc pas été ajouté à la livraison SOCRA. Archive officielle : https://github.com/THU-MAIC/OpenMAIC/archive/refs/tags/v1.5.0.zip
- La migration de sessions agent de 1.4.x vers 1.5.0 est à sens unique. Le script standard prépare une base neuve et refuse un DATABASE_URL préexistant sans marqueur ou opt-in explicite après sauvegarde.
- `Clone-OpenMAIC-Windows.ps1` prépare uniquement le dépôt pour Docker (les dépendances sont alors installées par le build Docker). L'installation native utilise `Install-OpenMAIC-Hybrid-Windows.ps1`, avec Node/pnpm et build local.
- Le profil OpenMAIC affecte Qwen3 au chat, à la salle, aux contenus et à l'agent ; `course.research`, webSearch, webFetch, ASR, document distant, image, TTS et vidéo sont coupés. La recette Windows inclut un test tool-call réel de Qwen3, non exécuté dans cet environnement.
- La préparation hors ligne est documentée : `vendor/wheels`, `frontend/node_modules`, source OpenMAIC + store pnpm, modèles `%USERPROFILE%\.ollama\models` et installateur PostgreSQL.
