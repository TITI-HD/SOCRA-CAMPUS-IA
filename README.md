# SOCRA SIGEC Local — socle fonctionnel

Plateforme locale de formation en français : dépôt de PDF, extraction et indexation RAG, leçons générées en brouillon, tuteur socratique SOCRA, notes privées, quiz avec score adaptatif, historique des erreurs, gestion des responsables et API BigBlueButton. OpenMAIC est prévu comme moteur de classe virtuelle multi-agents optionnel.

> **Mise à jour (28 novembre 2026) :** le backend passe 36 tests automatisés sur SQLite, dont 3 tests de contrat HTTP Ollama simulés. La nouvelle couche SOCRA AI Engine impose un fournisseur Ollama local, ajoute le diagnostic des ressources et un benchmark réel ; aucun accès IA cloud n’est activé. La fusion SOCRA + Campus IA ajoute un assistant conversationnel général ou multi-documents, avec historique persistant, sans remplacer le tuteur socratique. Les modèles et migrations SOCRA restent la référence. PostgreSQL/pgvector, Ollama et ses vrais modèles, OCR réel, BigBlueButton et le build React sur machine Windows restent à valider sur la machine cible. Lis `docs/FUSION_SOCRA_CAMPUS_IA.md`, `docs/AUDIT_CORRECTIF_2026-11-26.md` et `docs/TEST_REPORT.md`.


## Installation hybride Windows (voie recommandée)

Cette voie lance nativement le backend FastAPI, le worker, le frontend React/Vite et Ollama. SOCRA démarre avec SQLite pour les essais locaux ; PostgreSQL + pgvector est à prévoir pour une utilisation durable/multi-utilisateur. OpenMAIC requiert son dépôt upstream (téléchargé depuis GitHub), PostgreSQL 16+ et le même Ollama local.

1. Vérifie d'abord la connectivité avec `./scripts/Diagnose-SOCRA-DNS-Windows.ps1`. Les installations initiales de Python, npm, Git, OpenMAIC et les poids de modèles nécessitent Internet ou des caches complets.
2. Installe Python 3.12/3.13. Mets Node.js à niveau avec `./scripts/Install-Node-Windows.ps1` (winget LTS, >=22.19), puis installe Ollama avec `./scripts/Install-Ollama-Windows.ps1` (winget) ou l'installateur officiel. Rouvre PowerShell après les installations.
3. Prépare SOCRA et compile le frontend : `./scripts/Install-SOCRA-Hybrid-Windows.ps1`. Ce script installe les dépendances Python/npm et exécute le build React/TypeScript/Vite.
4. Télécharge et vérifie les modèles : `./scripts/Pull-Models-Windows.ps1` (`qwen3:8b` et `nomic-embed-text`).
5. Lance SOCRA : `./scripts/Start-SOCRA-Hybrid-Windows.ps1`, puis vérifie `./scripts/Test-SOCRA-Hybrid-Windows.ps1`.
6. Pour les alias sur ce PC, exécute `./scripts/Install-SOCRA-Hosts-Windows.ps1` dans PowerShell administrateur. `socra.test` et `openmaic.socra.test` pointent alors vers `127.0.0.1` ; ce ne sont pas des DNS publics.

Pour ajouter OpenMAIC : installe Git for Windows et PostgreSQL 16+ natif ; exécute `./scripts/Install-OpenMAIC-Hybrid-Windows.ps1`, puis `./scripts/Prepare-OpenMAIC-Postgres-Windows.ps1`, `./scripts/Build-OpenMAIC-Hybrid-Windows.ps1`, et enfin `./scripts/Start-SOCRA-Hybrid-Windows.ps1 -StartOpenMAIC`. `./scripts/Test-SOCRA-Hybrid-Windows.ps1 -RequireOpenMAIC -RequireInternet` vérifie le dépôt, son build `.next`, le profil Ollama verrouillé, PostgreSQL, les services HTTP et la connectivité externe. Le port PostgreSQL est lu depuis `DATABASE_URL` ; 5432 est la valeur par défaut.

**Limite à connaître :** le code source OpenMAIC n'est fourni dans aucune des deux archives d'origine. Le script le clone depuis GitHub au tag v1.5.0 et nécessite donc Internet/DNS pendant cette étape. Les ressources pédagogiques, prompts, scripts et documents du kit Windows sont conservés dans `resources/OpenMAIC_Windows_SOCRA_SIGEC`. Le SSO entre les comptes SOCRA et OpenMAIC n'est pas livré/validé dans cette version.

Les scripts Docker existants restent disponibles pour le profil conteneurisé ; ils ne sont pas requis pour démarrer le cœur SOCRA en mode hybride/SQLite.

---

## 0. Lire avant de commencer

Ce dépôt reste un **MVP de développement local**, pas encore une installation certifiée sur le poste de l'équipe. Le backend passe 36 tests automatisés sous SQLite (dont 3 tests de contrat Ollama simulés). Les déploiements PostgreSQL/pgvector, l'inférence Ollama réelle, l'OCR, le build React sur Windows et les réunions BigBlueButton doivent encore être vérifiés sur la machine cible. Le MCD officiel n'ayant pas été fourni, le modèle relationnel reste provisoire. La fusion avec Campus IA est une intégration de code et de fonctionnalités ; aucun compte ou document d'une base Campus réelle n'a été importé, car aucun dump de base ni dossier PDF utilisateur n'était présent dans l'archive fournie.

Pour comprendre rapidement les documents remis avec le projet, lis [`docs/RESUME_DOCUMENTS_PEDAGOGIQUES.md`](docs/RESUME_DOCUMENTS_PEDAGOGIQUES.md). Pour comparer chaque mission à ce qui est effectivement codé et ce qui reste à tester, lis [`docs/MATRICE_CONFORMITE_MISSIONS.md`](docs/MATRICE_CONFORMITE_MISSIONS.md).

## À quoi sert SOCRA, en termes simples ?

L'enseignant ajoute les PDF du cours. La plateforme en extrait le texte et le range en passages faciles à retrouver. Elle peut aider le responsable à produire une leçon, qui reste en brouillon jusqu'à sa validation. L'élève pose ensuite ses questions à SOCRA : le tuteur cherche les passages utiles, s'appuie sur les notes de l'élève et tient compte des erreurs commises aux quiz. Les évaluations servent à repérer les notions à revoir. Une salle virtuelle peut être ouverte avec BigBlueButton lorsqu'un serveur BBB est configuré.

## 1. Technologies

- PostgreSQL 17 + `pgvector` dans Docker Compose. Cette version est épinglée pour stabiliser l'environnement et conserver une image pgvector compatible ; toute montée de version doit faire l'objet d'un test de migration.
- Backend : Python 3.12, FastAPI, SQLAlchemy 2, Pydantic ; session navigateur par cookie HttpOnly signé (JWT), Bearer accepté pour les clients API.
- Ingestion PDF : file persistante SQL + processus `document-worker` séparé de l'API.
- IA locale : SOCRA AI Engine avec adaptateur Ollama, `qwen3:8b` pour le chat/génération et `nomic-embed-text` pour les embeddings (768 dimensions). Le mode API et le fallback cloud sont explicitement désactivés dans cette livraison.
- Frontend : React 19 + Vite + TypeScript, servi par Nginx.
- Classes : API BigBlueButton côté serveur. Le serveur BBB reste un service séparé.
- OpenMAIC v1.5.0 : moteur de génération de classes optionnel, cloné par script dans `vendor/OpenMAIC` ; le code tiers reste absent de l’archive tant que ce clone n’a pas été effectué.

## 2. Installation Docker/Compose (alternative)

Cette voie alternative utilise Docker Compose pour PostgreSQL, Ollama, l’API et le frontend. Pour une installation hybride native qui ne dépend pas du démarrage Docker, utilise la section « Installation hybride Windows » plus haut. Prérequis Docker : Windows 10/11 64-bit, Docker Desktop avec moteur Linux démarré, Git (uniquement pour récupérer OpenMAIC), et au moins 16 Go de RAM recommandés pour une expérience IA acceptable avec un modèle 8B. Un GPU compatible accélère fortement l'inférence mais n'est pas obligatoire. Prévois plusieurs Go de stockage pour les images Docker et les modèles.

1. Pour une première installation, extrais l'archive dans un dossier local, par exemple `C:\SOCRA_SIGEC_Local`. Pour une mise à niveau d'une instance SOCRA existante, remplace le code dans son dossier d'origine afin de conserver le nom du projet Compose et donc retrouver les volumes PostgreSQL/PDF existants.
2. Conserve le `.env` actuel et fais une sauvegarde avant de mettre à niveau. Ne lance jamais `docker compose down -v` pour cette opération : cette commande supprime les volumes de données.
3. Ouvre PowerShell dans ce dossier.
4. Pour une première installation, lance :

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\Install-SOCRA-Windows.ps1
```

Le script crée `.env` avec des secrets aléatoires (si `.env` n'existe pas), démarre PostgreSQL, Ollama, l'API et le frontend, télécharge les deux modèles et ajoute le cours pilote SIGEC avec son QCM de 15 questions. Il affiche le mot de passe administrateur initial une seule fois dans la console ; conserve-le. Pour une mise à niveau, utilise plutôt `docker compose up -d --build` après sauvegarde ; l'application applique la migration Alembic additive au démarrage.

Adresses locales :

- Application : <http://localhost:8080>
- Documentation API Swagger : <http://localhost:8000/docs>
- Santé technique : <http://localhost:8000/health>
- OpenMAIC (après activation) : <http://localhost:3000>

Commandes utiles :

```powershell
.\scripts\Start-SOCRA-Windows.ps1
.\scripts\Stop-SOCRA-Windows.ps1
.\scripts\Pull-Models-Windows.ps1 -Docker
```

Pour activer OpenMAIC dans le profil Docker, le script récupère uniquement le code source (les dépendances sont installées dans l’image Docker) :

```powershell
.\scripts\Clone-OpenMAIC-Windows.ps1
docker compose --profile openmaic up -d --build openmaic
```

Le profil Docker utilise `openmaic.yml`, Ollama sur le réseau Compose et la base `openmaic` créée par l'initialisation PostgreSQL. **Avant de lancer OpenMAIC v1.5.0 sur un volume PostgreSQL provenant de v1.4.x**, arrête toutes les anciennes instances, sauvegarde PostgreSQL et vérifie la sauvegarde ; la migration des sessions agent à v1.5.0 est à sens unique, et le retour à 1.4.x exige la restauration de la base.

Les modèles sont conservés dans le volume `ollama_data`. Une fois les images, les modèles et le code OpenMAIC téléchargés, l'application principale fonctionne sans accès Internet, sous réserve que le serveur local et les appareils soient connectés au même réseau. L'installation initiale a besoin d'Internet pour récupérer les images Docker et les modèles. Sur un réseau complètement isolé, il faudra transférer ces images et modèles depuis une machine connectée.

## 3. Installer et activer OpenMAIC (Windows natif, Ollama local)

Le ZIP ne peut pas contenir le dépôt tiers OpenMAIC complet. Le script récupère normalement le tag officiel **v1.5.0**, volontairement épinglé pour rester cohérent avec les adaptations fournies. Si GitHub ne se résout pas sur ce PC, télécharge sur une autre machine l'archive officielle <https://github.com/THU-MAIC/OpenMAIC/archive/refs/tags/v1.5.0.zip>, copie-la dans le dossier du projet, puis utilise `-SourceZip`. v1.5.0 est la dernière release stable vérifiée le 28 novembre 2026. La migration depuis 1.4.x des sessions agent est à sens unique : la procédure standard crée une base neuve et refuse les bases existantes. Pour migrer une base 1.4.x, arrête toutes les instances 1.4.x, fais une sauvegarde PostgreSQL complète et vérifiée, puis utilise explicitement `-AllowExistingDatabaseUpgrade`. Sans cet indicateur, tout `DATABASE_URL` actif déjà présent dans `.env.local` est refusé. Pour revenir à 1.4.x, il faut restaurer la sauvegarde.

1. Vérifie la connectivité avant les téléchargements :

```powershell
.\scripts\Diagnose-SOCRA-DNS-Windows.ps1
```

`github.com`, `registry.npmjs.org` et `pypi.org` doivent se résoudre et être joignables en HTTPS. Pour les noms de la machine, le script `Install-SOCRA-Hosts-Windows.ps1` ajoute uniquement des entrées locales dans le fichier `hosts` (`socra.test` et `openmaic.socra.test` → `127.0.0.1`). Cela ne crée aucun DNS public.

2. Mets Node.js à niveau avec `./scripts/Install-Node-Windows.ps1`, puis installe Git for Windows et PostgreSQL 16+ natif. Pour Ollama, exécute `./scripts/Install-Ollama-Windows.ps1` ou installe-le depuis son installateur officiel. Redémarre PowerShell après les installations. Vérifie `node --version`, `git --version`, `psql --version` et `ollama --version`.
3. Récupère le moteur et installe ses dépendances :

```powershell
.\scripts\Install-OpenMAIC-Hybrid-Windows.ps1
# Variante avec archive officielle déjà copiée localement :
.\scripts\Install-OpenMAIC-Hybrid-Windows.ps1 -SourceZip .\OpenMAIC-v1.5.0.zip -Offline
```

`-Offline` n'invente pas les paquets : le magasin pnpm 10.28.0 doit déjà contenir toutes les dépendances. L'import d'une archive ZIP locale évite GitHub, mais n'évite pas l'installation des paquets npm/pnpm ni le téléchargement des modèles Ollama.

4. Crée sa base locale dédiée. Le script demande le mot de passe administrateur PostgreSQL, crée un rôle et une base s'ils n'existent pas, puis renseigne `vendor\OpenMAIC\.env.local` :

```powershell
.\scripts\Prepare-OpenMAIC-Postgres-Windows.ps1
```

Le script refuse de réinitialiser un rôle ou une base `openmaic` existant(e), afin de ne pas écraser les données.

5. Compile OpenMAIC (build des packages de l’espace de travail et de Next.js) :

```powershell
.\scripts\Build-OpenMAIC-Hybrid-Windows.ps1
```

6. Télécharge et vérifie les modèles locaux :

```powershell
.\scripts\Pull-Models-Windows.ps1
```

Le profil OpenMAIC v1.5.0 utilise uniquement `qwen3:8b` via `OLLAMA_BASE_URL` (`127.0.0.1:11434/v1` en natif). Le modèle est affecté au chat, à la salle de classe, aux plans/contenus de cours et à l’agent. Le profil ne déclare aucun fournisseur cloud, interdit les clés utilisateur et verrouille les slots compatibles avec v1.5.0. Recherche de cours, recherche web, extraction web, extraction documentaire distante, ASR, images, synthèse vocale et vidéo sont désactivés. SOCRA utilise aussi `nomic-embed-text` (768 dimensions) pour ses embeddings documentaires. Le code d’accès initial OpenMAIC est affiché une seule fois par le script ; conserve-le. `PERSISTENCE_SHARED_OWNER_ID=socra-sigec-team` fait partager une même bibliothèque aux navigateurs autorisés, sans attribution nominative. `ACCESS_CODE` est un code commun de protection, pas un compte utilisateur. `COOKIE_SECURE=0` est configuré uniquement pour le test local en HTTP sur loopback.

La nouvelle page Workbench de la version 1.5.0 reste désactivée par défaut upstream. Pour l'activer, ajoute `NEXT_PUBLIC_WORKBENCH_ENABLED=true` dans `vendor\OpenMAIC\.env.local`, puis relance `Build-OpenMAIC-Hybrid-Windows.ps1` avant le démarrage. N'utilise pas l'ancien nom `NEXT_PUBLIC_PRO_WORKBENCH_ENABLED`.

7. Démarre les deux applications en mode build :

```powershell
.\scripts\Start-SOCRA-Hybrid-Windows.ps1 -StartOpenMAIC
.\scripts\Test-SOCRA-Hybrid-Windows.ps1 -RequireOpenMAIC
```

Pour le développement avec rechargement à chaud : `./scripts/Start-SOCRA-Hybrid-Windows.ps1 -StartOpenMAIC -Development`.

Adresses : SOCRA `http://127.0.0.1:5173`, API `http://127.0.0.1:8000/docs`, OpenMAIC `http://127.0.0.1:3000`.

Le script `Install-SOCRA-Hybrid-Windows.ps1` compile le frontend après `npm install`. Pour relancer le build indépendamment : `./scripts/Build-SOCRA-Frontend-Windows.ps1`.

**Mode hors ligne :** l'installation initiale des dépendances, le clone Git et le téléchargement des poids Ollama nécessitent une connexion. Après leur acquisition, les services d'inférence et les applications fonctionnent localement. `-Offline` est disponible sur les installateurs quand les caches sont complets. Pour préparer un transfert des wheels, `node_modules`, source OpenMAIC et modèles Ollama, suis `docs/LOCAL_ONLY_AND_DNS.md` ; le mode hors ligne ne télécharge rien.

**Résolution DNS :** si le diagnostic échoue, assure-toi d'abord que le PC a une connexion Wi-Fi/Ethernet et une passerelle. En dernier recours, `Diagnose-SOCRA-DNS-Windows.ps1 -SetPublicDns` remplace les DNS des interfaces actives par Cloudflare `1.1.1.1` et `1.0.0.1` ; il faut une console administrateur. N'utilise pas ce paramètre sur un réseau d'entreprise/VPN imposant ses DNS. Modifier DNS ne répare pas une absence de connexion Internet.

Le SSO commun entre SOCRA et OpenMAIC n'est pas inclus dans cette version ; l'accès OpenMAIC reste distinct et protégé par son `ACCESS_CODE`.

## 4. Comptes et rôles

- L'administrateur initial est créé à partir de `BOOTSTRAP_ADMIN_EMAIL` et `BOOTSTRAP_ADMIN_PASSWORD` dans `.env`.
- L'inscription publique crée uniquement un compte `student`.
- L'administrateur utilise l'écran **Administration SOCRA** pour rechercher les comptes, attribuer les rôles et activer/désactiver un compte. Le dernier administrateur actif ne peut pas être rétrogradé ou désactivé. Le journal d'activité affiche les modifications de rôle et d'accès. Les mêmes routes restent disponibles dans Swagger.
- Le créateur du cours peut ajouter d'autres enseignants comme responsables via `POST /api/v1/courses/{course_id}/members` avec `{"email":"enseignant@exemple.local","role":"editor"}` ou `reviewer`.
- `editor` peut contribuer (PDF, leçons, quiz, salle) ; `reviewer` peut consulter l'équipe et publier une leçon. Chaque modification de cours/leçon compare la version attendue pour éviter d'écraser le travail d'un autre responsable.

Les apprenants voient les leçons publiées, prennent des notes personnelles privées et peuvent utiliser SOCRA, les quiz et leur suivi de progression.

## 5. Parcours d'utilisation

1. L'administrateur crée ou promeut un compte enseignant.
2. L'enseignant crée le cours et importe les PDF (les pages scannées requièrent l'OCR local activé).
3. L'API enregistre le PDF et répond immédiatement avec le statut `queued` (HTTP 202). Le service `document-worker` séparé extrait ensuite le texte par page, lance l'OCR local pour les pages scannées si Tesseract et ses langues sont installés, segmente le contenu (segments d'environ 1 200 caractères avec recouvrement), calcule les embeddings Ollama par lots et les enregistre dans `pgvector`. Le suivi est disponible via `GET /api/v1/courses/{course_id}/documents/{document_id}/status`.
4. Le responsable génère une leçon à partir des extraits retrouvés. Elle est enregistrée en **brouillon** et doit être revue puis publiée.
5. L'apprenant prend ses notes, interroge SOCRA, génère une fiche de révision personnalisée et répond aux quiz.
6. Le moteur calcule le score, identifie les thèmes fragiles et les réutilise pour orienter les quiz suivants et le tutorat.
7. L'enseignant crée une salle BigBlueButton si un serveur BBB externe est configuré.

Pour le pilote, le QCM de 15 questions du cahier SIGEC est déjà intégré dans le seed. Il utilise une bonne réponse par question, un point par bonne réponse et le seuil de 12/15 (80 %). Le corrigé détaillé n'est renvoyé qu'après soumission.

## 6. BigBlueButton

Renseigne dans `.env` :

```dotenv
BBB_BASE_URL=https://bbb.ton-domaine.local
BBB_SHARED_SECRET=secret-fourni-par-ton-administrateur-bbb
BBB_ENCRYPTION_KEY=cle-aleatoire-longue-et-confidentielle
```

Puis redémarre le backend :

```powershell
docker compose up -d --build backend
```

La clé partagée n'est jamais transmise au navigateur. L'API FastAPI signe côté serveur les appels `create` et `join`. `BBB_ENCRYPTION_KEY` sert à chiffrer les mots de passe des salles en base ; en production, garde une clé dédiée d'au moins 32 caractères dans `.env` ou dans le gestionnaire de secrets. Ne la change pas sans prévoir une rotation/déchiffrement des secrets déjà enregistrés. **Ce projet n'installe pas le serveur BigBlueButton** : BBB nécessite une machine/VM dédiée, des ports réseau et un certificat TLS valide pour activer micro et caméra dans les navigateurs. Consulte la procédure officielle BBB et fais valider la capacité réseau avant une classe simultanée.

## 7. Fonctionnement de l'IA et limites connues

### Moteur central et diagnostic matériel

Le framework `SOCRA AI Engine` centralise maintenant l accès au fournisseur. Cette version fonctionne strictement en local : `AI_MODE=local`, `AI_PROVIDER=ollama`, `CHAT_PROVIDER=ollama`, `EMBEDDING_PROVIDER=ollama` et `AI_CLOUD_FALLBACK=false`. Le backend refuse de démarrer si ces paramètres sont modifiés vers une API ou un fallback distant. Les enseignants et administrateurs disposent de l espace **Capacités IA** pour consulter le CPU, la RAM, l espace disque, les GPU NVIDIA détectés, les modèles réellement installés et lancer un benchmark de génération/embeddings. Les endpoints sont `GET /api/v1/ai/diagnostics`, `GET /api/v1/ai/status` et `POST /api/v1/ai/benchmark`. Le détail est décrit dans [`docs/AI_ENGINE_LOCAL.md`](docs/AI_ENGINE_LOCAL.md).

Le contrat de fournisseur permet d ajouter un adaptateur différent ultérieurement, mais aucun fournisseur API n est livré ou appelé aujourd hui. Le benchmark envoie uniquement des phrases de test génériques au moteur Ollama local.

- RAG : `pgvector` récupère les candidats sémantiques côté PostgreSQL ; le classement lexical est fusionné par Reciprocal Rank Fusion (RRF). Le nombre de candidats est plafonné. En SQLite de test, le repli local est limité à 500 passages.
- PDF : les PDF textuels sont extraits directement. Les pages scannées peuvent être traitées avec `pypdfium2`, `pytesseract` et Tesseract (langues `fra` et `eng`), inclus dans l'image Docker. `/health` et `/api/v1/integrations/status` indiquent si l'OCR est prêt.
- Ollama : le service doit répondre et les deux modèles configurés doivent être présents. Sans modèle, les opérations IA répondent avec une erreur explicite, pas une réponse simulée.
- Le tuteur SOCRA est fondé sur la persona du kit ; il n'est pas un chatbot qui doit donner immédiatement la solution. Il utilise les passages PDF, les notes personnelles du compte courant et les sujets ratés dans les quiz.
- L'Assistant IA dispose d'un historique de conversations indépendant du tuteur. Une conversation peut être générale, liée à un cours, ou restreinte à plusieurs PDF de ce cours. Les références des passages sont conservées avec la réponse. Les règles de lecture et d'accès aux cours restent celles de SOCRA.
- Les scores sont calculés à partir des réponses ; les événements de maîtrise ajoutent des points pour un quiz réussi et la correction d'un thème précédemment raté. Cette pondération est un réglage initial de la plateforme, à faire valider pédagogiquement.
- L'audio de réponse dans l'interface utilise la synthèse vocale disponible dans le navigateur (Web Speech API). La voix et la disponibilité de la synthèse dépendent du navigateur et de ses voix locales.
- La génération vidéo entièrement locale n'est pas activée par défaut. OpenMAIC sait exporter une classe HTML hors ligne avec narration/captions et peut produire des médias si un fournisseur correspondant est configuré ; les médias distants non téléchargés ne fonctionnent pas hors ligne.
- Les cours et notes ne sont pas encore reliés à des groupes d'étudiants ou à un calendrier de classe. Le suivi collectif agrège les apprenants actifs ayant répondu aux quiz d'un cours ; l'accès apprenant reste ouvert à tous les comptes inscrits.
- Les quiz adaptatifs utilisent les dernières tentatives des apprenants par quiz, puis une moyenne pondérée également entre apprenants. Une notion n'est ciblée comme faiblesse collective qu'à partir du minimum configuré (3 apprenants par défaut) et sous 60 % de réussite par défaut.
- Les cartes mémoire ont un calendrier individuel de répétition espacée (algorithme SM-2 simplifié). Les cartes et leurs réponses sont stockées dans la base du projet.
- Les mots de passe des salles BigBlueButton sont chiffrés en AES-GCM en base. En production, une clé `BBB_ENCRYPTION_KEY` dédiée est exigée pour protéger les secrets de réunion, même si le serveur BBB est activé plus tard.
- Les migrations de schéma sont gérées par Alembic (`0001_initial`, `0002_durable_jobs_auth_limits`, `0003_multi_document_chat`). La révision 0003 ajoute uniquement les tables de conversations et de messages ; elle ne renomme ni ne supprime les tables métier SOCRA. Une base legacy non versionnée est vérifiée avant d'être inscrite à la révision initiale puis mise à niveau ; les colonnes manquantes d'une ancienne table provoquent un arrêt explicite.

## 8. Vérifications effectuées dans l'environnement de préparation

| Vérification | Résultat |
|---|---|
| Compilation syntaxique Python (`compileall`) | Réussie |
| Suite `pytest` (unitaire + API + SIGEC + migrations + multi-documents + adaptateur Ollama simulé) | 36 tests réussis |
| Import de l'application FastAPI | Réussi |
| Démarrage FastAPI + SQLite de test | Réussi |
| `/health` avec DB SQLite | Réussi ; PostgreSQL/pgvector non présents dans ce test |
| Connexion admin + émission JWT | Réussie |
| Création et lecture d'un cours | Réussie |
| Partage enseignant éditeur et listing de cours | Réussi |
| Import PDF réel (extraction de 8 pages), indexation vectorielle avec embeddings de test | Réussi |
| Note privée, confidentialité inter-apprenants | Réussies |
| Génération de leçon/tuteur/fiche avec modèle IA simulé puis publication | Réussies (la sortie LLM réelle n'a pas été testée) |
| Test automatisé du parcours API PDF → RAG → SOCRA → quiz → progression | Réussi avec faux client Ollama déterministe |
| SOCRA AI Engine : rejet des modes non locaux et du fallback cloud | Réussi |
| Diagnostic matériel et reconnaissance précise des modèles Ollama | Réussi via tests ciblés |
| Endpoint de diagnostic des capacités IA | Réussi via test API |
| Benchmark local lorsque les modèles sont absents : aucune bascule distante | Réussi via test API |
| Quiz adaptatif : agrégation anonymisée des résultats apprenants | Réussi ; une seconde tentative erronée fait remonter la notion fragile |
| Import PDF : refus mauvais format et dépassement taille | Réussi |
| Cartes mémoire : génération, consultation et répétition espacée | Réussi avec faux client Ollama déterministe |
| Administration : indicateurs, journal, rôle et état des comptes | Réussi via tests API |
| Gestion de l'équipe d'un cours | Ajout, liste et retrait testés via API |
| Assistant conversationnel SOCRA | Conversation générale, session liée à plusieurs PDF, filtrage de sources, historique et contrôle propriétaire testés via API |
| Compatibilité des comptes Campus IA | Vérification du hash scrypt Campus et rehash PBKDF2 après connexion réussie testés |
| Migration Alembic : démarrage neuf, base legacy et mise à niveau depuis 0002 | Réussi sous SQLite ; données SOCRA conservées et seules les nouvelles tables de chat ajoutées |
| Seed QCM SIGEC à partir du JSON source | 15 questions ; seuil 80 % ; corrigé masqué avant remise |
| Syntaxe TSX (`App.tsx`, `api.ts`) | Transpilation syntaxique TypeScript réussie ; ce contrôle ne remplace pas `tsc -b` ni `vite build` |
| QCM SIGEC 15 questions, score, refus des réponses dupliquées | Réussi |
| Build Docker / PostgreSQL 17 / Ollama | Non exécuté : Docker indisponible dans l'environnement de préparation |
| Build TypeScript/React et contrôle complet des types | Non exécuté : dépendances React/Lucide non récupérables dans l'environnement de préparation ; seule la syntaxe TSX a été contrôlée |
| Inférence Ollama réelle | Non testée : aucun modèle local démarré ici |
| BigBlueButton réel | Non testé : aucun serveur BBB configuré |
| OpenMAIC complet | Clonage et lancement laissés au script utilisateur ; le serveur dépend du modèle local et de PostgreSQL |

Le détail reproductible des contrôles et des limites d’exécution est dans [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md).

## 9. Arborescence

```text
SOCRA_SIGEC_Local/
├── compose.yaml
├── .env.example
├── openmaic.yml
├── backend/
│   ├── app/                  # API, modèles SQLAlchemy, services RAG/SOCRA/BBB
│   ├── migrations/           # Révisions Alembic
│   ├── tests/                # Tests unitaires et parcours API
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/                 # React + Vite + Nginx
├── database/init/            # extension pgvector et base OpenMAIC
├── scripts/                  # installation, sauvegarde, restauration et contrôle PowerShell
├── docs/                     # analyse, architecture, prompts et ressources
└── vendor/OpenMAIC/          # emplacement cloné par script ; source non incluse
```

## 10. Sécurité et sauvegarde avant mise en production

Le navigateur utilise un cookie de session `HttpOnly`, `SameSite=Strict` et `Secure` en production ; aucun jeton n'est conservé dans `localStorage` ou `sessionStorage`. Le limiteur de connexion stocke ses compteurs dans la base, avec des clés HMAC pour ne pas enregistrer les adresses brutes. La limite par défaut est de 10 tentatives par fenêtre de 15 minutes. Dans Compose, `TRUST_PROXY_HEADERS=true` suppose que le Nginx fourni remplace bien `X-Real-IP` ; ne l'activer que derrière un proxy de confiance. Les en-têtes de sécurité et le journal administrateur sont également activés.

En production, configurer HTTPS, mots de passe et clés aléatoires, clé `BBB_ENCRYPTION_KEY` dédiée, sauvegardes testées, politique de conservation/suppression, authentification institutionnelle, supervision et validation humaine des contenus IA. Ne pas ouvrir PostgreSQL, Ollama ou le port d'administration à Internet.

Sauvegarde de la base depuis PowerShell : `./scripts/Backup-SOCRA-Windows.ps1`. Le script de restauration demande une confirmation : `./scripts/Restore-SOCRA-Windows.ps1 -BackupFile .\backups\socra-AAAA-MM-JJ.sql`. Fais d'abord une restauration d'essai sur une base séparée et protège les fichiers de sauvegarde.

## 11. Résumé des documents et limites fonctionnelles

Le pack PDF explique la philosophie du tuteur SOCRA, l'utilisation d'un assistant ancré dans les documents (exemple NotebookLM) et la mémorisation par cartes de révision. Le cahier SIGEC transforme le mémo de déploiement en une formation de 60 minutes avec exercices et QCM. Le mémo décrit une procédure Ansible/Docker/Jenkins réelle, mais les commandes de déploiement ne sont pas lancées par cette application.

Le résumé détaillé en langage courant est disponible dans [`docs/RESUME_DOCUMENTS_PEDAGOGIQUES.md`](docs/RESUME_DOCUMENTS_PEDAGOGIQUES.md). L'état exact de conformité à tes listes de missions est dans [`docs/MATRICE_CONFORMITE_MISSIONS.md`](docs/MATRICE_CONFORMITE_MISSIONS.md).

À ce stade, les PDF scannés sont pris en charge sous condition de disposer des composants OCR locaux. Les cartes mémoire avec répétition espacée sont disponibles. La génération vidéo locale n'est pas une fonction terminée de ce MVP. NotebookLM est une référence de conception, pas un service requis ni installé par SOCRA. OpenMAIC reste un dépôt externe à récupérer avec le script prévu ; il n'est pas inclus dans le ZIP.
