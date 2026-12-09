"""Unit and integration tests for extraction, chunking, embeddings, ChromaDB modes, and DB engines."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import Settings
from app.db.database import create_engine_for_url
from app.repositories.vector_repository import PgVectorRepository, VectorRepository
from app.services.ai.chunking_service import chunk_text
from app.services.ai.embedding_service import EmbeddingService
from app.services.text_extractor import extract_text_from_bytes


def test_text_extraction_preserves_markdown_headings_and_rejects_bad_extensions() -> None:
    md_bytes = b"# Vector Indexing\n\n## \xc2\xa7 1 HNSW Graphs\nHierarchical Navigable Small World graphs."
    doc = extract_text_from_bytes("vector-indexing.md", md_bytes)
    assert doc.title == "Vector Indexing"
    assert doc.file_type == "md"
    assert "HNSW Graphs" in doc.content

    with pytest.raises(ValueError, match="Unsupported file type"):
        extract_text_from_bytes("archive.zip", b"123")


def test_chunking_respects_section_boundaries_and_overlap() -> None:
    long_para_1 = " ".join(f"alpha{i}" for i in range(250))
    long_para_2 = " ".join(f"beta{i}" for i in range(250))
    content = (
        f"# Architecture\n\n{long_para_1}\n\n{long_para_2}\n\n"
        "§ 2 Grounded Generation\n\nAlways cite sources inline using numbered brackets."
    )
    chunks = chunk_text(content, target_tokens=400, overlap_tokens=50)
    assert len(chunks) >= 3
    assert chunks[0].section == "Architecture"
    assert chunks[-1].section == "§ 2 Grounded Generation"
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    tail_words = chunks[0].text.split()[-10:]
    assert any(word in chunks[1].text for word in tail_words)


def test_embeddings_and_chromadb_category_filtering(tmp_path: Path) -> None:
    embedder = EmbeddingService("all-MiniLM-L6-v2", provider="local")
    repo = VectorRepository(persist_directory=str(tmp_path / "chroma"), collection_name="test_kith")

    chunks_ai = chunk_text(
        "# RAG Pipelines\n\n## § 1 Grounding\nRetrieve dense vector chunks with cosine similarity before prompting."
    )
    chunks_py = chunk_text(
        "# FastAPI Routes\n\n## § 1 Dependency Injection\nUse Depends(get_db) for SQLAlchemy session lifecycle."
    )

    emb_ai = embedder.embed_texts([c.text for c in chunks_ai])
    emb_py = embedder.embed_texts([c.text for c in chunks_py])
    assert len(emb_ai[0]) == 384

    repo.upsert_note_chunks(
        note_id="note-ai",
        user_id="user-1",
        category="AI & Machine Learning",
        title="RAG Pipelines",
        chunks=chunks_ai,
        embeddings=emb_ai,
    )
    repo.upsert_note_chunks(
        note_id="note-py",
        user_id="user-1",
        category="Python Engineering",
        title="FastAPI Routes",
        chunks=chunks_py,
        embeddings=emb_py,
    )
    assert repo.count_chunks() == len(chunks_ai) + len(chunks_py)

    q_emb = embedder.embed_query("How does cosine similarity grounding work in RAG?")
    all_hits = repo.query_similar(q_emb, user_id="user-1", top_k=5)
    assert all_hits[0].note_id == "note-ai"
    assert 0.0 <= all_hits[0].similarity <= 1.0

    filtered_hits = repo.query_similar(q_emb, user_id="user-1", top_k=5, category_filter="Python Engineering")
    assert len(filtered_hits) >= 1
    assert all(hit.category == "Python Engineering" for hit in filtered_hits)

    # Different user_id must see 0 chunks
    other_user_hits = repo.query_similar(q_emb, user_id="user-2", top_k=5)
    assert other_user_hits == []

    repo.delete_note_chunks("note-ai", user_id="user-1")
    assert repo.count_chunks() == len(chunks_py)


def test_vector_repository_cloud_mode_validation_and_wiring() -> None:
    with pytest.raises(ValueError, match="CHROMA_MODE=cloud requires"):
        VectorRepository(mode="cloud", api_key="ck-test", tenant=None, database="kith")

    fake_client = MagicMock()
    with patch("app.repositories.vector_repository.chromadb.CloudClient", return_value=fake_client) as cloud_cls:
        repo = VectorRepository(
            mode="cloud",
            api_key="ck-secret",
            tenant="tenant-uuid",
            database="kith-db",
            collection_name="kith_notes",
        )
        assert repo.mode == "cloud"
        cloud_cls.assert_called_once()
        kwargs = cloud_cls.call_args.kwargs
        assert kwargs["tenant"] == "tenant-uuid"
        assert kwargs["database"] == "kith-db"
        assert kwargs["api_key"] == "ck-secret"


def test_database_engine_args_for_sqlite_vs_postgresql() -> None:
    sqlite_engine = create_engine_for_url("sqlite:///:memory:")
    assert sqlite_engine.url.drivername == "sqlite"
    sqlite_engine.dispose()

    with patch("app.db.database.create_engine") as mock_create:
        mock_engine = MagicMock()
        mock_engine.url.drivername = "postgresql+psycopg"
        mock_create.return_value = mock_engine

        create_engine_for_url("postgresql+psycopg://user:pass@localhost:5432/kith")
        _, kwargs = mock_create.call_args
        assert "connect_args" not in kwargs
        assert kwargs.get("pool_pre_ping") is True


def test_resolved_vector_backend_auto_selects_pgvector_for_postgres() -> None:
    pg_settings = Settings(database_url="postgresql+psycopg://user:pass@localhost:5432/postgres", vector_backend=None)
    assert pg_settings.resolved_vector_backend == "pgvector"

    sqlite_settings = Settings(database_url="sqlite:///./data/kith.db", vector_backend=None)
    assert sqlite_settings.resolved_vector_backend == "chroma"

    pg_repo = PgVectorRepository(session_factory=MagicMock())
    assert pg_repo.mode == "pgvector"
    assert pg_repo.collection_name == "note_chunks"
