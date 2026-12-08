"""Hybrid semantic (ChromaDB) and keyword (SQLite) note search service."""

import re
from typing import Literal

from app.repositories.note_repository import NoteRepository
from app.repositories.vector_repository import RetrievedChunk, VectorRepository
from app.schemas.note import SearchResponse, SearchResultItem
from app.services.embedding_service import EmbeddingService
from app.services.ingestion_service import note_to_summary


def _make_snippet(text: str, max_chars: int = 220) -> str:
    cleaned = re.sub(r"(?m)^#{1,6}\s+", "", text)
    collapsed = re.sub(r"\s+", " ", cleaned).strip()
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1].rstrip() + "…"


def _keyword_snippet(content: str, summary: str, query: str, max_chars: int = 220) -> str:
    idx = content.lower().find(query.lower())
    if idx == -1:
        return _make_snippet(summary or content, max_chars=max_chars)
    start = max(0, idx - 60)
    end = min(len(content), idx + len(query) + 140)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(content) else ""
    return prefix + _make_snippet(content[start:end], max_chars=max_chars) + suffix


class SearchService:
    """Executes semantic cosine retrieval or SQLite keyword fallback search."""

    def __init__(
        self,
        *,
        note_repo: NoteRepository,
        vector_repo: VectorRepository,
        embedding_service: EmbeddingService,
    ) -> None:
        self.note_repo = note_repo
        self.vector_repo = vector_repo
        self.embedding_service = embedding_service

    def search(
        self,
        query: str,
        *,
        mode: Literal["semantic", "keyword"] = "semantic",
        limit: int = 10,
    ) -> SearchResponse:
        clean_query = query.strip()
        if not clean_query:
            return SearchResponse(query="", mode=mode, total=0, results=[])

        if mode == "keyword":
            return self._keyword_search(clean_query, limit=limit)
        return self._semantic_search(clean_query, limit=limit)

    def _semantic_search(self, query: str, *, limit: int) -> SearchResponse:
        query_embedding = self.embedding_service.embed_query(query)
        raw_hits = self.vector_repo.query_similar(
            query_embedding,
            top_k=max(limit * 4, 20),
        )

        best_by_note: dict[str, RetrievedChunk] = {}
        for hit in raw_hits:
            if hit.note_id not in best_by_note or hit.similarity > best_by_note[hit.note_id].similarity:
                best_by_note[hit.note_id] = hit

        ordered_hits = sorted(
            best_by_note.values(),
            key=lambda h: h.similarity,
            reverse=True,
        )[:limit]

        notes_map = self.note_repo.get_notes_by_ids([h.note_id for h in ordered_hits])
        results: list[SearchResultItem] = []
        for hit in ordered_hits:
            note = notes_map.get(hit.note_id)
            if note is None:
                continue
            results.append(
                SearchResultItem(
                    note=note_to_summary(note),
                    similarity=round(hit.similarity, 2),
                    matched_section=hit.section,
                    snippet=_make_snippet(hit.text),
                )
            )

        return SearchResponse(
            query=query,
            mode="semantic",
            total=len(results),
            results=results,
        )

    def _keyword_search(self, query: str, *, limit: int) -> SearchResponse:
        notes = self.note_repo.search_notes_keyword(query, limit=limit)
        results = [
            SearchResultItem(
                note=note_to_summary(note),
                similarity=None,
                matched_section=None,
                snippet=_keyword_snippet(note.content, note.summary, query),
            )
            for note in notes
        ]
        return SearchResponse(
            query=query,
            mode="keyword",
            total=len(results),
            results=results,
        )
