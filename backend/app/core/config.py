"""Environment-backed application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    """Settings loaded from environment variables and the backend .env file."""

    app_name: str = "Real Estate Property Data RAG API"
    environment: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    frontend_url: AnyHttpUrl = "http://localhost:3000"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    max_upload_size_mb: int = Field(default=10, gt=0)
    data_directory: Path = REPOSITORY_ROOT / "data"
    rental_required_columns: str = "type,price,address"
    property_id_column: str = ""
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_batch_size: int = Field(default=32, gt=0)
    embedding_normalize_embeddings: bool = True
    chroma_persist_directory: Path = REPOSITORY_ROOT / "data" / "chroma"
    chroma_collection_name: str = "real_estate_properties"
    chroma_batch_size: int = Field(default=100, gt=0)
    retrieval_default_top_k: int = Field(default=5, gt=0)
    retrieval_max_top_k: int = Field(default=50, gt=0)
    llm_provider: str = "groq"
    llm_model_name: str = "llama-3.3-70b-versatile"
    groq_api_key: SecretStr | None = None
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_max_context_chars: int = Field(default=12000, gt=0)
    llm_max_output_tokens: int = Field(default=800, gt=0)
    llm_temperature: float = Field(default=0.2, ge=0, le=2)

    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=True,
    )


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()


settings = get_settings()
