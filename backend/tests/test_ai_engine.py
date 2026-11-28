import pytest

from app.config import settings
from app.services.ai_engine import LocalOnlyConfigurationError, SOCRAAIEngine
from app.services.ai_providers.ollama import NonLocalOllamaEndpoint, validate_local_ollama_url
from app.services.resource_monitor import get_resource_report


def test_ai_engine_is_strictly_local(monkeypatch):
    monkeypatch.setattr(settings, "ai_mode", "local")
    monkeypatch.setattr(settings, "ai_provider", "ollama")
    monkeypatch.setattr(settings, "chat_provider", "ollama")
    monkeypatch.setattr(settings, "embedding_provider", "ollama")
    monkeypatch.setattr(settings, "ai_cloud_fallback", False)
    engine = SOCRAAIEngine()
    assert engine.mode == "local"
    assert engine.provider_name == "ollama"
    assert engine.chat_provider_name == "ollama"
    assert engine.embedding_provider_name == "ollama"


@pytest.mark.parametrize(
    ("field", "value"),
    [("ai_mode", "api"), ("ai_provider", "openai"), ("chat_provider", "openai"), ("embedding_provider", "openai"), ("ai_cloud_fallback", True)],
)
def test_ai_engine_rejects_non_local_configuration(monkeypatch, field, value):
    monkeypatch.setattr(settings, "ai_mode", "local")
    monkeypatch.setattr(settings, "ai_provider", "ollama")
    monkeypatch.setattr(settings, "chat_provider", "ollama")
    monkeypatch.setattr(settings, "embedding_provider", "ollama")
    monkeypatch.setattr(settings, "ai_cloud_fallback", False)
    monkeypatch.setattr(settings, field, value)
    with pytest.raises(LocalOnlyConfigurationError):
        SOCRAAIEngine()


def test_resource_report_has_auditable_sections():
    report = get_resource_report()
    assert report["system"]
    assert "cpu" in report and "memory" in report and "disk" in report
    assert "gpus" in report and "recommendation" in report
    assert isinstance(report["limitations"], list)


def test_ollama_model_detection_respects_tags_and_latest():
    from app.services.ai_providers.ollama import LocalOllamaProvider

    assert LocalOllamaProvider._is_model_installed("nomic-embed-text", ["nomic-embed-text:latest"])
    assert LocalOllamaProvider._is_model_installed("qwen3:8b", ["qwen3:8b"])
    assert not LocalOllamaProvider._is_model_installed("qwen3:8b", ["qwen3:4b"])
    assert not LocalOllamaProvider._is_model_installed("qwen3", ["qwen3:8b"])


def test_local_ollama_url_accepts_loopback_docker_and_private_lan():
    assert validate_local_ollama_url("http://localhost:11434") == "http://localhost:11434"
    assert validate_local_ollama_url("http://ollama:11434") == "http://ollama:11434"
    assert validate_local_ollama_url("http://192.168.1.50:11434") == "http://192.168.1.50:11434"


def test_local_ollama_url_rejects_public_cloud_hosts():
    with pytest.raises(NonLocalOllamaEndpoint):
        validate_local_ollama_url("https://api.example.com:11434")
