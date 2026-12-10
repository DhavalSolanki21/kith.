"""Pydantic v2 request, response, and LLM structured output schemas."""

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, PlainSerializer, field_validator


def _coerce_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        parsed = value
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _serialize_utc(value: datetime) -> str:
    return _coerce_utc(value).isoformat().replace("+00:00", "Z")


UTCDatetime = Annotated[
    datetime,
    BeforeValidator(_coerce_utc),
    PlainSerializer(_serialize_utc, return_type=str),
]


class CurrentUser(BaseModel):
    """Authenticated user identity extracted from Supabase JWT or dev bypass."""

    id: str
    email: str | None = None


class AuthConfigResponse(BaseModel):
    """Public Supabase client configuration exposed to the frontend."""

    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    auth_enabled: bool = False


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
        max_length=600,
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
    created_at: UTCDatetime
    updated_at: UTCDatetime


class NoteDetailResponse(NoteSummaryItem):
    """Full note representation returned by reader/detail and ingestion endpoints."""

    content: str


class CategoryFolder(BaseModel):
    """Symmetric category folder node containing sorted child notes."""

    id: str
    name: str
    note_count: int
    updated_at: UTCDatetime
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


class ChatHistoryTurn(BaseModel):
    """Single conversation turn passed for multi-turn RAG context."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    """Request payload for POST /api/chat."""

    query: str = Field(..., min_length=1, max_length=2000)
    category_filter: str | None = Field(default=None, max_length=120)
    note_id_filter: str | None = Field(default=None, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)
    history: list[ChatHistoryTurn] = Field(default_factory=list, max_length=16)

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
    session_id: str | None = None
    session_title: str | None = None
    cache_hit: bool = False
    latency_ms: float | None = None
    chunks_quarantined: int = 0


class ObservabilityMetricsResponse(BaseModel):
    """Per-user and system observability telemetry for semantic cache and RAG security."""

    cache_hits: int = 0
    cache_misses: int = 0
    cache_hit_rate_pct: float = 0.0
    avg_cached_latency_ms: float = 0.0
    avg_uncached_latency_ms: float = 0.0
    estimated_tokens_saved: int = 0
    security_scans_total: int = 0
    injections_blocked: int = 0
    chunks_quarantined: int = 0
    guard_status: str = "Active"


class ChatSessionCreate(BaseModel):
    """Payload for creating a new empty chat session."""

    title: str = Field(default="New chat", min_length=1, max_length=100)
    scope_category: str | None = Field(default=None, max_length=120)
    scope_note_id: str | None = Field(default=None, max_length=64)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        return cleaned or "New chat"


class ChatSessionRename(BaseModel):
    """Payload for renaming an existing chat session."""

    title: str = Field(..., min_length=1, max_length=100)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title cannot be empty.")
        return cleaned


class ChatMessageRead(BaseModel):
    """Serialized chat message returned inside a session detail response."""

    id: str
    role: Literal["user", "assistant"]
    content: str
    sources: list[ChatSource] = Field(default_factory=list)
    created_at: UTCDatetime


class ChatSessionSummary(BaseModel):
    """Compact chat session metadata for the thread switcher."""

    id: str
    title: str
    scope_category: str | None = None
    scope_note_id: str | None = None
    created_at: UTCDatetime
    updated_at: UTCDatetime


class ChatSessionDetail(ChatSessionSummary):
    """Full chat session with ordered messages."""

    messages: list[ChatMessageRead] = Field(default_factory=list)
