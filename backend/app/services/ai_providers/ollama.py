from __future__ import annotations

import ipaddress
import math
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from ...config import settings


class AIProviderUnavailable(RuntimeError):
    """Erreur de disponibilité d'un fournisseur IA."""


class NonLocalOllamaEndpoint(ValueError):
    """L'URL Ollama pointe hors de la machine ou du réseau privé autorisé."""


def validate_local_ollama_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise NonLocalOllamaEndpoint("OLLAMA_BASE_URL doit être une URL HTTP(S) locale valide, sans identifiant intégré.")

    host = parsed.hostname.rstrip(".").lower()
    allowed_names = {"localhost", "ollama", "host.docker.internal"}
    is_local_name = host in allowed_names or host.endswith(".local")
    is_private_address = False
    try:
        address = ipaddress.ip_address(host)
        is_private_address = address.is_private or address.is_loopback or address.is_link_local
    except ValueError:
        pass

    if not (is_local_name or is_private_address):
        raise NonLocalOllamaEndpoint(
            f"OLLAMA_BASE_URL pointe vers '{host}', qui n'est pas une adresse locale/privée autorisée. "
            "Utilise localhost, le service Docker 'ollama' ou une adresse IP privée du réseau local."
        )
    return url.rstrip("/")


class LocalOllamaProvider:
    """Adaptateur local Ollama. Aucune requête n'est envoyée vers un service cloud."""

    name = "ollama"

    def __init__(self, base_url: str | None = None):
        self.base_url = validate_local_ollama_url(base_url or settings.ollama_base_url)

    @staticmethod
    def _is_model_installed(requested: str, installed: list[str]) -> bool:
        if requested in installed:
            return True
        # Ollama expose souvent un modèle sans tag sous la forme :latest.
        return ":" not in requested and f"{requested}:latest" in installed

    def inspect(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "provider": self.name,
            "mode": "local",
            "base_url": self.base_url,
            "daemon_available": False,
            "chat_model": settings.ollama_chat_model,
            "chat_model_available": False,
            "embedding_model": settings.ollama_embedding_model,
            "embedding_model_available": False,
            "installed_models": [],
            "ready": False,
            "error": None,
        }
        try:
            response = httpx.get(f"{self.base_url}/api/tags", timeout=4.0)
            response.raise_for_status()
            data = response.json()
            installed = sorted({str(item.get("name", "")) for item in data.get("models", []) if item.get("name")})
            result["daemon_available"] = True
            result["installed_models"] = installed
            # Un tag explicite doit correspondre exactement ; un nom sans tag
            # correspond au tag Ollama implicite :latest uniquement.
            result["chat_model_available"] = self._is_model_installed(settings.ollama_chat_model, installed)
            result["embedding_model_available"] = self._is_model_installed(settings.ollama_embedding_model, installed)
            result["ready"] = result["chat_model_available"] and result["embedding_model_available"]
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result

    def health(self) -> bool:
        return bool(self.inspect()["ready"])

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = httpx.post(
                f"{self.base_url}/api/embed",
                json={"model": settings.ollama_embedding_model, "input": texts},
                timeout=180.0,
            )
            response.raise_for_status()
            data = response.json()
            embeddings = data.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(texts):
                raise AIProviderUnavailable("Le modèle d'embedding a renvoyé un résultat incomplet.")
            for vector in embeddings:
                if (
                    not isinstance(vector, list)
                    or len(vector) != settings.embedding_dimensions
                    or any(not isinstance(value, (int, float)) or not math.isfinite(float(value)) for value in vector)
                ):
                    raise AIProviderUnavailable(
                        f"Embedding invalide : {settings.embedding_dimensions} valeurs numériques finies étaient attendues."
                    )
            return embeddings
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise AIProviderUnavailable(f"Ollama embedding indisponible : {exc}") from exc

    def chat(self, messages: list[dict], json_mode: bool = False, temperature: float = 0.25) -> str:
        payload: dict[str, Any] = {
            "model": settings.ollama_chat_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            response = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=240.0)
            response.raise_for_status()
            data = response.json()
            content = data.get("message", {}).get("content", "").strip()
            if not content:
                raise AIProviderUnavailable("Le modèle n'a renvoyé aucun contenu.")
            return content
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise AIProviderUnavailable(f"Ollama chat indisponible : {exc}") from exc

    def benchmark_chat(self, prompt: str) -> dict[str, Any]:
        """Mesure une génération réelle et exploite les compteurs natifs Ollama."""
        payload = {
            "model": settings.ollama_chat_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {"temperature": 0.0, "num_predict": 96},
        }
        started = time.perf_counter()
        try:
            response = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=240.0)
            response.raise_for_status()
            data = response.json()
            elapsed = time.perf_counter() - started
            content = data.get("message", {}).get("content", "").strip()
            if not content:
                raise AIProviderUnavailable("Le modèle n'a renvoyé aucun contenu pendant le test.")
            token_count = data.get("eval_count")
            eval_duration_ns = data.get("eval_duration")
            tokens_per_second = None
            if isinstance(token_count, (int, float)) and isinstance(eval_duration_ns, (int, float)) and eval_duration_ns > 0:
                tokens_per_second = round(float(token_count) / (float(eval_duration_ns) / 1_000_000_000), 2)
            return {
                "success": True,
                "model": settings.ollama_chat_model,
                "elapsed_ms": round(elapsed * 1000, 2),
                "generated_tokens": token_count if isinstance(token_count, (int, float)) else None,
                "tokens_per_second": tokens_per_second,
                "response_preview": content[:240],
            }
        except (httpx.HTTPError, ValueError, KeyError, AIProviderUnavailable) as exc:
            return {
                "success": False,
                "model": settings.ollama_chat_model,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
                "error": str(exc),
            }
