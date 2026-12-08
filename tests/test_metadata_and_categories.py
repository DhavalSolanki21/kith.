"""Unit tests for Pydantic metadata extraction validation and category consolidation."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.note import NoteMetadataExtraction
from app.services.llm_client import LLMClient, LLMError
from app.services.metadata_service import MetadataService, consolidate_category_name


def test_note_metadata_schema_validation_normalizes_and_enforces_bounds() -> None:
    meta = NoteMetadataExtraction(
        category="  AI & Machine Learning  ",
        topic_tag="Retrieval Augmented Generation",
        summary="  Covers grounded generation with vector citations.  ",
        keywords=["RAG", "rag", "Embeddings", "ChromaDB", "Cosine Similarity"],
    )
    assert meta.category == "AI & Machine Learning"
    # topic_tag must be normalized to <= 2 words
    assert meta.topic_tag == "Retrieval Augmented"
    # duplicate 'rag' removed
    assert meta.keywords == ["RAG", "Embeddings", "ChromaDB", "Cosine Similarity"]

    with pytest.raises(ValidationError):
        NoteMetadataExtraction(
            category="AI",
            topic_tag="RAG",
            summary="Too few keywords provided here.",
            keywords=["RAG", "Vectors"],
        )


def test_category_consolidation_reuses_semantically_equivalent_folders() -> None:
    existing = ["AI & Machine Learning", "Python Engineering", "Ideas & Reading"]

    assert consolidate_category_name("ai and machine learning", existing) == "AI & Machine Learning"
    assert consolidate_category_name("Machine Learning", existing) == "AI & Machine Learning"
    assert consolidate_category_name("Python   Engineering", existing) == "Python Engineering"
    assert consolidate_category_name("Distributed Systems", existing) == "Distributed Systems"


class _StubLLMClient(LLMClient):
    def __init__(self, payload: NoteMetadataExtraction | None = None, should_fail: bool = False) -> None:
        super().__init__(Settings(llm_provider="groq", groq_api_key="test-key"))
        self._payload = payload
        self._should_fail = should_fail

    def generate_structured(self, system_prompt, user_prompt, schema, *, temperature=0.1):
        if self._should_fail:
            raise LLMError("Simulated upstream failure")
        return self._payload


def test_metadata_service_uses_llm_and_consolidates_category() -> None:
    stub_payload = NoteMetadataExtraction(
        category="AI and Machine Learning",
        topic_tag="RAG",
        summary="Explains retrieval-augmented generation pipelines with vector search.",
        keywords=["RAG", "ChromaDB", "Embeddings", "Citations"],
    )
    service = MetadataService(llm_client=_StubLLMClient(payload=stub_payload))

    result = service.extract_metadata(
        title="Grounded RAG",
        content="# RAG\nRetrieve chunks before prompting the LLM.",
        existing_categories=["AI & Machine Learning", "Python Engineering"],
    )
    assert result.category == "AI & Machine Learning"
    assert result.topic_tag == "RAG"
    assert len(result.keywords) == 4


def test_metadata_service_falls_back_cleanly_on_llm_error() -> None:
    service = MetadataService(llm_client=_StubLLMClient(should_fail=True))

    result = service.extract_metadata(
        title="FastAPI Lifespan Patterns",
        content="# FastAPI\nUse lifespan context managers to initialize SQLAlchemy and embeddings.",
        existing_categories=["Python Engineering"],
    )
    assert result.category == "Python Engineering"
    assert result.topic_tag == "FastAPI"
    assert len(result.keywords) >= 3
    assert len(result.summary) >= 10
