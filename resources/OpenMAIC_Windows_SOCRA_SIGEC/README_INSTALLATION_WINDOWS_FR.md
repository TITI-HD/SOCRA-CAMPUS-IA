# OpenMAIC + SOCRA + SIGEC — Kit Windows sans Docker

## Ce que contient ce kit

- Des scripts PowerShell pour préparer, contrôler et démarrer OpenMAIC.
- Une configuration modèle `openmaic.yml` et un exemple `.env.local`.
- Un script SQL pour créer une base PostgreSQL native.
- Une persona SOCRA adaptée au rôle de professeur dans une classe OpenMAIC.
- Un prompt prêt à coller pour générer la formation SIGEC de 60 minutes.
- Le QCM SIGEC structuré et son corrigé réservé au formateur.
- Les deux documents Word reçus et l'archive originale du pack SOCRA en sources.

**Ce kit n'est pas le code source d'OpenMAIC.** Il clone le dépôt officiel sur votre Windows. Le ZIP d'origine fourni par vous est un pack pédagogique (PDF, vidéos, méta-prompt), pas le dépôt Git OpenMAIC.

## Version épinglée

Le kit cible **OpenMAIC v1.4.2**, dernière version stable constatée le 10 novembre 2026. La v1.5.0-rc.1 publiée le même jour est une préversion et n'est pas sélectionnée pour cette installation.

## Prérequis Windows

1. Windows 10/11 64 bits.
2. **Node.js >= 22.19.0**.
3. **pnpm 10.28.0** (le script l'installe via npm si nécessaire).
4. Git for Windows.
5. **PostgreSQL 16 ou plus récent**, installé comme service Windows. Docker n'est pas utilisé.
6. Une connexion Internet pour cloner GitHub et télécharger les dépendances. Pour une API cloud, une connexion Internet et une clé API sont également nécessaires. Une configuration avec un fournisseur local est possible, mais doit être renseignée séparément.

Installez Node.js depuis https://nodejs.org/en/download, Git depuis https://git-scm.com/download/win et PostgreSQL depuis https://www.postgresql.org/download/windows/. Après installation, fermez puis rouvrez PowerShell.

Vérifiez :

```powershell
node --version
npm --version
git --version
psql --version
```

## 1. Préparer PostgreSQL natif (sans Docker)

Démarrez le service PostgreSQL depuis `services.msc` ou vérifiez-le avec :

```powershell
Get-Service *postgres*
```

Ouvrez `database\create-openmaic.sql`, remplacez `CHANGE_THIS_PASSWORD` par un mot de passe fort composé de lettres et chiffres, puis exécutez le fichier avec un compte administrateur PostgreSQL :

```powershell
psql -h 127.0.0.1 -U postgres -d postgres -f .\database\create-openmaic.sql
```

Ce script crée le rôle `openmaic` et la base `openmaic`. Il est prévu pour être exécuté **une seule fois**. Si le rôle ou la base existent déjà, ne relancez pas le script tel quel.

## 2. Cloner OpenMAIC et installer les dépendances

Depuis le dossier où vous avez extrait ce kit, ouvrez PowerShell :

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\Install-OpenMAIC-Windows.ps1
```

Par défaut, le dépôt est installé dans `C:\Users\<vous>\OpenMAIC` sur le tag `v1.4.2`. Pour choisir un autre emplacement :

```powershell
.\scripts\Install-OpenMAIC-Windows.ps1 -InstallPath 'D:\Applications\OpenMAIC'
```

Le script vérifie Node/Git/pnpm, clone le dépôt officiel et lance `pnpm install --frozen-lockfile`. Il crée `.env.local` et `openmaic.yml` à partir des exemples du dépôt, sans écraser les fichiers qui existent déjà.

## 3. Configurer la base et le fournisseur IA

Dans le dépôt OpenMAIC, modifiez `.env.local` :

```env
DATABASE_URL=postgres://openmaic:VOTRE_MOT_DE_PASSE@127.0.0.1:5432/openmaic
OPENAI_API_KEY=VOTRE_CLE_API
```

Dans `openmaic.yml`, utilisez la configuration du dossier `config` de ce kit comme point de départ. Le modèle `openai:gpt-5.5` est l'exemple de la documentation de démarrage ; remplacez fournisseur, clé et nom du modèle si votre fournisseur est différent.

Ne publiez jamais `.env.local`, une clé API ou un mot de passe. Le fichier `.env.local` doit rester sur votre machine et ne pas être partagé.

## 4. Contrôler et démarrer

Contrôles :

```powershell
.\scripts\Test-OpenMAIC-Windows.ps1 -RepoPath "$HOME\OpenMAIC"
```

Démarrage développement :

```powershell
.\scripts\Start-OpenMAIC-Windows.ps1 -RepoPath "$HOME\OpenMAIC"
```

Ouvrez ensuite **http://localhost:3000**. La fenêtre PowerShell doit rester ouverte pendant l'utilisation.

Pour tester un build de production local :

```powershell
.\scripts\Start-OpenMAIC-Windows.ps1 -RepoPath "$HOME\OpenMAIC" -Production
```

Le script lance `pnpm build`, puis `pnpm start`. Pour un usage permanent, il faudra prévoir un service ou un gestionnaire de processus Windows, ainsi que les sauvegardes de PostgreSQL.

## 5. Intégrer SOCRA et SIGEC dans la classe

Dans OpenMAIC, créez une classe à partir du document `sources\Cahier_pedagogique_SIGEC.docx` (ou de la version texte) et collez le contenu de `integration\PROMPT_GENERATION_COURS_SIGEC_FR.md` comme consigne de génération. Le prompt demande une formation de 12 diapositives / 60 minutes, les trois exercices, les 15 QCM et les distinctions de traçabilité présentes dans le cahier.

Pour le comportement de l'enseignant, utilisez `integration\SOCRA_PERSONA_OPENMAIC_FR.md` dans la personnalisation du profil/persona du professeur si cette commande est disponible dans votre version de l'interface. Sinon, ajoutez-le à la consigne de génération et au contexte du professeur de la classe.

Le méta-prompt SOCRA v3 complet est conservé dans `integration\Metaprompt_SOCRA_V3_original.txt`. Il est plus long et conçu initialement pour être collé dans un assistant conversationnel. Ce kit fournit aussi une version condensée, mieux adaptée au rôle de persona d'un enseignant de classe.

### Limite d'intégration à connaître

Le dépôt OpenMAIC décrit les personas d'agents comme des instructions de comportement et il permet de personnaliser les agents de classe. En revanche, la discussion communautaire « Per-Agent Teaching Skills » est une proposition de fonctionnalité et ne doit pas être confondue avec un format d'import SOCRA officiellement disponible dans v1.4.2. Le présent kit intègre donc SOCRA **au niveau des consignes et de la persona du professeur**, pas par une extension native ajoutée au code source OpenMAIC.

## 6. Limites de sécurité du cours SIGEC

- Toutes les actions Ansible, la copie d'images et les actions Jenkins de la formation sont simulées.
- Utiliser exclusivement les valeurs fictives `site-demo`, `Centre Démo`, `CEC-DEMO`, `192.0.2.40`, `lab-user`, `site-demo.example.invalid` et les marqueurs de secrets.
- Ne jamais brancher un apprenant à un véritable hôte de production, à une VM du BUNEC ou à un pipeline Jenkins réel.
- En cas de `UNREACHABLE` ou de sélection `prod`, interrompre le scénario pédagogique.
- `FORCE_UPDATE` est visible dans la figure 7 et son aide parle de mise à jour forcée même à version identique ; le tableau 4 ne le définit pas. Ne pas inventer son effet réel.

## 7. État des tests de ce kit

Dans l'environnement de préparation de ce kit, les archives ZIP sont intègres, les deux vidéos MP4 sont lisibles (H.264/AAC, 1280×720), et les fichiers sources ont été extraits/contrôlés. Le dépôt OpenMAIC et ses dépendances n'ont pas pu être téléchargés ici : la résolution DNS de `github.com` échouait. L'environnement de préparation possède Node 22.16.0, inférieur au minimum officiel 22.19.0, et ne possède ni pnpm, ni PostgreSQL, ni Docker. **Aucun démarrage OpenMAIC ni test fonctionnel n'est donc revendiqué.** Les scripts doivent être exécutés sur le PC Windows connecté à Internet, avec PostgreSQL opérationnel et une clé/fournisseur IA configuré.

## Références officielles consultées

- Démarrage : https://open.maic.chat/docs/getting-started
- Dépôt : https://github.com/THU-MAIC/OpenMAIC
- Releases : https://github.com/THU-MAIC/OpenMAIC/releases
- Configuration : https://github.com/THU-MAIC/OpenMAIC/blob/main/packages/docs/content/docs/configuration.mdx
- Proposition communautaire Teaching Skills (à ne pas prendre pour une fonction livrée) : https://github.com/THU-MAIC/OpenMAIC/discussions/553
