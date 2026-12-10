"""End-to-end note ingestion, re-indexing, deletion, and symmetric tree orchestration."""

import json
import re

from app.core.config import Settings, get_settings
from app.models.domain import Note, ensure_utc
from app.models.schemas import (
    CategoryFolder,
    NoteDetailResponse,
    NoteSummaryItem,
    NoteTreeResponse,
)
from app.repositories.note_repository import NoteRepository
from app.repositories.vector_repository import VectorRepository
from app.services.ai.chunking_service import chunk_text
from app.services.ai.embedding_service import EmbeddingService
from app.services.ai.metadata_service import MetadataService
from app.services.security_guard import sanitize_untrusted_text
from app.services.semantic_cache import SemanticCacheService
from app.services.text_extractor import extract_text_from_bytes


def _parse_keywords(keywords_json: str) -> list[str]:
    try:
        parsed = json.loads(keywords_json)
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    except json.JSONDecodeError:
        pass
    return []


def note_to_summary(note: Note) -> NoteSummaryItem:
    """Convert a SQLAlchemy Note ORM row into a NoteSummaryItem schema with UTC timestamps."""
    return NoteSummaryItem(
        id=note.id,
        title=note.title,
        filename=note.filename,
        file_type=note.file_type,
        category=note.category_rel.name,
        topic_tag=note.topic_tag,
        summary=note.summary,
        keywords=_parse_keywords(note.keywords_json),
        chunk_count=note.chunk_count,
        status=note.status,
        created_at=ensure_utc(note.created_at),
        updated_at=ensure_utc(note.updated_at),
    )


def note_to_detail(note: Note) -> NoteDetailResponse:
    """Convert a SQLAlchemy Note ORM row into a full NoteDetailResponse schema."""
    summary_item = note_to_summary(note)
    return NoteDetailResponse(**summary_item.model_dump(), content=note.content)


def _safe_md_filename(title: str) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|]+", "-", title.strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .-")
    if not cleaned:
        cleaned = "Untitled Note"
    if not cleaned.lower().endswith(".md"):
        cleaned = f"{cleaned}.md"
    return cleaned[:240]


class IngestionService:
    """Orchestrates text extraction, LLM classification, chunking, embedding, and persistence."""

    def __init__(
        self,
        *,
        note_repo: NoteRepository,
        vector_repo: VectorRepository,
        embedding_service: EmbeddingService,
        metadata_service: MetadataService,
        semantic_cache: SemanticCacheService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.note_repo = note_repo
        self.vector_repo = vector_repo
        self.embedding_service = embedding_service
        self.metadata_service = metadata_service
        self.semantic_cache = semantic_cache or SemanticCacheService()
        self.settings = settings or get_settings()

    def ingest_file(self, *, user_id: str, filename: str, data: bytes) -> NoteDetailResponse:
        """Extract, classify, chunk, embed, and store an uploaded .md, .txt, or .pdf note."""
        extracted = extract_text_from_bytes(filename=filename, data=data)
        return self._persist_and_index(
            user_id=user_id,
            title=extracted.title,
            filename=filename.strip() or f"{extracted.title}.{extracted.file_type}",
            file_type=extracted.file_type,
            content=extracted.content,
            preferred_category=None,
        )

    def create_note(
        self,
        *,
        user_id: str,
        title: str,
        content: str,
        category: str | None = None,
    ) -> NoteDetailResponse:
        """Create and index a raw Markdown note."""
        clean_title = title.strip()
        filename = _safe_md_filename(clean_title)
        return self._persist_and_index(
            user_id=user_id,
            title=clean_title,
            filename=filename,
            file_type="md",
            content=content.strip(),
            preferred_category=category.strip() if category and category.strip() else None,
        )

    def _persist_and_index(
        self,
        *,
        user_id: str,
        title: str,
        filename: str,
        file_type: str,
        content: str,
        preferred_category: str | None,
    ) -> NoteDetailResponse:
        content = sanitize_untrusted_text(content)
        existing_categories = [c.name for c in self.note_repo.list_categories(user_id=user_id)]
        metadata = self.metadata_service.extract_metadata(
            title=title,
            content=content,
            existing_categories=existing_categories,
            preferred_category=preferred_category,
        )

        chunks = chunk_text(
            content,
            target_tokens=self.settings.chunk_token_target,
            overlap_tokens=self.settings.chunk_token_overlap,
        )
        embeddings = self.embedding_service.embed_texts([c.text for c in chunks])

        note = self.note_repo.create_note(
            user_id=user_id,
            title=title,
            filename=filename,
            file_type=file_type,
            content=content,
            category_name=metadata.category,
            topic_tag=metadata.topic_tag,
            summary=metadata.summary,
            keywords=metadata.keywords,
            chunk_count=len(chunks),
            status="Indexed",
        )
        try:
            self.vector_repo.upsert_note_chunks(
                note_id=note.id,
                user_id=user_id,
                category=note.category_rel.name,
                title=note.title,
                chunks=chunks,
                embeddings=embeddings,
            )
        except Exception:
            self.note_repo.delete_note(note.id, user_id=user_id)
            raise

        self.semantic_cache.invalidate_for_note(
            self.note_repo.db,
            user_id=user_id,
            note_id=note.id,
            category=note.category_rel.name,
        )
        return note_to_detail(note)

    def reindex_note(self, note_id: str, *, user_id: str) -> NoteDetailResponse | None:
        """Re-extract metadata, re-chunk, and refresh ChromaDB vectors for a user's note."""
        existing = self.note_repo.get_note(note_id, user_id=user_id)
        if existing is None:
            return None

        other_categories = [c.name for c in self.note_repo.list_categories(user_id=user_id)]
        metadata = self.metadata_service.extract_metadata(
            title=existing.title,
            content=existing.content,
            existing_categories=other_categories,
            preferred_category=None,
        )
        chunks = chunk_text(
            existing.content,
            target_tokens=self.settings.chunk_token_target,
            overlap_tokens=self.settings.chunk_token_overlap,
        )
        embeddings = self.embedding_service.embed_texts([c.text for c in chunks])

        updated = self.note_repo.update_note_index(
            note_id,
            user_id=user_id,
            category_name=metadata.category,
            topic_tag=metadata.topic_tag,
            summary=metadata.summary,
            keywords=metadata.keywords,
            chunk_count=len(chunks),
            status="Indexed",
        )
        if updated is None:
            return None

        self.vector_repo.upsert_note_chunks(
            note_id=updated.id,
            user_id=user_id,
            category=updated.category_rel.name,
            title=updated.title,
            chunks=chunks,
            embeddings=embeddings,
        )
        self.semantic_cache.invalidate_for_note(
            self.note_repo.db,
            user_id=user_id,
            note_id=updated.id,
            category=updated.category_rel.name,
        )
        return note_to_detail(updated)

    def delete_note(self, note_id: str, *, user_id: str) -> bool:
        """Remove note vectors from ChromaDB and record from relational storage."""
        existing = self.note_repo.get_note(note_id, user_id=user_id)
        if existing is None:
            return False
        category_name = existing.category_rel.name if existing.category_rel else None
        self.vector_repo.delete_note_chunks(note_id, user_id=user_id)
        deleted = self.note_repo.delete_note(note_id, user_id=user_id)
        if deleted:
            self.semantic_cache.invalidate_for_note(
                self.note_repo.db,
                user_id=user_id,
                note_id=note_id,
                category=category_name,
            )
        return deleted

    def get_tree(self, *, user_id: str, sort: str = "updated_desc") -> NoteTreeResponse:
        """Build the user's symmetric category folder tree sorted according to request."""
        grouped = self.note_repo.list_notes_grouped_by_category(user_id=user_id, sort=sort)
        folders: list[CategoryFolder] = []
        total_notes = 0
        for category, notes in grouped:
            total_notes += len(notes)
            latest_update = max(ensure_utc(n.updated_at) for n in notes)
            folders.append(
                CategoryFolder(
                    id=category.id,
                    name=category.name,
                    note_count=len(notes),
                    updated_at=latest_update,
                    notes=[note_to_summary(n) for n in notes],
                )
            )
        return NoteTreeResponse(
            total_notes=total_notes,
            total_categories=len(folders),
            folders=folders,
        )
