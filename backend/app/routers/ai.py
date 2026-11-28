from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..models import User
from ..config import settings
from ..security import get_current_user
from ..services.ai_engine import get_ai_engine
from ..services.ai_providers.ollama import AIProviderUnavailable
from ..services.resource_monitor import get_resource_report

router = APIRouter(prefix="/ai", tags=["Moteur IA local"])


class BenchmarkRequest(BaseModel):
    include_chat: bool = True
    include_embeddings: bool = True


def _require_staff(user: User) -> None:
    if user.role not in {"admin", "teacher"}:
        raise HTTPException(status_code=403, detail="Le diagnostic avancé est réservé aux enseignants et administrateurs.")


@router.get("/status")
def ai_status(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """État du moteur IA sans déclencher de génération."""
    engine = get_ai_engine()
    status = engine.status()
    provider_status = status["provider_status"]
    chat_status = provider_status["chat"]
    embedding_status = provider_status["embeddings"]
    return {
        **status,
        "generation_model": chat_status["chat_model"],
        "embedding_model": embedding_status["embedding_model"],
        "embedding_dimensions": settings.embedding_dimensions,
        "notice": "Toutes les opérations IA de cette version utilisent le moteur local. Aucun fallback cloud n'est autorisé.",
    }


@router.get("/diagnostics")
def ai_diagnostics(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Diagnostic matériel et état des modèles locaux installés."""
    engine = get_ai_engine()
    engine_status = engine.status()
    provider_status = engine_status["provider_status"]
    chat_status = provider_status["chat"]
    embedding_status = provider_status["embeddings"]
    return {
        "engine": engine_status,
        "resources": get_resource_report(),
        "models": {
            "generation": chat_status["chat_model"],
            "embedding": embedding_status["embedding_model"],
            "embedding_dimensions": settings.embedding_dimensions,
        },
        "privacy": {
            "execution": "local",
            "cloud_fallback": False,
            "external_ai_requests": False,
            "message": "Les textes, prompts et documents restent traités par le moteur Ollama configuré localement.",
        },
    }


@router.post("/benchmark")
def ai_benchmark(payload: BenchmarkRequest, user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Lance des mesures réelles sur les modèles locaux déjà installés."""
    _require_staff(user)
    engine = get_ai_engine()
    engine_status = engine.status()
    provider_status = engine_status["provider_status"]
    chat_status = provider_status["chat"]
    embedding_status = provider_status["embeddings"]
    results: dict[str, Any] = {
        "provider": engine.provider_name,
        "mode": "local",
        "started_at": time.time(),
        "chat": None,
        "embeddings": None,
        "hardware_before": get_resource_report(),
    }

    if payload.include_chat:
        if not chat_status["chat_model_available"]:
            results["chat"] = {
                "success": False,
                "model": chat_status["chat_model"],
                "error": "Modèle de génération absent. Installe-le localement avec ollama pull.",
            }
        else:
            results["chat"] = engine.chat_provider.benchmark_chat(
                "Réponds en français en une phrase : pourquoi faut-il citer les sources d'un document pédagogique ?"
            )

    if payload.include_embeddings:
        if not embedding_status["embedding_model_available"]:
            results["embeddings"] = {
                "success": False,
                "model": embedding_status["embedding_model"],
                "error": "Modèle d'embedding absent. Installe-le localement avec ollama pull.",
            }
        else:
            samples = [
                "SOCRA évalue la compréhension à partir des documents pédagogiques locaux.",
                "Le tuteur socratique accompagne l apprenant par des questions progressives.",
                "Les documents PDF sont extraits puis découpés en passages consultables.",
                "Le moteur RAG retrouve les sources utiles pour répondre à une question.",
                "Les quiz permettent de repérer les notions qui demandent une révision.",
                "Les embeddings représentent le contenu sous forme de vecteurs numériques.",
                "Les modèles locaux exécutent les requêtes sur la machine configurée.",
                "Un benchmark mesure le temps et le débit observés pendant un test.",
            ]
            started = time.perf_counter()
            try:
                vectors = engine.embedding_provider.embed(samples)
                elapsed = time.perf_counter() - started
                dimensions = len(vectors[0]) if vectors else 0
                results["embeddings"] = {
                    "success": True,
                    "model": embedding_status["embedding_model"],
                    "elapsed_ms": round(elapsed * 1000, 2),
                    "dimensions": dimensions,
                    "items_count": len(vectors),
                    "items_per_second": round(len(vectors) / elapsed, 2) if elapsed > 0 else None,
                }
            except AIProviderUnavailable as exc:
                results["embeddings"] = {
                    "success": False,
                    "model": embedding_status["embedding_model"],
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
                    "error": str(exc),
                }

    results["hardware_after"] = get_resource_report()
    results["completed_at"] = time.time()
    results["note"] = "Mesures réalisées sur les modèles locaux. Les performances varient selon la charge système et la longueur des prompts."
    return results
