# SOCRA SIGEC — corrections et renforcement des points A à E

**Version de travail : 26 novembre 2026**  
**Périmètre :** code backend, frontend, migrations et configuration Docker Compose du projet fourni.

## Bilan

Les cinq axes A à E ont été repris dans le code SOCRA. Lors de cet audit correctif initial, 17 tests backend passaient sur SQLite. La fusion ultérieure avec Campus IA ajoute les conversations générales/multi-documents, les contrôles d'identifiants et de provenance, la compatibilité des empreintes scrypt et la migration additive 0003 ; la suite combinée comptait 21 tests à la date de cet audit initial. Après l ajout du moteur IA local, elle compte désormais **36 tests réussis** (voir `TEST_REPORT.md`). Une anomalie a aussi été trouvée pendant la revue du calcul adaptatif : le taux de réussite, déjà exprimé en pourcentage, était comparé après une seconde multiplication par 100. Le calcul est corrigé et un test vérifie désormais précisément le seuil à 60 %.

Cette validation locale n'est pas une recette complète de production. Docker n'est pas disponible dans l'environnement de préparation ; PostgreSQL/pgvector, Ollama réel, Tesseract réel, le navigateur et BigBlueButton n'ont donc pas tous été exercés dans leur configuration finale.

---

## A. Quiz adaptatifs : partir des résultats de la classe

### Ce qui a été corrigé

La génération ne doit pas prendre les performances du professeur connecté comme signal d'adaptation. Le service `course_class_progress()` s'appuie maintenant sur les tentatives des apprenants actifs du cours.

Pour chaque couple apprenant/quiz, seule la tentative la plus récente est retenue. Les taux de réussite sont d'abord calculés par apprenant et par notion, puis moyennés entre apprenants. Chaque apprenant a donc le même poids, même si certains ont davantage de questions ou d'anciennes tentatives. Les comptes inactifs et les comptes qui ne sont pas des apprenants sont exclus.

Une notion est proposée comme point faible collectif seulement lorsque l'échantillon atteint le minimum configuré, fixé à **3 apprenants par défaut**, et que le taux moyen est inférieur au seuil configuré, fixé à **60 % par défaut**. Les notions qui n'ont pas assez de données restent signalées comme échantillon insuffisant ; elles ne sont pas présentées comme des lacunes confirmées.

Le prompt de génération exploite ces notions faibles et reçoit aussi l'information sur les données insuffisantes. La réponse API expose la base d'adaptation utilisée. L'écran du suivi de classe affiche l'état d'échantillonnage.

### Contrôles

- Test d'API : un seul apprenant ne suffit pas à déclarer une faiblesse collective.
- Test d'API : trois apprenants ayant des résultats faibles font remonter la notion dans le ciblage du quiz.
- Test de régression : un taux de 50 % est bien inférieur au seuil de 60 %, et une ancienne tentative parfaite ne remplace pas la tentative la plus récente.

**Limite fonctionnelle :** l'adaptation est collective au niveau du cours. Le système ne produit pas encore un quiz différent et personnalisé pour chaque apprenant.

## B. PDF : ingestion durable hors de la requête HTTP

### Ce qui a été corrigé

L'API ne réalise plus l'extraction PDF ni les appels Ollama pendant la requête d'import. Elle écrit le fichier sur disque par blocs de 1 Mio, calcule son empreinte SHA-256 au fil de la lecture et applique la limite de taille pendant le transfert. La taille maximale reste configurable (`MAX_UPLOAD_MB`, 30 Mio par défaut). Le nom, l'extension et la signature du contenu sont vérifiés.

Après enregistrement, l'endpoint répond **HTTP 202 Accepted** et crée un travail persistant dans `document_ingestion_jobs`. Le service `document-worker`, séparé du processus API dans Compose, prend les tâches en charge. Il extrait le texte, lance l'OCR local pour les pages scannées lorsque Tesseract et les langues `fra`/`eng` sont disponibles, découpe le contenu et calcule les embeddings par lots de 32.

Les tâches ont un état, un compteur d'essais, un maximum d'essais et un message d'erreur. Les erreurs temporaires peuvent être retentées ; les tâches bloquées en état `running` depuis plus de 30 minutes peuvent être récupérées. Sur PostgreSQL, le worker utilise `FOR UPDATE SKIP LOCKED` pour éviter que plusieurs workers prennent la même tâche. Une contrainte partielle empêche deux tâches actives simultanées pour un même document.

Nouvelles routes :

- `POST /api/v1/courses/{course_id}/documents` : dépôt et mise en file d'attente, réponse 202.
- `GET /api/v1/courses/{course_id}/documents/{document_id}/status` : état du document et de sa dernière tâche.
- `POST /api/v1/courses/{course_id}/documents/{document_id}/reindex` : demande de réindexation, réponse 202.

Si Ollama n'est pas disponible pour créer les embeddings, le texte extrait est conservé avec l'état `text_extracted_no_embeddings`. Il pourra être réindexé plus tard.

### Contrôles

Le workflow API vérifie la réponse 202, l'existence du travail persistant, le traitement par le worker de test, l'état final et les rejets de mauvais format/dépassement de taille.

**Limites :** le worker charge le PDF en mémoire pendant l'extraction après avoir contrôlé sa taille ; le volume mémoire maximal par tâche dépend donc de `MAX_UPLOAD_MB`. Le service est configuré avec un worker par défaut. Les performances et les reprises doivent encore être observées sur de gros fichiers et sur la base PostgreSQL cible.

## C. RAG : recherche hybride et candidats bornés

### Ce qui a été corrigé

Sur PostgreSQL, les candidats sémantiques sont sélectionnés par pgvector directement dans la base avec une limite SQL ; le corpus complet n'est plus chargé dans Python. La recherche lexicale récupère également une liste limitée de passages. Les deux classements sont fusionnés par **Reciprocal Rank Fusion (RRF)**, ce qui évite de comparer directement des scores issus de méthodes différentes.

Les vecteurs de requête sont contrôlés : dimension attendue, valeurs numériques et absence de `NaN`/infini. Si le modèle d'embedding ou la recherche vectorielle n'est pas disponible, le repli lexical reste utilisable. Dans le mode SQLite de test, le nombre de candidats est plafonné à 500 ; ce mode sert au développement et aux tests, pas à remplacer pgvector en production.

Les métadonnées de provenance (document, page et segment) sont conservées pour les citations.

### Contrôles et limites

Les tests vérifient le classement RRF, la validation des vecteurs et le parcours de recherche sur SQLite avec un client Ollama déterministe. La requête pgvector et l'index HNSW doivent encore être mesurés sur PostgreSQL 17 + pgvector réel, notamment avec un corpus volumineux.

## D. Base de données : migrations Alembic suivies

### Ce qui a été corrigé

Le dépôt contient maintenant deux révisions :

- `0001_initial` : schéma initial du projet ;
- `0002_durable_jobs_auth_limits` : tables des tâches documentaires et des compteurs de limitation de connexion, avec leurs index.

Une base déjà versionnée en `0001_initial` reçoit automatiquement `0002` au démarrage. Une nouvelle base passe par Alembic jusqu'à `head`. Les fichiers de migrations et `alembic.ini` sont maintenant copiés dans l'image Docker backend.

Pour une ancienne base non versionnée, le démarrage crée les tables absentes, vérifie les colonnes attendues, marque explicitement la base à `0001_initial`, puis applique les révisions suivantes. Si une table historique n'a pas les colonnes attendues, l'initialisation s'arrête avec un message indiquant les colonnes manquantes au lieu de prétendre que le schéma est à jour.

### Limites

La révision initiale `0001_initial` utilise encore la métadonnée SQLAlchemy pour installer le schéma de départ. À partir de maintenant, chaque évolution de schéma doit être ajoutée sous forme d'une nouvelle révision Alembic explicite. Les migrations ont été testées sous SQLite ; une sauvegarde et une validation sur une copie de la base PostgreSQL de production restent indispensables avant mise à niveau.

## E. Sécurité : sessions navigateur, limitation de connexion et secrets

### Connexion et cookies

Le frontend n'enregistre plus le JWT dans `localStorage` ou `sessionStorage`. La connexion pose un cookie `socra_access_token` avec `HttpOnly`, `SameSite=Strict`, une durée alignée sur l'expiration du JWT et l'attribut `Secure` en production. Le navigateur ne peut donc pas lire directement ce cookie depuis le JavaScript de l'application. Les requêtes frontend sont envoyées avec les credentials du même site ; la déconnexion supprime le cookie.

Le backend vérifie également l'origine des requêtes mutantes (`POST`, `PUT`, `PATCH`, `DELETE`) lorsqu'elles utilisent le cookie. Les clients scripts peuvent conserver l'authentification Bearer ; le retour du jeton dans le JSON de login reste désactivé par défaut (`RETURN_BEARER_TOKEN=false`).

### Limitation des tentatives

Les compteurs sont stockés dans `login_rate_limit_buckets`, et non dans une variable mémoire d'un seul processus. Les clés de l'adresse IP et de l'adresse e-mail sont hachées par HMAC avec le secret serveur : les valeurs brutes ne sont pas stockées dans cette table. Les valeurs par défaut sont 10 tentatives par fenêtre de 15 minutes.

La réservation d'une tentative se fait par UPSERT conditionnel atomique sur PostgreSQL et SQLite. Une tentative réussie supprime les deux compteurs ; les compteurs anciens sont nettoyés après 48 heures. Pour `X-Real-IP`, `TRUST_PROXY_HEADERS` doit rester désactivé sauf si un reverse proxy de confiance remplace réellement cet en-tête. Le Compose fourni le permet derrière le Nginx frontend qui définit `X-Real-IP`.

### Secrets BigBlueButton et protections HTTP

Les mots de passe des salles BigBlueButton sont chiffrés en AES-GCM dans la base ; les anciennes valeurs en clair sont traitées par la migration au démarrage. En production, définir et sauvegarder une clé `BBB_ENCRYPTION_KEY` dédiée et stable. Le projet ajoute aussi des en-têtes de sécurité HTTP et une politique CSP.

### Points de vigilance

- Le cookie reste un JWT : sa révocation immédiate n'est pas encore gérée par une liste de révocation. La déconnexion supprime le cookie du navigateur, mais un jeton déjà copié ne devient pas invalide avant son expiration.
- Le contrôle d'origine et `SameSite=Strict` réduisent le risque CSRF, sans remplacer une revue sécurité complète de la configuration de déploiement.
- La clé JWT, la clé BBB, les mots de passe PostgreSQL et les autres secrets doivent être remplacés et stockés hors du dépôt.
- N'activer `TRUST_PROXY_HEADERS=true` que derrière un proxy maîtrisé qui écrase l'en-tête reçu du client.

---

## Tests et recette locale

Depuis `backend/` :

```bash
PYTHONPATH=. python -m pytest -q
python -m compileall -q app migrations tests
```

Résultat de l'audit A à E initial : **17 tests réussis**. Après la fusion Campus IA, la suite combinée comptait **21 tests réussis** ; la mise à jour du 28 novembre 2026 la porte à 36 tests ; les nouveaux contrôles couvrent les conversations multi-documents, la confidentialité des sessions, les empreintes scrypt importées et la migration 0002 vers 0003. Le rapport de tests livré donne le relevé actuel et les limites d'exécution.

Les tests couvrent notamment l'authentification, la réservation atomique des tentatives, le chiffrement BBB, les migrations SQLite neuves et anciennes, l'import PDF et sa mise en file, le worker, le RAG/RRF, la progression de classe et le ciblage des quiz, les notes privées, les cartes mémoire, les conversations et l'administration.

| Élément | État réel de validation |
|---|---|
| Backend Python / tests SQLite | Audit initial : 17 tests ; suite combinée après fusion : 21 tests ; mise à jour du 28 novembre 2026 : 36 tests réussis ; compilation syntaxique réussie |
| Frontend TSX | Syntaxe contrôlée ; build React complet non validé |
| Dépendances npm | Installation non terminée dans cet environnement |
| Docker / Compose | YAML analysé ; aucun build ni démarrage de conteneur effectué ici |
| PostgreSQL 17 / pgvector | Non démarrés ici ; requête vectorielle à tester sur la cible |
| Ollama réel | Non testé ; client déterministe simulé dans les tests |
| Tesseract réel / OCR | Code et image configurés ; langues et extraction réelles à vérifier sur cible |
| BigBlueButton / OpenMAIC | Services externes ou clonage optionnel non exécutés |

## Mise en route après récupération

1. Copier `.env.example` vers `.env` et remplacer tous les secrets `CHANGE_ME`.
2. Vérifier que Docker Desktop est démarré.
3. Lancer `docker compose config`, puis `docker compose up -d --build`.
4. Contrôler `docker compose ps`, `http://localhost:8080` et `http://localhost:8000/health`.
5. Importer un PDF et consulter sa route `/status` jusqu'à `indexed` ou `text_extracted_no_embeddings`.
6. Tester les quiz avec au moins trois comptes apprenants pour vérifier l'adaptation collective.
7. Avant d'utiliser une base existante, effectuer une sauvegarde et tester la migration sur une copie.

**Conclusion :** les corrections A à E sont implémentées au niveau du code et couvertes par les tests locaux. La livraison est renforcée, mais elle ne doit pas être annoncée comme certifiée pour la production tant que la recette PostgreSQL, Docker, Ollama, frontend et les services externes n'a pas été menée sur l'environnement réel.
