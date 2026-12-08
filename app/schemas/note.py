"""Pydantic v2 schemas for notes, metadata extraction, tree views, and search."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class NoteMetadataExtraction(BaseModel):
    """Strict schema validated against LLM structured metadata extraction outputs."""

    category: str = Field(
        ...,
        min_length=2,
        max_length=80,
        description="Primary folder name for symmetric organization.",
    )
    topic_tag: str = Field(
        ...,
        min_length=1,
        max_length=40,
        description="Concise 1-2 word topic badge (e.g., RAG, FastAPI, Embeddings).",
    )
    summary: str = Field(
        ...,
        min_length=10,
        max_length=500,
        description="1-2 sentence factual summary of the note.",
    )
    keywords: list[str] = Field(
        ...,
        min_length=3,
        max_length=6,
        description="3-6 key technical concepts covered in the note.",
    )

    @field_validator("category", "summary")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("topic_tag")
    @classmethod
    def _normalize_topic_tag(cls, value: str) -> str:
        words = [w for w in value.strip().split() if w]
        if not words:
            raise ValueError("topic_tag cannot be empty.")
        return " ".join(words[:2])[:40]

    @field_validator("keywords")
    @classmethod
    def _clean_keywords(cls, values: list[str]) -> list[str]:
        seen: set[str] = set()
        cleaned: list[str] = []
        for item in values:
            norm = " ".join(item.strip().split())
            if norm and norm.lower() not in seen:
                seen.add(norm.lower())
                cleaned.append(norm[:48])
        if len(cleaned) < 3:
            raise ValueError("At least 3 distinct keywords are required.")
        return cleaned[:6]


class NoteCreateRequest(BaseModel):
    """Payload for creating a raw Markdown note via the editor or API."""

    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)
    category: str | None = Field(default=None, max_length=80)

    @field_validator("title", "content")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Value cannot be blank.")
        return value.strip()


class NoteSummaryItem(BaseModel):
    """Compact note representation displayed in the symmetric tree and search."""

    id: str
    title: str
    filename: str
    file_type: str
    category: str
    topic_tag: str
    summary: str
    keywords: list[str]
    chunk_count: int
    status: str
    created_at: datetime
    updated_at: datetime


class NoteDetailResponse(NoteSummaryItem):
    """Full note representation returned by reader/detail and ingestion endpoints."""

    content: str


class CategoryFolder(BaseModel):
    """Symmetric category folder node containing sorted child notes."""

    id: str
    name: str
    note_count: int
    updated_at: datetime
    notes: list[NoteSummaryItem]


class NoteTreeResponse(BaseModel):
    """Full hierarchical response for GET /api/notes/tree."""

    total_notes: int
    total_categories: int
    folders: list[CategoryFolder]


class SearchResultItem(BaseModel):
    """Single note hit from semantic or keyword search."""

    note: NoteSummaryItem
    similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    matched_section: str | None = None
    snippet: str


class SearchResponse(BaseModel):
    """Search endpoint response payload."""

    query: str
    mode: Literal["semantic", "keyword"]
    total: int
    results: list[SearchResultItem]
