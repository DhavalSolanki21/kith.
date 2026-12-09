"""Shared pytest fixtures for isolated SQLite, ChromaDB, embeddings, and FastAPI TestClient."""

import json
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import (
    get_embedding_service,
    get_llm_client,
    get_vector_repository,
)
from app.core.config import Settings, get_settings
from app.db.database import Base, create_engine_for_url, get_db
from app.main import create_app
from app.repositories.vector_repository import VectorRepository
from app.services.ai.embedding_service import EmbeddingService
from app.services.ai.llm_client import LLMClient


class FakeLLMClient(LLMClient):
    """Deterministic LLM stub returning valid metadata JSON and cited RAG answers."""

    def __init__(self) -> None:
        super().__init__(Settings(llm_provider="groq", groq_api_key="fake-test-key"))
        self.calls: list[dict] = []

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        history: list[dict[str, str]] | None = None,
        temperature: float = 0.2,
        json_mode: bool = False,
        timeout: float = 30.0,
    ) -> str:
        self.calls.append(
            {
                "system": system_prompt,
                "user": user_prompt,
                "history": history or [],
                "json_mode": json_mode,
            }
        )
        note_section = user_prompt.split("Note title:", 1)[-1] if "Note title:" in user_prompt else user_prompt
        lower = note_section.lower()

        if json_mode:
            if "fastapi" in lower or "sqlalchemy" in lower or "python" in lower:
                payload = {
                    "category": "Python Engineering",
                    "topic_tag": "FastAPI" if "fastapi" in lower else "SQLAlchemy",
                    "summary": "Covers production Python backend patterns and clean session management.",
                    "keywords": ["Python", "FastAPI", "SQLAlchemy", "Architecture"],
                }
            elif "reading" in lower or "editorial" in lower:
                payload = {
                    "category": "Ideas & Reading",
                    "topic_tag": "Reading",
                    "summary": "Notes on calm editorial interfaces and knowledge synthesis.",
                    "keywords": ["Editorial UI", "Typography", "Knowledge Base"],
                }
            else:
                payload = {
                    "category": "AI and Machine Learning",
                    "topic_tag": "RAG",
                    "summary": "Covers grounded retrieval-augmented generation and vector similarity.",
                    "keywords": ["RAG", "Embeddings", "ChromaDB", "Grounding"],
                }
            return json.dumps(payload)

        if "quantum entanglement" in lower or "unrelated recipe" in lower:
            return "Your notes do not contain enough information to answer this question."

        return (
            "Based on your notes, retrieved chunks are ranked by cosine similarity and cited "
            "inline using numbered brackets [1]."
        )


@pytest.fixture(scope="session")
def shared_embedding_service() -> EmbeddingService:
    """Load local all-MiniLM-L6-v2 once across the test session."""
    return EmbeddingService("all-MiniLM-L6-v2", provider="local")


@pytest.fixture()
def api_client(
    tmp_path: Path,
    shared_embedding_service: EmbeddingService,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    """Yield a FastAPI TestClient wired to isolated temp SQLite and ChromaDB."""
    db_path = tmp_path / "kith_test.db"
    chroma_path = tmp_path / "chroma_test"
    monkeypatch.setenv("SEED_ON_STARTUP", "false")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "true")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(chroma_path))
    get_settings.cache_clear()

    engine = create_engine_for_url(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    vector_repo = VectorRepository(
        persist_directory=str(chroma_path),
        collection_name=f"test_{tmp_path.name}",
    )
    fake_llm = FakeLLMClient()

    app = create_app()

    def override_get_db() -> Iterator[Session]:
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_vector_repository] = lambda: vector_repo
    app.dependency_overrides[get_embedding_service] = lambda: shared_embedding_service
    app.dependency_overrides[get_llm_client] = lambda: fake_llm

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    get_settings.cache_clear()
    engine.dispose()
