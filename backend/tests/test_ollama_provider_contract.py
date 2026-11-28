"""Tests de contrat HTTP de l'adaptateur Ollama ; ne remplacent pas l'inférence réelle."""
import httpx

from app.config import settings
from app.services.ai_providers.ollama import LocalOllamaProvider


def _response(method: str, url: str, payload: dict) -> httpx.Response:
    request = httpx.Request(method, url)
    return httpx.Response(200, json=payload, request=request)


def test_local_ollama_inspect_and_chat_use_loopback(monkeypatch):
    calls = []

    def fake_get(url, timeout):
        calls.append(("GET", url))
        return _response("GET", url, {"models": [{"name": "qwen3:8b"}, {"name": "nomic-embed-text:latest"}]})

    def fake_post(url, json, timeout):
        calls.append(("POST", url, json))
        return _response("POST", url, {"message": {"content": "Bonjour depuis Ollama local."}})

    monkeypatch.setattr("app.services.ai_providers.ollama.httpx.get", fake_get)
    monkeypatch.setattr("app.services.ai_providers.ollama.httpx.post", fake_post)
    provider = LocalOllamaProvider("http://127.0.0.1:11434")

    status = provider.inspect()
    answer = provider.chat([{"role": "user", "content": "Bonjour"}])

    assert status["ready"] is True
    assert answer == "Bonjour depuis Ollama local."
    assert all("127.0.0.1:11434" in call[1] for call in calls)
    assert not any("https://" in call[1] for call in calls)


def test_local_ollama_embeddings_validate_expected_dimension(monkeypatch):
    dimensions = settings.embedding_dimensions
    vector = [0.0] * dimensions

    def fake_post(url, json, timeout):
        assert url == "http://127.0.0.1:11434/api/embed"
        assert json["model"] == settings.ollama_embedding_model
        return _response("POST", url, {"embeddings": [vector]})

    monkeypatch.setattr("app.services.ai_providers.ollama.httpx.post", fake_post)
    provider = LocalOllamaProvider("http://127.0.0.1:11434")
    result = provider.embed(["texte de test"])
    assert len(result) == 1
    assert len(result[0]) == dimensions


def test_local_ollama_rejects_wrong_embedding_dimension(monkeypatch):
    def fake_post(url, json, timeout):
        return _response("POST", url, {"embeddings": [[0.0, 1.0]]})

    monkeypatch.setattr("app.services.ai_providers.ollama.httpx.post", fake_post)
    provider = LocalOllamaProvider("http://127.0.0.1:11434")
    try:
        provider.embed(["texte de test"])
    except Exception as exc:
        assert "768" in str(exc)
    else:
        raise AssertionError("Un vecteur de dimension incorrecte aurait dû être rejeté.")
