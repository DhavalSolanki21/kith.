"""Pydantic application settings isolated from .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="kith.")
    app_env: str = Field(default="development")

    database_url: str = Field(default="sqlite:///./data/kith.db")
    chroma_persist_dir: str = Field(default="./data/chroma")
    embedding_model: str = Field(default="all-MiniLM-L6-v2")

    llm_provider: Literal["groq", "gemini"] = Field(default="groq")
    groq_api_key: str | None = Field(default=None)
    groq_model: str = Field(default="llama-3.3-70b-versatile")
    gemini_api_key: str | None = Field(default=None)
    gemini_model: str = Field(default="gemini-2.0-flash")

    seed_on_startup: bool = Field(default=True)
    seed_dir: str = Field(default="./seed_notes")
    chunk_token_target: int = Field(default=400)
    chunk_token_overlap: int = Field(default=50)
    max_upload_bytes: int = Field(default=10 * 1024 * 1024)

    def ensure_data_dirs(self) -> None:
        """Ensure local persistence directories exist for SQLite and ChromaDB."""
        Path(self.chroma_persist_dir).mkdir(parents=True, exist_ok=True)
        if self.database_url.startswith("sqlite:///"):
            db_path = self.database_url.removeprefix("sqlite:///")
            if db_path and db_path != ":memory:":
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
