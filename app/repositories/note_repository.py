"""Relational repository for categories and knowledge notes (SQLite & PostgreSQL)."""

import json
import re
from datetime import datetime, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.domain import Category, Note, ensure_utc


def normalize_category_key(name: str) -> str:
    """Normalize a category name into a canonical lookup key for consolidation."""
    cleaned = name.strip().lower()
    cleaned = cleaned.replace("&", " and ")
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or "general"


class NoteRepository:
    """Encapsulates all relational database operations for notes and categories."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_categories(self) -> list[Category]:
        """Return all existing categories ordered alphabetically."""
        stmt = select(Category).order_by(Category.name.asc())
        return list(self.db.scalars(stmt).all())

    def find_matching_category(self, candidate_name: str) -> Category | None:
        """Find an existing category matching canonical key or strong token equivalence."""
        candidate_key = normalize_category_key(candidate_name)
        exact = self.db.scalar(
            select(Category).where(Category.normalized_name == candidate_key)
        )
        if exact is not None:
            return exact

        candidate_tokens = {t for t in candidate_key.split() if t not in {"and", "the", "of", "for"}}
        if not candidate_tokens:
            return None

        for existing in self.list_categories():
            existing_tokens = {
                t for t in existing.normalized_name.split() if t not in {"and", "the", "of", "for"}
            }
            if not existing_tokens:
                continue
            if candidate_tokens == existing_tokens:
                return existing
            overlap = len(candidate_tokens & existing_tokens)
            union = len(candidate_tokens | existing_tokens)
            if union > 0 and (overlap / union) >= 0.65:
                return existing
        return None

    def get_or_create_category(self, name: str) -> Category:
        """Consolidate against existing categories or create a clean new folder."""
        clean_name = " ".join(name.strip().split()) or "General"
        matched = self.find_matching_category(clean_name)
        if matched is not None:
            return matched

        category = Category(
            name=clean_name[:120],
            normalized_name=normalize_category_key(clean_name)[:120],
        )
        self.db.add(category)
        self.db.commit()
        self.db.refresh(category)
        return category

    def create_note(
        self,
        *,
        title: str,
        filename: str,
        file_type: str,
        content: str,
        category_name: str,
        topic_tag: str,
        summary: str,
        keywords: list[str],
        chunk_count: int,
        status: str = "Indexed",
    ) -> Note:
        """Create and persist a new note under its consolidated category."""
        category = self.get_or_create_category(category_name)
        now = datetime.now(timezone.utc)
        note = Note(
            title=title[:255],
            filename=filename[:255],
            file_type=file_type[:16],
            content=content,
            category_id=category.id,
            topic_tag=topic_tag[:64],
            summary=summary,
            keywords_json=json.dumps(keywords),
            chunk_count=chunk_count,
            status=status,
            created_at=now,
            updated_at=now,
        )
        self.db.add(note)
        self.db.commit()
        self.db.refresh(note)
        _ = note.category_rel
        return note

    def get_note(self, note_id: str) -> Note | None:
        """Fetch a single note by ID with its category relationship loaded."""
        stmt = (
            select(Note)
            .options(joinedload(Note.category_rel))
            .where(Note.id == note_id)
        )
        return self.db.scalar(stmt)

    def get_note_by_filename(self, filename: str) -> Note | None:
        """Fetch a single note by exact filename."""
        stmt = (
            select(Note)
            .options(joinedload(Note.category_rel))
            .where(Note.filename == filename)
        )
        return self.db.scalar(stmt)

    def get_notes_by_ids(self, note_ids: list[str]) -> dict[str, Note]:
        """Fetch multiple notes keyed by ID."""
        if not note_ids:
            return {}
        stmt = (
            select(Note)
            .options(joinedload(Note.category_rel))
            .where(Note.id.in_(note_ids))
        )
        notes = self.db.scalars(stmt).all()
        return {note.id: note for note in notes}

    def list_notes_grouped_by_category(
        self,
        sort: str = "updated_desc",
    ) -> list[tuple[Category, list[Note]]]:
        """Return categories paired with their sorted notes for symmetric tree rendering."""
        stmt = select(Note).options(joinedload(Note.category_rel))
        if sort == "updated_asc":
            stmt = stmt.order_by(Note.updated_at.asc())
        elif sort == "title_asc":
            stmt = stmt.order_by(func.lower(Note.title).asc())
        else:
            stmt = stmt.order_by(Note.updated_at.desc())

        notes = list(self.db.scalars(stmt).all())
        grouped: dict[str, tuple[Category, list[Note]]] = {}
        for note in notes:
            cat = note.category_rel
            if cat.id not in grouped:
                grouped[cat.id] = (cat, [])
            grouped[cat.id][1].append(note)

        folders = list(grouped.values())
        if sort == "title_asc":
            folders.sort(key=lambda pair: pair[0].name.lower())
        elif sort == "updated_asc":
            folders.sort(key=lambda pair: min(ensure_utc(n.updated_at) for n in pair[1]))
        else:
            folders.sort(
                key=lambda pair: max(ensure_utc(n.updated_at) for n in pair[1]),
                reverse=True,
            )
        return folders

    def update_note_index(
        self,
        note_id: str,
        *,
        category_name: str,
        topic_tag: str,
        summary: str,
        keywords: list[str],
        chunk_count: int,
        status: str = "Indexed",
    ) -> Note | None:
        """Update a note's extracted metadata and indexing stats during re-indexing."""
        note = self.get_note(note_id)
        if note is None:
            return None

        old_category_id = note.category_id
        new_category = self.get_or_create_category(category_name)
        note.category_id = new_category.id
        note.topic_tag = topic_tag[:64]
        note.summary = summary
        note.keywords_json = json.dumps(keywords)
        note.chunk_count = chunk_count
        note.status = status
        note.updated_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(note)
        _ = note.category_rel

        if old_category_id != new_category.id:
            self._prune_empty_category(old_category_id)

        return note

    def delete_note(self, note_id: str) -> bool:
        """Delete a note by ID and prune its category if now empty."""
        note = self.get_note(note_id)
        if note is None:
            return False

        category_id = note.category_id
        self.db.delete(note)
        self.db.commit()
        self._prune_empty_category(category_id)
        return True

    def _prune_empty_category(self, category_id: str) -> None:
        """Delete a category folder if zero notes remain in it."""
        remaining = self.db.scalar(
            select(func.count(Note.id)).where(Note.category_id == category_id)
        )
        if remaining == 0:
            category = self.db.get(Category, category_id)
            if category is not None:
                self.db.delete(category)
                self.db.commit()

    def search_notes_keyword(self, query: str, limit: int = 10) -> list[Note]:
        """Case-insensitive keyword search matching all query tokens across note fields."""
        terms = [t for t in query.strip().split() if t]
        if not terms:
            return []

        token_filters = []
        for raw_term in terms:
            pattern = f"%{raw_term}%"
            token_filters.append(
                or_(
                    Note.title.ilike(pattern),
                    Note.filename.ilike(pattern),
                    Note.topic_tag.ilike(pattern),
                    Note.summary.ilike(pattern),
                    Note.keywords_json.ilike(pattern),
                    Note.content.ilike(pattern),
                    Category.name.ilike(pattern),
                )
            )

        stmt = (
            select(Note)
            .join(Category)
            .options(joinedload(Note.category_rel))
            .where(and_(*token_filters))
            .order_by(Note.updated_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def count_notes(self) -> int:
        """Return total number of stored notes."""
        return int(self.db.scalar(select(func.count(Note.id))) or 0)
