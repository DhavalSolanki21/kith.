"""Unit and integration tests for text extraction, chunking, embeddings, and ChromaDB retrieval."""

from pathlib import Path

from app.services.chunking_service import chunk_text
from app.services.embedding_service import EmbeddingService
from app.services.text_extractor import extract_text_from_bytes
from app.repositories.vector_repository import VectorRepository


def test_text_extraction_preserves_markdown_headings_and_rejects_bad_extensions() -> None:
    md_bytes = b"# Vector Indexing\n\n## \xc2\xa7 1 HNSW Graphs\nHierarchical Navigable Small World graphs."
    doc = extract_text_from_bytes("vector-indexing.md", md_bytes)
    assert doc.title == "Vector Indexing"
    assert doc.file_type == "md"
    assert "HNSW Graphs" in doc.content

    try:
        extract_text_from_bytes("archive.zip", b"123")
        assert False, "Expected ValueError for unsupported extension"
    except ValueError as exc:
        assert "Unsupported file type" in str(exc)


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
    # Verify overlap between chunk 0 and chunk 1 in the same section
    tail_words = chunks[0].text.split()[-10:]
    assert any(word in chunks[1].text for word in tail_words)


def test_embeddings_and_chromadb_category_filtering(tmp_path: Path) -> None:
    embedder = EmbeddingService("all-MiniLM-L6-v2")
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
        category="AI & Machine Learning",
        title="RAG Pipelines",
        chunks=chunks_ai,
        embeddings=emb_ai,
    )
    repo.upsert_note_chunks(
        note_id="note-py",
        category="Python Engineering",
        title="FastAPI Routes",
        chunks=chunks_py,
        embeddings=emb_py,
    )
    assert repo.count_chunks() == len(chunks_ai) + len(chunks_py)

    q_emb = embedder.embed_query("How does cosine similarity grounding work in RAG?")
    all_hits = repo.query_similar(q_emb, top_k=5)
    assert all_hits[0].note_id == "note-ai"
    assert 0.0 <= all_hits[0].similarity <= 1.0

    filtered_hits = repo.query_similar(q_emb, top_k=5, category_filter="Python Engineering")
    assert len(filtered_hits) >= 1
    assert all(hit.category == "Python Engineering" for hit in filtered_hits)

    repo.delete_note_chunks("note-ai")
    assert repo.count_chunks() == len(chunks_py)
