"""Application configuration for VeriKnow AI."""

import os
import sys
from typing import Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _is_test_or_demo_mode() -> bool:
    env_flag = os.getenv("TESTING", "").strip().lower() in {"1", "true", "yes"}
    return env_flag or ("pytest" in sys.modules) or ("--demo" in sys.argv)


class Settings(BaseSettings):
    """Environment-driven settings with safe development and test defaults."""

    # General
    APP_NAME: str = "VeriKnow AI"
    DEBUG: bool = False

    # Database
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "veriknow"
    DATABASE_URL: Optional[str] = None

    # Qdrant
    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_URL: Optional[str] = None
    QDRANT_COLLECTION: str = "veriknow_chunks"
    USE_IN_MEMORY_QDRANT: bool = Field(default_factory=_is_test_or_demo_mode)

    # Embeddings & Reranker
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_DIM: int = 384
    USE_LOCAL_HASH_EMBEDDINGS: bool = Field(default_factory=_is_test_or_demo_mode)
    RERANKER_MODEL: str = "BAAI/bge-reranker-base"

    # Optional OpenAI-compatible LLM for Agentic Answer Synthesis
    LLM_API_KEY: Optional[str] = None
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_MODEL: str = "gpt-4o-mini"

    # JWT
    JWT_SECRET_KEY: str = "dev-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ALLOW_DEV_AUTH_BYPASS: bool = Field(default_factory=_is_test_or_demo_mode)

    # File storage
    UPLOAD_DIR: str = "uploads"

    # Testing flag (auto-enabled under pytest or --demo unless overridden)
    TESTING: bool = Field(default_factory=_is_test_or_demo_mode)

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def assemble_db_connection(cls, v, info):
        if isinstance(v, str) and v.strip():
            return v
        values = info.data
        if values.get("TESTING") or _is_test_or_demo_mode():
            return "sqlite+pysqlite:///:memory:"
        return (
            f"postgresql+psycopg2://{values.get('POSTGRES_USER')}:{values.get('POSTGRES_PASSWORD')}@"
            f"{values.get('POSTGRES_HOST')}:{values.get('POSTGRES_PORT')}/{values.get('POSTGRES_DB')}"
        )

    @field_validator("QDRANT_URL", mode="before")
    @classmethod
    def assemble_qdrant_url(cls, v, info):
        if isinstance(v, str) and v.strip():
            return v
        values = info.data
        return f"http://{values.get('QDRANT_HOST')}:{values.get('QDRANT_PORT')}"

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
