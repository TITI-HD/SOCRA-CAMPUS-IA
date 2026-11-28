from __future__ import annotations

from functools import lru_cache
from typing import Any, Callable

from ..config import settings
from .ai_providers.base import AIProvider
from .ai_providers.ollama import LocalOllamaProvider, NonLocalOllamaEndpoint


# Registre explicite des adaptateurs autorisés dans le mode local de cette version.
# Ajouter un nouveau fournisseur implique un adaptateur testé et une décision
# explicite sur son niveau d accès réseau ; aucun fournisseur distant n est inscrit ici.
PROVIDER_REGISTRY: dict[str, Callable[[], AIProvider]] = {
    "ollama": LocalOllamaProvider,
}


class LocalOnlyConfigurationError(RuntimeError):
    """La configuration demandée tenterait de quitter le mode local sécurisé."""


class SOCRAAIEngine:
    """Orchestrateur IA, avec sélection distincte génération / embeddings.

    La version livrée n'active que les adaptateurs locaux Ollama. La séparation
    des deux rôles est déjà en place pour permettre des fournisseurs différents
    dans une évolution ultérieure, sans réécrire les services métier.
    """

    def __init__(self):
        mode = str(settings.ai_mode).strip().lower()
        legacy_provider = str(settings.ai_provider).strip().lower()
        chat_provider_name = str(settings.chat_provider).strip().lower()
        embedding_provider_name = str(settings.embedding_provider).strip().lower()
        if mode != "local":
            raise LocalOnlyConfigurationError("Cette version de SOCRA impose AI_MODE=local.")
        if legacy_provider != "ollama":
            raise LocalOnlyConfigurationError("AI_PROVIDER doit rester sur ollama dans cette version locale.")
        if chat_provider_name not in PROVIDER_REGISTRY:
            raise LocalOnlyConfigurationError(f"CHAT_PROVIDER={chat_provider_name} n est pas enregistré dans le registre local.")
        if embedding_provider_name not in PROVIDER_REGISTRY:
            raise LocalOnlyConfigurationError(f"EMBEDDING_PROVIDER={embedding_provider_name} n est pas enregistré dans le registre local.")
        if settings.ai_cloud_fallback:
            raise LocalOnlyConfigurationError("AI_CLOUD_FALLBACK doit rester désactivé dans cette version locale.")

        self.mode = "local"
        self.provider_name = "ollama"  # compatibilité avec les composants existants
        self.chat_provider_name = chat_provider_name
        self.embedding_provider_name = embedding_provider_name
        try:
            self.chat_provider = PROVIDER_REGISTRY[chat_provider_name]()
            self.embedding_provider = self.chat_provider if embedding_provider_name == chat_provider_name else PROVIDER_REGISTRY[embedding_provider_name]()
        except NonLocalOllamaEndpoint as exc:
            raise LocalOnlyConfigurationError(str(exc)) from exc
        self.provider = self.chat_provider  # alias de compatibilité ; à ne pas utiliser pour le RAG

    def status(self) -> dict[str, Any]:
        chat_status = self.chat_provider.inspect()
        embedding_status = chat_status if self.embedding_provider is self.chat_provider else self.embedding_provider.inspect()
        ready = bool(chat_status["chat_model_available"] and embedding_status["embedding_model_available"])
        return {
            "mode": self.mode,
            "provider": self.provider_name,
            "chat_provider": self.chat_provider_name,
            "embedding_provider": self.embedding_provider_name,
            "cloud_fallback": False,
            "local_only": True,
            "ready": ready,
            "provider_status": {
                "chat": chat_status,
                "embeddings": embedding_status,
            },
        }


@lru_cache(maxsize=1)
def get_ai_engine() -> SOCRAAIEngine:
    return SOCRAAIEngine()
