# SOCRA AI Engine — exécution locale et diagnostic des capacités

Version de travail : 28 novembre 2026.

## 1. Objectif

SOCRA doit pouvoir utiliser un moteur IA sans que ses routeurs métier (tuteur, chat, leçons, quiz, flashcards et RAG) soient dépendants de l'implémentation d'un fournisseur. Cette version introduit une façade centrale et un contrat de fournisseur. **Seul l'adaptateur Ollama local est activé dans cette livraison.** Aucun adaptateur API cloud, aucune clé API et aucun fallback distant ne sont fournis ou appelés.

Le mode local est une règle de fonctionnement, pas une préférence :

- `AI_MODE=local` est obligatoire ;
- `AI_PROVIDER=ollama` est obligatoire comme garde globale ; `CHAT_PROVIDER=ollama` et `EMBEDDING_PROVIDER=ollama` sélectionnent séparément le moteur de génération et celui des embeddings ;
- `AI_CLOUD_FALLBACK=false` est obligatoire ;
- une configuration différente provoque un refus explicite au démarrage du backend.

Le téléchargement initial des images Docker et des modèles nécessite une connexion Internet. Une fois les images et les modèles présents dans les volumes locaux, l'IA de SOCRA fonctionne sans dépendance à un service IA distant.

## 2. Architecture ajoutée

```text
Routeurs et services métier
        |
        v
OllamaClient (façade de compatibilité)
        |
        v
SOCRAAIEngine (validation du mode + sélection du fournisseur)
        |
        v
AIProvider (contrat commun)
        |
        v
LocalOllamaProvider
   |             |
   v             v
  /api/chat    /api/embed
        |
        v
Ollama local
```

Emplacements principaux :

- `backend/app/services/ai_engine.py` : moteur central et garde-fous local-only ;
- `backend/app/services/ai_providers/base.py` : contrat commun à respecter par tout futur adaptateur ;
- `backend/app/services/ai_providers/ollama.py` : implémentation locale Ollama ;
- `backend/app/services/ollama_client.py` : façade qui préserve l'interface utilisée par les modules existants ;
- `backend/app/services/resource_monitor.py` : diagnostic matériel local ;
- `backend/app/routers/ai.py` : endpoints de statut, diagnostic et benchmark ;
- `frontend/src/App.tsx` : espace « Capacités IA » réservé aux administrateurs et enseignants.

Les fonctions métier continuent d'utiliser `OllamaClient`, mais celui-ci délègue désormais au moteur central. Ce choix limite le risque de régression lors de l'introduction du framework.

## 3. Configuration locale

Le fichier `.env.example` contient les paramètres suivants :

```dotenv
AI_MODE=local
AI_PROVIDER=ollama
CHAT_PROVIDER=ollama
EMBEDDING_PROVIDER=ollama
AI_CLOUD_FALLBACK=false
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_CHAT_MODEL=qwen3:8b
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
EMBEDDING_DIMENSIONS=768
```

Dans Docker Compose, `ollama` est le nom du service sur le réseau interne. Pour un backend lancé directement sur le poste, utiliser généralement `OLLAMA_BASE_URL=http://localhost:11434`.

Ne pas activer de fallback API pour contourner un modèle absent : le statut doit rester « non prêt », et l'erreur doit être visible. Cela permet de démontrer les limites de la machine au lieu de masquer le problème par un calcul distant.

## 4. Diagnostic matériel

L'endpoint `GET /api/v1/ai/diagnostics` retourne :

- système d'exploitation, architecture et version Python ;
- nom du processeur et nombre de cœurs logiques/quota CPU lorsque les limites cgroups sont visibles ;
- RAM totale, RAM disponible et source de mesure (`psutil` optionnel, API mémoire Windows, `/proc/meminfo` ou limites cgroups v1/v2 pour éviter de surestimer la mémoire d un conteneur) ;
- espace disque total et libre sur le volume de travail ;
- GPU NVIDIA détectés par `nvidia-smi`, avec mémoire et utilisation lorsqu'elles sont fournies par le pilote ;
- modèles configurés et présence réelle dans la liste Ollama ;
- rappel indicatif sur le profil de ressources.

La recommandation de profil est une heuristique basée sur la RAM disponible, pas une promesse de compatibilité. La détection GPU intégrée reconnaît NVIDIA via `nvidia-smi` ; un GPU AMD, Intel ou un accélérateur mobile peut ne pas apparaître.

## 5. Benchmark local

`POST /api/v1/ai/benchmark` lance des tests réels avec un court prompt neutre et un lot de huit phrases techniques génériques. Aucun PDF, message utilisateur ni document privé n'est envoyé dans ce benchmark.

Le benchmark rapporte :

- génération : latence totale, nombre de tokens si Ollama le renvoie, tokens/seconde lorsque les compteurs natifs sont disponibles ;
- embeddings : latence du lot, dimension du vecteur, nombre d'éléments et éléments/seconde ;
- photographie des ressources avant et après le test.

Les résultats peuvent varier selon que le modèle était déjà chargé en mémoire, la longueur du prompt, le contexte, les autres applications ouvertes, la température et l'accélération matérielle. Il est recommandé de lancer plusieurs essais et de conserver les mêmes prompts/configurations lors d'une comparaison.

Le benchmark est réservé aux rôles `admin` et `teacher`. Le diagnostic matériel et l'état du moteur sont accessibles à tout utilisateur authentifié.

## 6. Endpoints

| Méthode | Endpoint | Accès | Usage |
|---|---|---|---|
| GET | `/api/v1/ai/status` | Utilisateur authentifié | État du moteur local |
| GET | `/api/v1/ai/diagnostics` | Utilisateur authentifié | Ressources, modèles, confidentialité |
| POST | `/api/v1/ai/benchmark` | Administrateur / enseignant | Mesures réelles de génération et embeddings |

Les routes restent également consultables dans Swagger via `/docs`.

## 7. Changer de modèle et gérer le RAG

Le modèle de génération et le modèle d'embedding sont configurés séparément. Changer le modèle de génération ne demande pas de réindexer les documents.

Changer le modèle d'embedding est différent : deux modèles peuvent produire 768 dimensions tout en utilisant des espaces vectoriels sémantiquement incompatibles. Une nouvelle dimension peut également demander une migration du type vectoriel PostgreSQL. Avant tout changement de modèle d'embedding, il faut donc prévoir une réindexation complète du corpus et vérifier le schéma pgvector. Ne jamais mélanger les anciens et nouveaux vecteurs dans le même index.

## 8. Extension ultérieure vers une API

Le contrat `AIProvider` est le point d'extension prévu. Un futur adaptateur distant devra implémenter les opérations nécessaires, être ajouté explicitement au registre du moteur et faire l'objet de tests de confidentialité, d'authentification, de coûts, de timeouts et de compatibilité des embeddings.

Ce futur travail n'est pas activé dans cette livraison. Les valeurs `api`, `openai`, `anthropic`, ou un fallback cloud sont volontairement rejetés. Pour la démonstration actuelle, SOCRA n'utilise que le fournisseur local Ollama.

## 9. Vérification

Depuis `backend/` :

```bash
python -m compileall -q app migrations tests
python -m pytest -q
```

Sur une installation avec Docker :

```powershell
docker compose config
docker compose up -d --build
docker compose ps
```

Puis ouvrir `http://localhost:8080`, se connecter comme administrateur ou enseignant et choisir **Capacités IA**. La présence des modèles est visible avant de lancer un benchmark.
