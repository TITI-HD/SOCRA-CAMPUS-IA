# Résumé simple des documents pédagogiques SOCRA et SIGEC

Ce document explique, en langage courant, ce que contiennent les PDF du pack SOCRA et les documents SIGEC qui les accompagnent.

## 1. Les quatre PDF du pack SOCRA

### `Lisez-moi.pdf` — Par où commencer ?

C'est le mode d'emploi du pack. Il explique dans quel ordre utiliser les ressources : regarder la vidéo d'installation, lire les bases de SOCRA, copier le méta-prompt dans un assistant IA, utiliser le guide NotebookLM pour comprendre des cours longs, puis créer des cartes de révision. Il présente aussi la vidéo de classe immersive. En clair, ce PDF sert de panneau indicateur : il explique à quoi sert chaque fichier et comment les utiliser ensemble.

### `Livre1_SOCRA_Tuteur_IA_Universel_.pdf` — Comment doit se comporter SOCRA ?

Ce livre présente SOCRA comme un professeur particulier qui aide l'élève à trouver lui-même les réponses, au lieu de lui donner immédiatement la solution. Il commence par comprendre le besoin et le niveau de l'apprenant, puis adapte sa manière d'enseigner.

Le document décrit neuf modes pédagogiques, par exemple le questionnement socratique, l'explication avec la méthode Feynman, la préparation aux examens, le coaching et le travail sur les erreurs. Il présente aussi des techniques d'apprentissage actif, des niveaux de difficulté inspirés de Bloom, des indices progressifs pour aider l'élève lorsqu'il bloque, ainsi que des points, niveaux et badges pour encourager les progrès.

En résumé : SOCRA doit faire réfléchir l'élève, repérer ce qu'il ne comprend pas, lui donner des indices adaptés et l'aider à devenir progressivement autonome.

### `Bonus 1 Guide NotebookLM Apprenants.pdf` — Comment apprendre à partir de ses documents ?

Ce guide montre comment déposer ses cours et ses notes dans un espace d'étude, puis poser des questions sur ces documents. L'outil décrit dans le PDF peut résumer les fichiers, répondre à des questions en renvoyant vers les passages utilisés, créer des fiches, des guides d'étude, des chronologies et des supports audio.

Le guide conseille de poser des questions précises, de demander des explications avec des exemples, de comparer plusieurs documents et de vérifier les réponses importantes dans le texte d'origine. Il insiste sur une idée essentielle : l'IA peut aider à étudier, mais l'élève doit garder son esprit critique et vérifier les informations.

En résumé : ce PDF donne le modèle d'un assistant qui connaît le corpus fourni par l'enseignant et qui aide l'élève à explorer ce contenu plutôt qu'à chercher des réponses au hasard.

### `Bonus2_Guide_Flashcards_IA_.pdf` — Comment retenir les cours plus longtemps ?

Ce guide explique les cartes mémoire, aussi appelées flashcards. Une carte contient généralement une question d'un côté et la réponse de l'autre. L'élève essaie de répondre sans regarder, puis vérifie.

Le document recommande de revoir les cartes à plusieurs moments espacés, plutôt que de relire tout le cours une seule fois. Il compare plusieurs outils de création de cartes et propose des exemples de consignes pour transformer un cours, un PDF ou des erreurs fréquentes en questions de révision.

En résumé : après avoir compris une leçon avec SOCRA, l'élève pourrait transformer les notions importantes et ses erreurs en petites cartes à revoir régulièrement.

**Précaution :** les noms, tarifs et limites des outils tiers cités dans ce guide peuvent changer. Ils ne doivent pas être considérés comme des informations commerciales vérifiées aujourd'hui.

## 2. Les deux documents SIGEC qui accompagnent le pack

### `Cahier_pedagogique_SIGEC.docx` — Comment former les techniciens au déploiement SIGEC ?

Ce cahier prépare une formation à distance de 60 minutes destinée à des techniciens, administrateurs et ingénieurs de niveau intermédiaire. La formation est organisée en 12 diapositives. Elle apprend à préparer une machine cible dans Ansible, à vérifier la connexion, à décider s'il faut copier des images Docker, puis à simuler le lancement du déploiement SIGEC dans Jenkins.

Le cahier comprend trois exercices corrigés, quinze questions de QCM et cinq contrôles pratiques. Le seuil proposé est de 12 bonnes réponses sur 15, avec réussite des cinq contrôles pratiques. Les données utilisées dans les exercices sont fictives : elles servent à apprendre sans exposer les informations réelles d'un site.

Le cahier demande aussi de distinguer ce qui est écrit dans le mémo, ce qui est seulement visible sur une capture d'écran et ce qui reste à vérifier. Exemple important : `FORCE_UPDATE` apparaît sur une figure avec une aide explicative, mais n'est pas décrit dans le tableau des paramètres. Son effet réel doit donc être confirmé auprès du responsable du pipeline.

### `memo_deploiement_nouveau_site.docx` — Quelles sont les étapes du déploiement réel ?

Ce mémo décrit la procédure technique de déploiement d'un nouveau site. Il faut d'abord préparer la machine virtuelle et son accès VPN WireGuard, puis déclarer cette machine dans Ansible avec un alias et ses variables. On teste ensuite la connexion. Si les images Docker nécessaires sont déjà disponibles localement, on peut les copier sur la machine cible. Enfin, une personne autorisée se connecte à Jenkins, choisit le pipeline correspondant et renseigne les paramètres du déploiement.

Le mémo indique que SIGEC est la première application à installer dans le scénario présenté et qu'un déploiement en production demande une validation. Ce document décrit une procédure d'exploitation : le projet SOCRA ne doit pas lancer ces commandes sur l'infrastructure réelle sans autorisation et configuration spécifiques.

## 3. Les deux vidéos

- **Vidéo d'installation du tuteur SOCRA :** elle montre comment récupérer le méta-prompt et le coller dans un assistant IA pour démarrer une première conversation.
- **Vidéo « Salle immersive » :** elle illustre l'idée d'une classe virtuelle avec un enseignant ou des intervenants IA. C'est une démonstration du concept pédagogique, pas une preuve que le serveur de classe est déjà installé dans ce projet.

## 4. Ce que tout cela signifie pour la plateforme à construire

Le fonctionnement visé peut se résumer ainsi :

1. L'enseignant ajoute le PDF de son cours.
2. La plateforme extrait le texte, le découpe en passages et les indexe pour pouvoir les retrouver.
3. Elle aide le responsable à produire une leçon à partir de ces passages ; la leçon doit être relue avant publication.
4. L'élève consulte la leçon et pose ses questions à SOCRA. Le tuteur s'appuie sur le cours, les notes personnelles et les erreurs déjà commises.
5. Des quiz servent à vérifier ce que l'élève a compris. Les résultats permettent de repérer les notions à retravailler.
6. Des classes virtuelles peuvent être ouvertes avec BigBlueButton si un serveur BBB est disponible et configuré.

Le projet livré comprend l'import PDF avec traitement différé par worker, une option OCR local pour les PDF scannés, le RAG hybride, le tuteur socratique, les leçons, les quiz adaptatifs au niveau collectif, les cartes mémoire avec répétition espacée et l'appel API à BigBlueButton. L'OCR réel dépend de Tesseract et de ses langues ; le serveur BBB et la génération vidéo locale ne sont pas installés automatiquement. NotebookLM reste une source d'inspiration fonctionnelle : le projet SOCRA ne dépend pas du service NotebookLM et ne l'installe pas.

## 5. L'idée centrale en une phrase

L'objectif est de transformer les documents de l'enseignant en un parcours d'apprentissage personnalisé : l'élève apprend avec ses cours, s'entraîne avec des questions, reçoit des indices au lieu de réponses toutes faites, et revoit surtout les notions sur lesquelles il a fait des erreurs.
