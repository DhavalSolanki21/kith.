"""Pydantic v2 schemas for grounded RAG chat requests, citations, and responses."""

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """Request payload for POST /api/chat."""

    query: str = Field(..., min_length=1, max_length=2000)
    category_filter: str | None = Field(default=None, max_length=120)
    note_id_filter: str | None = Field(default=None, max_length=64)

    @field_validator("query")
    @classmethod
    def _clean_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Query cannot be blank.")
        return cleaned

    @field_validator("category_filter", "note_id_filter")
    @classmethod
    def _empty_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class ChatSource(BaseModel):
    """Single cited chunk source returned alongside a grounded RAG response."""

    index: int = Field(..., ge=1)
    note_id: str
    note_title: str
    note_filename: str
    category: str
    section: str
    snippet: str
    similarity: float = Field(..., ge=0.0, le=1.0)


class ChatResponse(BaseModel):
    """Structured RAG response with inline-cited answer and cosine-ranked sources."""

    answer: str
    sources: list[ChatSource]
    scope_label: str = "All notes"
    grounded: bool = True
