# Mode opératoire — utiliser SOCRA et SIGEC dans OpenMAIC

## 1. Préparer les sources

- Joindre `sources/Cahier_pedagogique_SIGEC.docx` comme source principale.
- Garder `sources/memo_deploiement_nouveau_site.docx` comme pièce de référence si le formateur a besoin de retrouver le mémo original. Le cahier est déjà anonymisé ; préférer ses valeurs fictives pour les exercices.
- Garder `Metaprompt_SOCRA_V3_original.txt` comme version intégrale de référence.

## 2. Générer la classe

1. Ouvrir OpenMAIC à `http://localhost:3000` après son démarrage.
2. Dans l'espace de création de cours, importer le cahier SIGEC ou utiliser sa version texte.
3. Coller `PROMPT_GENERATION_COURS_SIGEC_FR.md` dans la demande de cours.
4. Sélectionner le français et un modèle prenant en charge les fonctions utilisées par la conversation en classe.
5. Examiner le plan proposé avant de lancer la génération complète ; vérifier qu'il comporte exactement les 12 séquences et totalise 60 minutes.

## 3. Régler SOCRA comme professeur principal

- Si l'édition de la persona du professeur est accessible dans l'interface, copier `SOCRA_PERSONA_OPENMAIC_FR.md` dans la description/persona du professeur.
- Sinon, intégrer cette persona dans la consigne de génération de classe. Elle doit influencer le professeur, pas remplacer les données du cahier.
- Garder le professeur principal centré sur le questionnement, un seul indice à la fois et la reformulation.
- Le rôle de l'assistant pédagogique consiste à rappeler les repères de page, les distinctions de preuve et les limites du scénario.
- Les camarades virtuels peuvent poser des questions et formuler des réponses imparfaites, mais ne doivent ni révéler le corrigé ni inventer des étapes d'exploitation.

## 4. Vérifier la classe générée avant diffusion

Checklist formateur :

- [ ] Les 12 diapositives existent et leurs durées totalisent 60 minutes.
- [ ] Les trois exercices A, B et C ont une consigne et un corrigé.
- [ ] Le QCM contient 15 questions, trois choix chacune et une réponse unique.
- [ ] Les réponses du QCM ne sont pas visibles avant la remise.
- [ ] Les cinq contrôles pratiques et le seuil pilote 12/15 sont présents.
- [ ] `site-demo`, `Centre Démo`, `CEC-DEMO`, `192.0.2.40`, `lab-user`, le domaine `.example.invalid` et les marqueurs de secret restent fictifs.
- [ ] `FORCE_UPDATE` est traité comme une information de figure, pas comme un comportement confirmé.
- [ ] Le scénario s'arrête pour `UNREACHABLE` et `prod`.
- [ ] Les interactions présentées comme jouables le sont réellement dans l'interface ; sinon, elles sont clairement marquées comme consignes textuelles.

## 5. Limite fonctionnelle

Le présent kit n'ajoute pas de nouveau type d'agent au code OpenMAIC et ne modifie pas son moteur. Il transmet SOCRA par une persona et une consigne pédagogiques propres au cours. Pour faire de SOCRA une fonctionnalité globale toujours active (profil persistant, commandes natives, mémoire inter-cours, compteur de points persistant), il faudra développer et tester une extension dans le dépôt OpenMAIC réel.
