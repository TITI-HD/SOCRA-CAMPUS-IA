from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SOCRA SIGEC Local"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./socra_test.db"
    jwt_secret_key: str = "unsafe-test-secret-change-this-before-deployment"
    jwt_expire_minutes: int = 720
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""
    bootstrap_admin_name: str = "Administrateur SOCRA"
    # Couche d orchestration IA : cette livraison impose strictement le local.
    ai_mode: str = "local"
    # Sélection indépendante : génération et embeddings pourront évoluer séparément.
    ai_provider: str = "ollama"  # garde de compatibilité globale, maintenue locale
    chat_provider: str = "ollama"
    embedding_provider: str = "ollama"
    ai_cloud_fallback: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "qwen3:8b"
    ollama_embedding_model: str = "nomic-embed-text"
    embedding_dimensions: int = 768
    embedding_batch_size: int = 32
    chat_history_limit: int = 12
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 30
    login_rate_limit: int = 10
    login_rate_window_seconds: int = 900
    trust_proxy_headers: bool = False
    return_bearer_token: bool = False
    class_adaptation_min_learners: int = 3
    class_topic_weak_threshold: float = 60.0
    document_job_max_attempts: int = 3
    document_job_poll_seconds: float = 2.0
    rag_top_k: int = 5
    bbb_base_url: str = ""
    bbb_shared_secret: str = ""
    bbb_encryption_key: str = ""
    bbb_default_duration: int = 90
    openmaic_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:8080,http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache

def get_settings() -> Settings:
    return Settings()


settings = get_settings()
