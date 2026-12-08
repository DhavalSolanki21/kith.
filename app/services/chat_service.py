"""Grounded RAG chat orchestration with ChromaDB scope filtering and inline citations."""

import logging
import re

from app.core.prompts import GROUNDED_RAG_SYSTEM_PROMPT
from app.models.schemas import ChatRequest, ChatResponse, ChatSource
from app.repositories.note_repository import NoteRepository
from app.repositories.vector_repository import RetrievedChunk, VectorRepository
from app.services.ai.embedding_service import EmbeddingService
from app.services.ai.llm_client import LLMClient, LLMError

logger = logging.getLogger(__name__)


def _format_snippet(text: str, *, section: str = "", max_chars: int = 300) -> str:
    cleaned = re.sub(r"(?m)^#{1,6}\s+", "", text)
    if section:
        cleaned = re.sub(rf"^\s*{re.escape(section)}\s*", "", cleaned, count=1)
    collapsed = re.sub(r"\s+", " ", cleaned).strip()
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1].rstrip() + "…"


class ChatService:
    """Retrieves scoped chunks from ChromaDB and generates strictly cited RAG answers."""

    def __init__(
        self,
        *,
        note_repo: NoteRepository,
        vector_repo: VectorRepository,
        embedding_service: EmbeddingService,
        llm_client: LLMClient | None = None,
        top_k: int = 5,
    ) -> None:
        self.note_repo = note_repo
        self.vector_repo = vector_repo
        self.embedding_service = embedding_service
        self.llm_client = llm_client or LLMClient()
        self.top_k = top_k

    def answer_question(self, request: ChatRequest) -> ChatResponse:
        """Retrieve scoped chunks and produce an organized, grounded, inline-cited answer."""
        scope_label = self._resolve_scope_label(
            category_filter=request.category_filter,
            note_id_filter=request.note_id_filter,
        )

        query_embedding = self.embedding_service.embed_query(request.query)
        raw_chunks = self.vector_repo.query_similar(
            query_embedding,
            top_k=max(self.top_k + 3, 8),
            category_filter=request.category_filter,
            note_id_filter=request.note_id_filter,
        )

        if not raw_chunks:
            return ChatResponse(
                answer=(
                    "Your notes do not contain enough information to answer this question "
                    f"within the selected scope ({scope_label})."
                ),
                sources=[],
                scope_label=scope_label,
                grounded=True,
            )

        sorted_chunks = sorted(raw_chunks, key=lambda c: c.similarity, reverse=True)
        relevant = [c for c in sorted_chunks if c.similarity >= 0.18]
        ordered_chunks = (relevant or sorted_chunks)[: self.top_k]

        notes_map = self.note_repo.get_notes_by_ids([c.note_id for c in ordered_chunks])

        sources: list[ChatSource] = []
        context_blocks: list[str] = []
        for idx, chunk in enumerate(ordered_chunks, start=1):
            note = notes_map.get(chunk.note_id)
            filename = note.filename if note is not None else f"{chunk.title}.md"
            sources.append(
                ChatSource(
                    index=idx,
                    note_id=chunk.note_id,
                    note_title=chunk.title,
                    note_filename=filename,
                    category=chunk.category,
                    section=chunk.section,
                    snippet=_format_snippet(chunk.text, section=chunk.section),
                    similarity=round(chunk.similarity, 2),
                )
            )
            context_blocks.append(
                f"[{idx}] Title: {chunk.title} | Category: {chunk.category} | "
                f"Section: {chunk.section} | Cosine: {chunk.similarity:.2f}\n"
                f"{chunk.text}"
            )

        context_str = "\n\n---\n\n".join(context_blocks)
        user_prompt = (
            f"Scope: {scope_label}\n"
            f"Question: {request.query}\n\n"
            f"Note Excerpts:\n{context_str}"
        )

        if self.llm_client.is_configured():
            try:
                answer = self.llm_client.generate_text(
                    system_prompt=GROUNDED_RAG_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    temperature=0.1,
                    json_mode=False,
                )
                return ChatResponse(
                    answer=answer,
                    sources=sources,
                    scope_label=scope_label,
                    grounded=True,
                )
            except LLMError as exc:
                logger.warning("LLM chat generation failed; using grounded extractive fallback: %s", exc)

        fallback_answer = self._extractive_fallback(
            chunks=ordered_chunks,
            sources=sources,
        )
        return ChatResponse(
            answer=fallback_answer,
            sources=sources,
            scope_label=scope_label,
            grounded=True,
        )

    def _resolve_scope_label(
        self,
        *,
        category_filter: str | None,
        note_id_filter: str | None,
    ) -> str:
        if note_id_filter:
            note = self.note_repo.get_note(note_id_filter)
            if note is not None:
                return note.filename
            return "Selected note"
        if category_filter:
            return category_filter
        return "All notes"

    @staticmethod
    def _extractive_fallback(
        *,
        chunks: list[RetrievedChunk],
        sources: list[ChatSource],
    ) -> str:
        top_sim = chunks[0].similarity if chunks else 0.0
        if top_sim < 0.18:
            return (
                "Your notes do not contain enough information to answer this question "
                f"with confidence (highest match: {top_sim:.2f})."
            )

        lines = []
        for source in sources[:3]:
            lines.append(f"- **{source.section}** — {source.snippet} [{source.index}]")
        return "\n".join(lines)
