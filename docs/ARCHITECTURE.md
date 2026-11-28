# Architecture et modèle logique SOCRA SIGEC

```mermaid
graph TD
  UI[Frontend React / Nginx] --> API[FastAPI]
  API --> DB[(PostgreSQL 17 + pgvector)]
  API --> ENGINE[SOCRA AI Engine / fournisseur local]
  ENGINE --> OLL[Ollama local]
  UI --> BBB[BigBlueButton via API serveur]
  UI --> OM[OpenMAIC / Next.js optionnel]
  OM --> DB2[(Base OpenMAIC sur PostgreSQL)]
  OM --> OLL
  PDF[PDF déposé] --> API
  API --> FILE[(Volume fichiers partagé)]
  API --> JOB[(document_ingestion_jobs)]
  JOB --> WORKER[Worker d'ingestion séparé]
  WORKER --> FILE
  WORKER --> ENGINE
  WORKER --> DB
  DB --> RAG[Recherche hybride pgvector + lexicale / RRF]
  RAG --> SOC[SOCRA socratique]
  RAG --> LES[Leçons et quiz]
  NOTES[Notes personnelles] --> SOC
  ERR[Résultats des apprenants] --> ADAPT[Adaptation collective des quiz]
  ADAPT --> LES
```

## Relations essentielles

```mermaid
erDiagram
  USERS ||--o{ COURSES : cree
  COURSES ||--o{ COURSE_MEMBERS : partage
  USERS ||--o{ COURSE_MEMBERS : contribue
  COURSES ||--o{ COURSE_DOCUMENTS : contient
  COURSE_DOCUMENTS ||--o{ DOCUMENT_CHUNKS : decoupe
  COURSE_DOCUMENTS ||--o{ DOCUMENT_INGESTION_JOBS : traite
  COURSES ||--o{ LESSONS : produit
  COURSES ||--o{ LEARNER_NOTES : personnalise
  USERS ||--o{ LEARNER_NOTES : redige
  COURSES ||--o{ QUIZZES : evalue
  QUIZZES ||--o{ QUIZ_QUESTIONS : contient
  QUIZZES ||--o{ QUIZ_ATTEMPTS : tente
  USERS ||--o{ QUIZ_ATTEMPTS : effectue
  QUIZ_ATTEMPTS ||--o{ QUIZ_ANSWERS : detaille
  QUIZ_QUESTIONS ||--o{ QUIZ_ANSWERS : concerne
  COURSES ||--o{ TUTOR_SESSIONS : supporte
  TUTOR_SESSIONS ||--o{ TUTOR_MESSAGES : contient
  COURSES ||--o{ MASTERY_EVENTS : suit
  COURSES ||--o{ VIRTUAL_MEETINGS : planifie
  USERS ||--o{ STUDY_CHAT_SESSIONS : possede
  COURSES o|--o{ STUDY_CHAT_SESSIONS : contexte_optionnel
  STUDY_CHAT_SESSIONS ||--o{ STUDY_CHAT_MESSAGES : contient
  LOGIN_RATE_LIMIT_BUCKETS }o--|| USERS : limite_par_hmac
```

## Flux d'ingestion documentaire

1. L'API vérifie l'accès au cours, l'extension, la signature PDF et la taille.
2. Le fichier est écrit par blocs dans le volume partagé et identifié par SHA-256.
3. L'API enregistre le document et une tâche persistante, puis répond `202 Accepted`.
4. `document-worker` réserve une tâche dans la base, extrait le texte et lance l'OCR si nécessaire.
5. Le worker découpe le texte, calcule les embeddings par lots et enregistre les passages/citations.
6. Le statut du document et de la tâche est consultable via l'endpoint `/status`.

## Règles métier principales

- Une note est privée : sa lecture est filtrée par `student_id`.
- Un PDF est conservé avec son empreinte SHA-256 ; les doublons connus d'un même cours sont refusés.
- Les jobs d'ingestion sont persistants, limités à une tâche active par document et retentés suivant leur configuration.
- Chaque passage vectoriel contient le document, la page et l'index du segment pour restituer la provenance.
- Le RAG fusionne le classement sémantique pgvector et le classement lexical par RRF. Le top-k est limité côté SQL PostgreSQL.
- Les leçons générées sont des brouillons ; toute édition incrémente `version` et remet la leçon en brouillon.
- Les quiz ne révèlent ni l'index correct ni l'explication avant soumission.
- L'adaptation collective retient la dernière tentative par apprenant et par quiz, puis donne le même poids à chaque apprenant. Le minimum d'échantillon est configurable.
- Les conversations libres (`StudyChatSession` / `StudyChatMessage`) sont distinctes du tuteur socratique (`TutorSession` / `TutorMessage`). Elles peuvent être générales ou attachées à un cours ; une session peut sélectionner plusieurs `CourseDocument` du même cours.
- Le filtre multi-documents est appliqué directement dans les requêtes de recherche SQL, après validation serveur de chaque identifiant dans le cours autorisé.
- Les requêtes BigBlueButton sont signées côté serveur ; les secrets ne sont pas envoyés au navigateur.
- L'authentification navigateur utilise un cookie HttpOnly ; les scripts/API peuvent utiliser Bearer si configuré.
- Les compteurs de limitation de connexion sont persistés en base et identifiés par HMAC.
- Les PDF d'entraînement SIGEC restent un corpus de formation. Aucun job Ansible, SSH ou Jenkins ne s'exécute.

## Migrations

Alembic suit les révisions `0001_initial`, `0002_durable_jobs_auth_limits`, puis `0003_multi_document_chat`. La révision 0003 est additive : elle crée seulement `study_chat_sessions`, `study_chat_messages` et leurs index. Une base non versionnée est adoptée en vérifiant les colonnes existantes avant d'inscrire la révision initiale et d'appliquer les révisions suivantes. Toute évolution future de schéma doit faire l'objet d'une nouvelle révision Alembic explicite.

## Assistant conversationnel multi-documents

L'API `/api/v1/chat` gère la création, la consultation, l'envoi et la suppression des conversations privées. Un cours peut être renseigné comme contexte ; les documents sélectionnés doivent appartenir à ce cours. Le backend réutilise `retrieve_chunks` et les identifiants UUID de SOCRA, et conserve les sources par message assistant. Les étudiants gardent les permissions de consultation définies par le routeur des cours. L'assistant libre ne remplace pas le tuteur SOCRA et ne modifie ni ses sessions ni son historique.

Les tables Campus `ChatSession` et `ChatMessage` ne sont pas copiées avec leurs clés entières : elles sont adaptées aux nouvelles tables UUID `StudyChatSession` / `StudyChatMessage`. Les autres modèles Campus qui n'ont pas d'équivalent direct ne sont pas importés automatiquement.

## Moteur IA local et mesure des capacités

Les routeurs et services métier utilisent une façade `OllamaClient`, reliée au `SOCRAAIEngine`. Cette couche impose `AI_MODE=local`, `AI_PROVIDER=ollama`, `CHAT_PROVIDER=ollama`, `EMBEDDING_PROVIDER=ollama` et `AI_CLOUD_FALLBACK=false`. L adaptateur actuel est `LocalOllamaProvider`. Le diagnostic matériel et le benchmark sont exposés par `/api/v1/ai/diagnostics` et `/api/v1/ai/benchmark`. Le contrat fournisseur commun est décrit dans `backend/app/services/ai_providers/base.py`. Les adaptateurs API ne sont pas activés dans cette version. Voir `docs/AI_ENGINE_LOCAL.md`.
