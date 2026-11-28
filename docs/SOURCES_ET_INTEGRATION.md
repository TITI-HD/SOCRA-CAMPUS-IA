# Sources intégrées — livraison SOCRA

Deux archives fournies pour cette analyse ont servi de base :

- `SOCRA_CAMPUS_IA_LOCAL_ENGINE_2026-11-28.zip` — SHA-256 : `1c8273a3b2a4d12cfebf117309061896e53e48ed22dfbe389ccb73b61096c7fc`.
- `OpenMAIC_Windows_SOCRA_SIGEC.zip` — SHA-256 : `b5fb1546bae18970fd22660b93fb8398ce46abe440d8c911ad0fd6bbfaec9594`.

Le kit OpenMAIC Windows complet (scripts, documentation, QCM, prompts, cahier pédagogique, mémo et pack de médias) est conservé dans `resources/OpenMAIC_Windows_SOCRA_SIGEC/`. Son `MANIFEST.sha256` d'origine a été vérifié sur les fichiers sources : les sommes listées restent valides. Un README additionnel précise quels scripts du dépôt principal utiliser pour le profil hybride local.

Le code source de l'application upstream OpenMAIC n'est pas présent dans les deux archives : `vendor/OpenMAIC/` ne contenait qu'un README de réservation. L'installateur hybride récupère le dépôt officiel v1.5.0 lorsque le poste dispose de DNS/Internet et des dépendances requises.
