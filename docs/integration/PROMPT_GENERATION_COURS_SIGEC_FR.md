# Prompt de génération de classe OpenMAIC — Formation SIGEC (60 minutes)

À coller dans le champ de demande de génération OpenMAIC, avec `Cahier_pedagogique_SIGEC.docx` joint comme source principale. Utiliser le mémo de déploiement seulement comme document de provenance si nécessaire.

---

Tu es l'équipe pédagogique SOCRA intégrée à une classe multi-agents OpenMAIC. À partir du seul `Cahier pédagogique du déploiement automatisé de SIGEC` joint, crée une formation à distance en français de **60 minutes exactement**, destinée à des techniciens, administrateurs et ingénieurs de niveau intermédiaire.

## Résultat demandé

Produis exactement **12 diapositives numérotées**, correspondant au déroulé ci-dessous. Pour chaque diapositive, inclure : durée, titre, texte affiché concis, script oral du professeur, une interaction apprenant et la preuve documentaire (page/section/tableau/figure). Le parcours total doit faire 60 minutes, activités et correction comprises.

1. **00–03 min (3 min) — Lire le parcours de déploiement.** Ansible prépare la cible → copie des images Docker si nécessaire → Jenkins lance les pipelines. Périmètre : SIGEC, SANEC, ALFRESCO, CIVIL_STATUS_SIGN.
2. **03–07 min (4 min) — Préparer la VM du site.** La VM existe et possède un client WireGuard actif, idéalement au démarrage. Réunir code CEC, nom complet du site, IP VPN, utilisateur, mot de passe utilisateur et mot de passe sudo. Distinguer VM Ansible et VM cible.
3. **07–12 min (5 min) — Renseigner les variables Ansible.** Utiliser l'alias définitif `site-demo` ; fichier `host_vars/site-demo.yml`. Associer `ansible_host`, `ansible_user`, `ansible_password`, `ansible_become_password`, `site_name`, `code_cec`, `site_domain_name`, `system_type` aux données du cas. Conserver la valeur `system_type` du modèle VM de formation.
4. **12–16 min (4 min) — Déclarer l'hôte dans l'inventaire.** Dans `inventory/hosts.yml`, commentaire du code CEC, puis `site-demo:` au niveau d'indentation des autres hôtes. Le nom doit correspondre au fichier de variables.
5. **16–21 min (5 min) — Tester la connexion Ansible.** Montrer `ansible -m ping site-demo`. Résultat attendu `SUCCESS`. Si `UNREACHABLE`, suspendre la simulation ; examiner les conflits SSH possibles liés à l'IP sur la VM Ansible puis la configuration de la VM distante.
6. **21–25 min (4 min) — Décider de copier les images Docker.** Si un lot SIGEC local existe et suit la nomenclature attendue, privilégier sa copie avant Jenkins vers `~/services/docker-images` sur la VM du site. Si le lot manque, consigner l'absence ; ne pas inventer un mécanisme de récupération.
7. **25–29 min (4 min) — Trouver le pipeline SIGEC.** Compte Jenkins habilité ; sélectionner `ANSIBLE_SIGEC_LIMIT_ANY_MANUAL` ; Start ouvre les paramètres. SIGEC est la première application à installer dans le scénario.
8. **29–34 min (5 min) — Régler la cible et les options documentées.** `LIMIT_HOSTS=site-demo`, `ENVIRONNEMENT=preprod`. `prod` exige une validation. Expliquer `PLAY_WITH_SERVICES`, `RESTART_DOCKER` et `SKIP_CONFIG_UPDATE`. L'aide de `RESTART_DOCKER` affiche la condition `PLAY_WITH_SERVICES=true`.
9. **34–39 min (5 min) — Lire la figure 7 avant Build.** La figure 7 affiche les cases `PLAY_WITH_SERVICES`, `RESTART_DOCKER`, `SKIP_CONFIG_UPDATE` et `FORCE_UPDATE` cochées. Le tableau 4 ne décrit que les trois premières. L'aide visible pour `FORCE_UPDATE` parle d'une mise à jour forcée même si la version est identique ; son effet réel reste à vérifier.
10. **39–44 min (5 min) — Prendre la décision de lancer.** Vérifier alias, `preprod`, `SUCCESS`, statut des images et lecture des options ; simuler Build et consigner les preuves. En cas de `prod` ou `UNREACHABLE`, suspendre.
11. **44–53 min (9 min) — QCM individuel de 15 questions.** Une réponse unique par question, 1 point par bonne réponse, aucune réponse révélée avant la remise. Utiliser la liste des 15 questions du cahier et son corrigé ; ne pas inventer de nouvelles réponses.
12. **53–60 min (7 min) — Corriger et vérifier les acquis.** Seuil pilote proposé : 12/15 et cinq contrôles pratiques validés. Reprendre ciblage, test, environnement et limites de preuve.

## Exercices obligatoires

Intègre trois exercices et leurs corrections, issus du cahier :

- **A — Reconstituer la cible Ansible.** Cas fictif Centre Démo : `CEC-DEMO`, `192.0.2.40`, `lab-user`, marqueurs `<SECRET_VM>` et `<SECRET_SUDO>`, domaine `site-demo.example.invalid`, alias `site-demo`. Une maquette contient l'erreur `site-demo2:`. L'apprenant corrige l'alias, donne la commande de ping et réagit au résultat `UNREACHABLE`.
- **B — Choisir la branche Docker.** Lot A disponible et conforme ; lot B indisponible localement. Pour A, copie dans `~/services/docker-images` sur la VM du site avant le pipeline. Pour B, consigner l'absence et ne pas inventer de mécanisme de remplacement.
- **C — Simuler la décision Jenkins.** `SUCCESS`, lot A copié, alias `site-demo`, `preprod`. Reproduire en maquette l'état de la figure 7. Expliquer la différence entre les trois options documentées et `FORCE_UPDATE`. Variante `prod` ou `UNREACHABLE` : suspendre le scénario.

## Évaluation et critères

- Inclure le QCM de 15 items du cahier avec les choix A/B/C, une seule réponse juste, puis un corrigé justifié séparé (non visible avant remise).
- Proposer le seuil pilote de 12/15 et les cinq contrôles pratiques : variables ; inventaire et test ; images ; formulaire ; preuve et limites.
- Conserver le barème de comparaison : exactitude /30, traçabilité et incertitudes /20, pédagogie et évaluation /20, interactivité /15, qualité du français /5, diffusion et hébergement /10.

## Agents de classe

Configure, lorsque l'interface le permet, un professeur principal nommé **SOCRA**, un assistant de méthode qui aide à retrouver les preuves dans le cahier, et deux camarades virtuels qui posent des questions réalistes sans donner les réponses du QCM. SOCRA reste responsable des explications, des indices progressifs et des corrections après remise.

## Traçabilité obligatoire

Distingue visuellement et explicitement :

- **Mémo** : prescription ou description écrite ;
- **Figure** : observation de l'écran représenté ;
- **Complément pédagogique** : choix ajouté pour le scénario de formation ;
- **À vérifier** : élément que le cahier ne permet pas d'établir.

Cite les pages et repères du cahier. En particulier, ne présente jamais `FORCE_UPDATE` comme une option dont le comportement réel serait établi par le tableau 4.

## Sécurité et limites absolues

Toutes les commandes et opérations sont des simulations textuelles. N'exécute aucune commande Ansible, SSH, Docker, ni Jenkins ; ne te connecte à aucun serveur ; ne publie aucune adresse d'infrastructure réelle. Ne remplace jamais les valeurs fictives par des données réelles. `prod` et `UNREACHABLE` arrêtent le scénario. Ne montre jamais le corrigé avant la remise du QCM.

Si une interaction dynamique n'est pas réellement prise en charge par l'interface, fournis son équivalent sous forme d'une consigne de réponse et signale cette limite au formateur. Ne prétends pas qu'un sondage, un bouton, une remise ou une note fonctionne sans l'avoir observé.

---

**Fin de la consigne.**
