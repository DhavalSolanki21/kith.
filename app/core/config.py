"""Pydantic application settings isolated from .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="kith.")
    app_env: Literal["development", "staging", "production"] = Field(default="development")
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:8000", "http://localhost:8000"]
    )

    # Relational Database (SQLite or PostgreSQL URL)
    database_url: str = Field(default="sqlite:///./data/kith.db")

    @field_validator("database_url", mode="before")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        """Strip accidental whitespace/quotes and reject unreplaced template placeholders."""
        if not isinstance(value, str):
            raise ValueError("DATABASE_URL must be a string.")
        cleaned = value.strip().strip('"').strip("'").strip()
        if not cleaned:
            raise ValueError("DATABASE_URL cannot be empty.")
        if "<password>" in cleaned:
            raise ValueError(
                "DATABASE_URL contains an unreplaced '<password>' placeholder. "
                "Replace it with your actual database password."
            )
        if "<pooler-host>" in cleaned:
            raise ValueError(
                "DATABASE_URL contains an unreplaced '<pooler-host>' placeholder. "
                "Replace it with your actual Supabase pooler hostname."
            )
        return cleaned

    # Supabase Authentication
    supabase_url: str | None = Field(default=None)
    supabase_anon_key: str | None = Field(default=None)
    supabase_jwt_secret: str | None = Field(default=None)
    dev_auth_bypass: bool = Field(default=False)

    # Vector Backend ("pgvector" or "chroma"; auto-selects pgvector for PostgreSQL, chroma for SQLite)
    vector_backend: Literal["pgvector", "chroma"] | None = Field(default=None)

    # ChromaDB Vector Store Configuration (local persistent or http)
    chroma_mode: Literal["persistent", "http", "cloud"] = Field(default="persistent")
    chroma_persist_dir: str = Field(default="./data/chroma")
    chroma_host: str = Field(default="localhost")
    chroma_port: int = Field(default=8001)
    chroma_ssl: bool = Field(default=False)
    chroma_api_key: str | None = Field(default=None)
    chroma_tenant: str | None = Field(default=None)
    chroma_database: str | None = Field(default=None)
    chroma_collection: str = Field(default="kith_notes")
    chroma_distance_metric: Literal["cosine", "l2", "ip"] = Field(default="cosine")
    chroma_anonymized_telemetry: bool = Field(default=False)

    # Embedding Provider ("api" for low-RAM Gemini API, "local" for SentenceTransformer)
    embedding_provider: Literal["api", "local"] = Field(default="local")
    embedding_model: str = Field(default="all-MiniLM-L6-v2")
    gemini_embedding_model: str = Field(default="gemini-embedding-001")

    # LLM Provider Configuration
    llm_provider: Literal["groq", "gemini"] = Field(default="groq")
    groq_api_key: str | None = Field(default=None)
    groq_model: str = Field(default="openai/gpt-oss-120b")
    gemini_api_key: str | None = Field(default=None)
    gemini_model: str = Field(default="gemini-2.0-flash")

    # Ingestion, Security & Semantic Cache
    seed_on_startup: bool = Field(default=False)
    seed_dir: str = Field(default="./seed_notes")
    chunk_token_target: int = Field(default=400)
    chunk_token_overlap: int = Field(default=50)
    max_upload_bytes: int = Field(default=25 * 1024 * 1024)
    max_query_chars: int = Field(default=2000, ge=100, le=10000)
    semantic_cache_threshold: float = Field(default=0.92, ge=0.5, le=1.0)

    @property
    def resolved_vector_backend(self) -> Literal["pgvector", "chroma"]:
        """Return configured vector backend, defaulting to pgvector for PostgreSQL."""
        if self.vector_backend is not None:
            return self.vector_backend
        return "pgvector" if self.database_url.startswith("postgresql") else "chroma"

    @property
    def auth_enabled(self) -> bool:
        """Return True when Supabase Auth is configured and dev bypass is disabled."""
        return bool(
            not self.dev_auth_bypass
            and self.supabase_url
            and self.supabase_anon_key
        )

    def ensure_data_dirs(self) -> None:
        """Ensure local persistence directories exist for SQLite and persistent ChromaDB."""
        if self.chroma_mode == "persistent":
            Path(self.chroma_persist_dir).mkdir(parents=True, exist_ok=True)
        if self.database_url.startswith("sqlite:///"):
            db_path = self.database_url.removeprefix("sqlite:///")
            if db_path and db_path != ":memory:":
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
