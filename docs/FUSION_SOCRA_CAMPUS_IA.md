# Fusion SOCRA + Campus IA — décisions techniques et conservation des données

Date : 26 novembre 2026

## 1. Décision d'architecture

SOCRA reste le projet racine. Il conserve ses identifiants UUID, son ORM SQLAlchemy synchrone, ses routes `/api/v1`, ses cookies de session HttpOnly, son worker documentaire persistant, ses migrations Alembic et son interface React/TypeScript.

Campus IA n'est pas copié comme une deuxième application. Ses fonctionnalités utiles sont adaptées au modèle SOCRA. Cela évite de maintenir deux systèmes d'authentification, deux schémas `users/courses`, deux configurations Docker et deux conventions d'identifiants.

## 2. Correspondance des modèles

| Campus IA | Cible SOCRA | Décision |
|---|---|---|
| `User` (id entier) | `User` (UUID) | Modèle SOCRA conservé. Les comptes importés nécessitent une table de correspondance d'identifiants ; le ZIP Campus ne contient pas de dump de production. |
| `Course` (id entier) | `Course` (UUID) | Modèle SOCRA conservé ; ne pas copier directement les identifiants entiers. |
| `Module` | `Lesson` / organisation de cours | Pas de conversion automatique : les concepts et champs ne sont pas équivalents à 1:1. Une migration de données devra choisir comment préserver ordre, contenu et états de publication. |
| `Material` | `CourseDocument` | SOCRA demeure le référentiel documentaire. Les chemins de stockage et les fichiers doivent être migrés avec une table de correspondance. |
| `KnowledgeChunk` | `DocumentChunk` | Le contenu, la page, l'ordre et les embeddings sont conservés dans le schéma SOCRA ; la recherche hybride SOCRA est utilisée. |
| `ChatSession` | `StudyChatSession` | Nouvelle entité SOCRA : conversation générale (`course_id` null) ou liée à un cours ; peut limiter la recherche à plusieurs documents sélectionnés. |
| `ChatMessage` | `StudyChatMessage` | Nouvelle entité SOCRA : historique ordonné et références de sources par réponse. |
| `SocraticSession` / `SocraticMessage` | `TutorSession` / `TutorMessage` | Le tuteur socratique SOCRA est conservé. Il reste distinct de l'assistant conversationnel libre. |
| `Enrollment` | Aucun équivalent direct dans le schéma SOCRA actuel | Ne pas le convertir en `CourseMember` : ce dernier représente des permissions d'enseignant (éditeur/relecteur), pas une inscription d'apprenant. |
| `BBBRoom` / `BBBRecording` | `Meeting` / intégration BBB | Les salles SOCRA sont conservées. Les mots de passe Campus en clair et les enregistrements nécessitent une migration spécifique et une vérification des URL/permissions. |
| `AIGenerationLog` | `AuditLog` (événements minimaux) | SOCRA journalise les actions et métadonnées utiles, sans dupliquer systématiquement tous les prompts et réponses, afin de limiter l'exposition des échanges privés. |

## 3. Authentification et rôles

Une seule session navigateur est utilisée : le cookie SOCRA `socra_access_token` (HttpOnly, SameSite=Strict), avec la compatibilité Bearer existante pour les scripts et clients API. Le frontend ne réintroduit pas le stockage des jetons dans `localStorage`.

Le vérificateur SOCRA sait également valider les empreintes scrypt produites par Campus IA (ainsi que bcrypt si le paquet optionnel est installé). Après une connexion réussie avec une empreinte héritée, SOCRA la remplace automatiquement par une empreinte PBKDF2 actuelle.

Correspondance de rôles recommandée lors d'une éventuelle importation : `admin` → `admin`, `enseignant` → `teacher`, `etudiant` → `student`. Le rôle `assistant` n'a pas d'équivalent SOCRA exact et doit rester au rôle minimal `student` jusqu'à décision explicite d'un administrateur.

## 4. Documents et RAG

Le pipeline PDF SOCRA est conservé : écriture en flux avec limite de taille, contrôle de signature PDF, SHA-256, extraction paginée, OCR local optionnel, découpage en segments, embeddings par lots, jobs persistants et worker séparé. Le découpage est page par page, conserve le numéro de page et cherche une frontière de phrase/mot autour de 1 200 caractères (recouvrement 180). Le pipeline Campus utilisait `pdfplumber` puis un découpage fixe de 800 caractères, sans OCR ; il n'apportait donc pas de raison de remplacer le pipeline SOCRA. Les éléments réutilisés sont le paramétrage de la taille des lots et la validation stricte du nombre, des dimensions et des valeurs finies des vecteurs.

La recherche Campus uniquement vectorielle n'est pas substituée au moteur SOCRA. SOCRA conserve sa recherche pgvector et lexicale combinée par Reciprocal Rank Fusion. Elle accepte désormais une liste de `document_ids`, après validation de l'appartenance au cours, ce qui permet les discussions multi-documents sans mélange de corpus.

## 5. Migrations et conservation

La migration `0003_multi_document_chat` ajoute uniquement les tables `study_chat_sessions` et `study_chat_messages` et leurs index. Son identifiant est volontairement court (moins de 32 caractères) pour rester compatible avec la colonne `alembic_version.version_num` standard. Elle ne supprime ni ne renomme aucune table SOCRA existante. `0001` et `0002` restent dans la chaîne Alembic.

Conserver impérativement les volumes Docker `postgres_data` et `app_uploads`. Ne pas exécuter `docker compose down -v` pendant la mise à niveau. Faire une sauvegarde de la base avant la première mise à jour. Pour que Compose retrouve les volumes existants, appliquer le nouveau code dans le même dossier de projet et avec le même nom de projet Compose qu'auparavant ; extraire l'archive dans un autre dossier peut créer de nouveaux volumes préfixés différemment. Ne pas remplacer le `.env` existant par `.env.example` : conserver les secrets, les identifiants DB et les paramètres actuels, puis ajouter uniquement les nouvelles variables si nécessaire (`EMBEDDING_BATCH_SIZE`, `CHAT_HISTORY_LIMIT`).

Le ZIP `Campus_IA_final_corrige.zip` contient le code, le schéma SQL initial et une migration SQL, mais pas de sauvegarde de la base PostgreSQL réelle ni les PDF utilisateurs. Il est donc possible d'intégrer le code et de préparer la correspondance des données, mais pas de déclarer importés les anciens comptes, cours, messages ou fichiers d'une instance Campus en production. Pour cette migration de données, il faudra fournir un dump PostgreSQL Campus et son répertoire `storage/pdfs`.

## 6. Docker, modèles et développement Windows

Un seul `compose.yaml` est conservé : celui de SOCRA. Les services PostgreSQL/pgvector, Ollama, backend, worker PDF, frontend et OpenMAIC gardent une seule topologie et des volumes stables.

La configuration Campus `EMBEDDING_BATCH_SIZE` et la préparation des modèles Ollama sont reprises. Le service optionnel `ollama-init` appartient au profil `models` : il télécharge les modèles déclarés dans `.env` sans rendre le démarrage de l'API dépendant d'un accès Internet. Commande :

```powershell
docker compose --profile models run --rm ollama-init
```

Le nouveau `StudyChatPanel` s'intègre dans l'interface SOCRA. Les écrans existants Documents, Leçons, Tuteur SOCRA, Quiz, Flashcards, Classe virtuelle et Administration restent présents.

## 7. Contrôles à effectuer en environnement de déploiement

Les tests automatisés locaux couvrent le backend, les conversations générales, le filtrage multi-documents, la confidentialité des sessions et la compatibilité des empreintes Campus scrypt. Il reste nécessaire de faire un essai de migration sur une copie réelle de la base PostgreSQL/pgvector, de tester les modèles Ollama retenus, le build React, l'exécution Docker et le parcours navigateur complet avant déploiement public.
