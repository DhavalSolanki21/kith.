"""Tenant-scoped semantic cache using PostgreSQL pgvector with SQLite cosine fallback."""

from dataclasses import dataclass
import json
import math
import re

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.models.domain import SemanticCacheEntry, utc_now
from app.models.schemas import ChatSource


def build_scope_key(
    category_filter: str | None = None,
    note_id_filter: str | None = None,
) -> str:
    """Build deterministic scope key for cache partitioning."""
    if note_id_filter:
        return f"note:{note_id_filter}"
    if category_filter:
        return f"category:{category_filter}"
    return "all"


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def _parse_embedding(raw: list[float] | str) -> list[float]:
    if isinstance(raw, list):
        return [float(x) for x in raw]
    if isinstance(raw, str):
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [float(x) for x in parsed]
    return []


@dataclass
class SemanticCacheHit:
    """Matched cached RAG response with similarity score."""

    entry_id: str
    response_text: str
    sources: list[ChatSource]
    similarity: float


class SemanticCacheService:
    """Stores and retrieves per-user scoped RAG responses safely."""

    @staticmethod
    def _is_postgres(db: Session) -> bool:
        bind = db.get_bind()
        return bool(bind is not None and bind.dialect.name == "postgresql")

    def lookup(
        self,
        db: Session,
        *,
        user_id: str,
        scope_key: str,
        query_embedding: list[float],
        threshold: float = 0.92,
    ) -> SemanticCacheHit | None:
        """Find best matching cached entry strictly scoped to user_id and scope_key."""
        if not query_embedding:
            return None

        best_entry: SemanticCacheEntry | None = None
        best_sim = 0.0

        if self._is_postgres(db):
            dist_col = SemanticCacheEntry.query_embedding.cosine_distance(query_embedding).label("dist")
            stmt = (
                select(SemanticCacheEntry, dist_col)
                .where(
                    SemanticCacheEntry.user_id == user_id,
                    SemanticCacheEntry.scope_key == scope_key,
                )
                .order_by(dist_col.asc())
                .limit(1)
            )
            row = db.execute(stmt).first()
            if row is not None:
                entry, dist = row
                sim = max(0.0, min(1.0, 1.0 - float(dist)))
                if sim >= threshold:
                    best_entry = entry
                    best_sim = sim
        else:
            stmt = select(SemanticCacheEntry).where(
                SemanticCacheEntry.user_id == user_id,
                SemanticCacheEntry.scope_key == scope_key,
            )
            candidates = list(db.scalars(stmt).all())
            for entry in candidates:
                emb = _parse_embedding(entry.query_embedding)
                sim = _cosine_similarity(query_embedding, emb)
                if sim >= threshold and sim > best_sim:
                    best_sim = sim
                    best_entry = entry

        if best_entry is None:
            return None

        best_entry.hit_count += 1
        best_entry.last_hit_at = utc_now()
        db.add(best_entry)
        db.commit()

        raw_sources = json.loads(best_entry.sources_json) if best_entry.sources_json else []
        sources = [ChatSource(**s) for s in raw_sources]
        return SemanticCacheHit(
            entry_id=best_entry.id,
            response_text=best_entry.response_text,
            sources=sources,
            similarity=round(best_sim, 4),
        )

    def store(
        self,
        db: Session,
        *,
        user_id: str,
        scope_key: str,
        query_text: str,
        query_embedding: list[float],
        response_text: str,
        sources: list[ChatSource],
        cited_note_ids: list[str],
    ) -> SemanticCacheEntry:
        """Persist a verified clean RAG response into semantic_cache."""
        stored_embedding: list[float] | str = (
            [float(x) for x in query_embedding]
            if self._is_postgres(db)
            else json.dumps([float(x) for x in query_embedding])
        )
        entry = SemanticCacheEntry(
            user_id=user_id,
            scope_key=scope_key,
            query_text=query_text,
            query_embedding=stored_embedding,
            response_text=response_text,
            sources_json=json.dumps([s.model_dump() for s in sources]),
            cited_note_ids_json=json.dumps(sorted(set(cited_note_ids))),
            hit_count=0,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry

    def invalidate_for_note(
        self,
        db: Session,
        *,
        user_id: str,
        note_id: str,
        category: str | None = None,
    ) -> int:
        """Invalidate cached answers for user_id affected by note creation/update/deletion."""
        # Escape LIKE wildcards in note_id just in case
        safe_id = re.sub(r"([%_\\])", r"\\\1", note_id)
        conditions = [
            SemanticCacheEntry.scope_key == "all",
            SemanticCacheEntry.scope_key == f"note:{note_id}",
            SemanticCacheEntry.cited_note_ids_json.like(f'%"{safe_id}"%', escape="\\"),
        ]
        if category:
            conditions.append(SemanticCacheEntry.scope_key == f"category:{category}")

        stmt = delete(SemanticCacheEntry).where(
            SemanticCacheEntry.user_id == user_id,
            or_(*conditions),
        )
        result = db.execute(stmt)
        db.commit()
        return int(result.rowcount or 0)
