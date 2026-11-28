"""Façade de compatibilité historique vers le moteur IA central de SOCRA.

Les modules métier conservent l'API OllamaClient existante. La génération et
les embeddings sont routés séparément par SOCRAAIEngine.
"""
from __future__ import annotations

from .ai_providers.ollama import AIProviderUnavailable, LocalOllamaProvider


class OllamaUnavailable(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url: str | None = None):
        if base_url:
            # Utilisé surtout par les tests ou les outils d'administration.
            self._chat_provider = LocalOllamaProvider(base_url)
            self._embedding_provider = self._chat_provider
            self._engine = None
        else:
            from .ai_engine import get_ai_engine
            self._engine = get_ai_engine()
            self._chat_provider = self._engine.chat_provider
            self._embedding_provider = self._engine.embedding_provider

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            return self._embedding_provider.embed(texts)
        except AIProviderUnavailable as exc:
            raise OllamaUnavailable(str(exc)) from exc

    def chat(self, messages: list[dict], json_mode: bool = False, temperature: float = 0.25) -> str:
        try:
            return self._chat_provider.chat(messages, json_mode=json_mode, temperature=temperature)
        except AIProviderUnavailable as exc:
            raise OllamaUnavailable(str(exc)) from exc

    def health(self) -> bool:
        if self._engine is not None:
            return bool(self._engine.status()["ready"])
        status = self._chat_provider.inspect()
        return bool(status["chat_model_available"] and status["embedding_model_available"])

    def inspect(self) -> dict:
        return self._chat_provider.inspect()

    def benchmark_chat(self, prompt: str) -> dict:
        return self._chat_provider.benchmark_chat(prompt)
