# Analyse des sources reçues et périmètre d'implémentation

## 1. Inventaire des fichiers reçus

### 1.1 `OpenMAIC_Windows_SOCRA_SIGEC.zip`

Archive valide (contrôle `unzip -t` et empreintes SHA-256 du manifeste concordants). Elle contient 26 éléments environ, répartis comme suit :

- `README_INSTALLATION_WINDOWS_FR.md`, `VALIDATION_REPORT.md` : notice de kit d'installation Windows et rapport de validation du kit ;
- `scripts/Install-OpenMAIC-Windows.ps1`, `Test-OpenMAIC-Windows.ps1`, `Start-OpenMAIC-Windows.ps1` : scripts PowerShell ;
- `config/openmaic.yml`, `config/env.local.example`, `database/create-openmaic.sql` : exemples de configuration et SQL ;
- `integration/PROMPT_GENERATION_COURS_SIGEC_FR.md`, `SOCRA_PERSONA_OPENMAIC_FR.md`, `WORKFLOW_INTEGRATION_SOCRA_SIGEC_FR.md`, `SIGEC_QCM_15_corrige.json`, `Metaprompt_SOCRA_V3_original.txt` : prompts pédagogiques et QCM ;
- `sources/` : le cahier pédagogique, le mémo de déploiement et un ZIP imbriqué `Pack Tuteur IA`.

**Constat important :** le ZIP fourni n'est pas le code source complet d'OpenMAIC. Le README du kit prévoit de récupérer le dépôt officiel en ligne. Le présent projet place donc le code OpenMAIC dans `vendor/OpenMAIC` seulement après exécution du script de clonage.

### 1.2 ZIP imbriqué `Pack Tuteur IA`

Le pack contient quatre PDF :

- `Lisez-moi.pdf` ;
- `Livre1_SOCRA_Tuteur_IA_Universel_.pdf` ;
- `Bonus 1 Guide NotebookLM Apprenants.pdf` ;
- `Bonus2_Guide_Flashcards_IA_.pdf`.

Il contient aussi deux MP4 : `Vidéo installation tuteur Socra.mp4` (environ 4 min 50 s) et `Bonus 3 Salle immersive.mp4` (environ 6 min 16 s), ainsi qu'un ZIP de méta-prompt SOCRA V3. Les métadonnées et les images-clés des vidéos ont été examinées ; les pistes audio n'ont pas été transcrites.

Synthèse pédagogique des PDF et prompts : SOCRA privilégie l'apprentissage actif, les questions graduées, une question à la fois, la reformulation par l'apprenant, le feedback bienveillant, la détection des blocages et la remédiation à partir des erreurs. Les modes décrits incluent le dialogue socratique, Feynman, entraînement/examen, coach de compétences et travail sur les erreurs. Le guide NotebookLM insiste sur l'ancrage dans les sources ; le guide Flashcards couvre la mémorisation espacée. Les offres/prix/comparatifs d'outils du guide ne sont pas intégrés comme faits actuels dans le code.

Les vidéos montrent respectivement l'utilisation du prompt SOCRA dans un assistant conversationnel et la génération d'une classe immersive OpenMAIC avec professeur/agents et scènes de cours. Cela éclaire les usages visés, mais ne constitue pas la preuve que ces fonctions soient installées dans ce dépôt.

### 1.3 `Cahier_pedagogique_SIGEC.docx`

Document de 17 pages. Il définit une formation pilote de 60 minutes, en 12 diapositives, pour techniciens, administrateurs et ingénieurs intermédiaires. Il comprend trois exercices corrigés, quinze QCM à réponse unique et cinq contrôles pratiques. Le seuil pilote proposé est 12/15 plus les cinq contrôles pratiques. Les données de laboratoire sont fictives : alias `site-demo`, site Centre Démo, CEC-DEMO, IP de documentation `192.0.2.40`, utilisateur `lab-user`, marqueurs de secrets et domaine `.example.invalid`.

Le cahier demande explicitement de distinguer le texte du mémo, les observations des figures, les compléments pédagogiques et les éléments à vérifier. Il précise notamment que `FORCE_UPDATE` apparaît sur la figure 7 avec une aide, mais n'est pas décrit dans le tableau 4 : son comportement réel reste à confirmer. Le QCM et son corrigé fournis ont été chargés tels quels dans le cours pilote ; le seuil du quiz préchargé est 80 %.

### 1.4 `memo_deploiement_nouveau_site.docx`

Document de 6 pages qui décrit le déploiement réel d'un nouveau site : préparation de la VM et du client WireGuard, ajout dans Ansible, test `ansible -m ping`, copie conditionnelle des images Docker disponibles vers `~/services/docker-images`, puis lancement du pipeline Jenkins de SIGEC et paramétrage de l'environnement. Il précise qu'une validation est demandée pour `prod`.

Ce document est une source d'information, pas une autorisation d'exécuter des opérations sur une infrastructure. Aucune connexion SSH, commande Ansible réelle ou exécution Jenkins n'est créée par ce projet. Le cours pilote doit rester simulé avec les valeurs fictives du cahier.

### 1.5 `tu.docx`

Le document contient une seule commande PowerShell appelant `Downloads\\Installer-OpenMAIC-Windows.ps1`. Ce fichier ne constitue pas à lui seul le script d'installation ; le kit ZIP contient des scripts distincts nommés `Install-OpenMAIC-Windows.ps1`, `Test-OpenMAIC-Windows.ps1` et `Start-OpenMAIC-Windows.ps1`. Le projet livré apporte ses propres scripts `Install-SOCRA-Windows.ps1` et `Clone-OpenMAIC-Windows.ps1`.

## 2. Conclusion sur l'architecture

OpenMAIC est conservé comme moteur de génération de classes et de scènes de cours. Le projet compagnon développe ce que le prompt/kit SOCRA ne fournit pas de manière persistante : comptes applicatifs et rôles, cours versionnés, stockage des documents, index RAG, notes privées par apprenant, historique des sessions SOCRA, quiz et tentatives, indicateurs de maîtrise, journal d'audit et passerelle BigBlueButton.

Composants ciblés : PostgreSQL 17 + pgvector ; FastAPI/SQLAlchemy ; Ollama avec `qwen3:8b` et `nomic-embed-text` ; React/Vite/Nginx ; OpenMAIC v1.5.0 optionnel ; BigBlueButton sur serveur séparé.

## 3. Modèle de données proposé (à valider)

Aucun MCD ou diagramme entité-association n'a été fourni parmi les fichiers accessibles. Les entités SQLAlchemy du projet sont donc une **proposition de MCD logique déduite du périmètre**, et non une traduction fidèle d'un MCD source :

- `users` : comptes et rôle (`admin`, `teacher`, `student`) ;
- `courses` : cours et numéro de version ;
- `course_members` : responsabilité éditoriale ou de relecture ;
- `course_documents` et `document_chunks` : PDF et segments/embeddings ;
- `lessons` : contenu généré, versionné, en brouillon ou publié ;
- `learner_notes` : notes privées propres à chaque apprenant et cours ;
- `quizzes`, `quiz_questions`, `quiz_attempts`, `quiz_answers` : évaluations et corrections ;
- `tutor_sessions`, `tutor_messages` : conversations SOCRA et citations ;
- `mastery_events` : points/événements de maîtrise ;
- `virtual_meetings` : salles BigBlueButton ;
- `audit_logs` : traces des changements.

Le schéma doit être revu dès réception du MCD de l'équipe, notamment pour les classes/groupes, inscriptions, matières, séances, calendrier, présence et droits institutionnels, absents des sources disponibles.

## 4. Mapping des missions du groupe

| Mission communiquée | Livraison dans ce projet | Limite ou condition |
|---|---|---|
| Traduire le MCD en base | Modèles SQLAlchemy PostgreSQL avec pgvector et relations | Pas de MCD source : modèle proposé en attendant le diagramme officiel |
| Couche IA RAG | Extraction PDF, OCR local optionnel, segmentation, embeddings Ollama, file de traitement persistante et recherche hybride/citations | OCR réel et recherche pgvector à valider sur la machine cible |
| Couche IA socratique | Persona SOCRA, historique conversationnel, notes privées, erreurs récentes | Inference locale à valider avec le matériel et le modèle |
| Générer contenus | Endpoint de génération de leçon et de fiche de révision personnalisée ; QCM SIGEC de référence | Génération IA non exécutée dans l'environnement de préparation |
| Quiz/score | QCM, réponse masquée, correction après remise, score %, sujets fragiles et points de maîtrise | La pondération PM doit être approuvée par l'équipe pédagogique |
| Backend / frontend | API FastAPI et interface React pour documents, leçons, SOCRA, quiz et salles | Build React non vérifié faute d'installation npm |
| Collaboration | Rôles, membres éditeurs/relecteurs, versions optimistes, audit | Pas encore d'approbation en plusieurs étapes ni de groupes d'élèves |
| BigBlueButton | Client API serveur `create` et `join` avec signature checksum | Serveur BBB et TLS à installer/configurer séparément |
| OpenMAIC | Config local Ollama, profil Docker optionnel, prompt d'intégration SOCRA | Code source à cloner ; identité OpenMAIC non synchronisée avec comptes SOCRA |
| Tests et déploiement | Scripts Windows, compose, healthcheck et tests API SQLite | Docker, PG17, modèle IA et BBB non disponibles pour test d'exécution ici |

## 5. Sécurité d'exploitation

Les sources SIGEC contiennent des chemins, variables et commandes d'infrastructure. Elles sont conservées comme corpus pédagogique ; aucune action DevOps réelle n'est automatisée. Les données d'exercice doivent rester fictives. Les mots de passe d'infrastructure ne doivent jamais être mis dans les PDF publics ni les prompts. Le service est lié par défaut à `127.0.0.1`; le passage à `0.0.0.0` ne doit se faire que sur un réseau local maîtrisé et après réglage du pare-feu.
