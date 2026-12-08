"""Grounded RAG chat orchestration with ChromaDB scope filtering and inline citations."""

import logging
import re

from app.repositories.note_repository import NoteRepository
from app.repositories.vector_repository import RetrievedChunk, VectorRepository
from app.schemas.chat import ChatRequest, ChatResponse, ChatSource
from app.services.embedding_service import EmbeddingService
from app.services.llm_client import LLMClient, LLMError

logger = logging.getLogger(__name__)

GROUNDED_SYSTEM_PROMPT = """You are kith., a strictly grounded personal knowledge assistant.
Answer the user's question ONLY using the numbered note excerpts provided in the context.

        Strict rules:
1. Rely exclusively on the provided note excerpts. Never use outside knowledge or invent facts.
2. Cite sources inline using numbered brackets matching the excerpt numbers, e.g. [1] or [1][2].
3. End every answer with a concise `References:` summary line listing the cited excerpt numbers and titles used (e.g. `References: [1] Retrieval-augmented generation.md`), in addition to the structured source cards.
4. If the provided note excerpts do not contain enough information to answer the question, explicitly state: "Your notes do not contain enough information to answer this question." and briefly state what topic is missing.
5. Keep the tone calm, precise, and direct."""


def _format_snippet(text: str, max_chars: int = 240) -> str:
    cleaned = re.sub(r"(?m)^#{1,6}\s+", "", text)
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
        """Retrieve scoped chunks and produce a grounded, inline-cited answer."""
        scope_label = self._resolve_scope_label(
            category_filter=request.category_filter,
            note_id_filter=request.note_id_filter,
        )

        query_embedding = self.embedding_service.embed_query(request.query)
        chunks = self.vector_repo.query_similar(
            query_embedding,
            top_k=self.top_k,
            category_filter=request.category_filter,
            note_id_filter=request.note_id_filter,
        )

        if not chunks:
            return ChatResponse(
                answer=(
                    "Your notes do not contain enough information to answer this question "
                    f"within the selected scope ({scope_label})."
                ),
                sources=[],
                scope_label=scope_label,
                grounded=True,
            )

        # Ensure chunks remain sorted by descending similarity and indexed 1..N
        ordered_chunks = sorted(chunks, key=lambda c: c.similarity, reverse=True)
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
                    snippet=_format_snippet(chunk.text),
                    similarity=round(chunk.similarity, 2),
                )
            )
            context_blocks.append(
                f"[{idx}] Title: {chunk.title} | Category: {chunk.category} | "
                f"Section: {chunk.section} | Similarity: {chunk.similarity:.2f}\n"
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
                    system_prompt=GROUNDED_SYSTEM_PROMPT,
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
            query=request.query,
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
        query: str,
        chunks: list[RetrievedChunk],
        sources: list[ChatSource],
    ) -> str:
        top_sim = chunks[0].similarity if chunks else 0.0
        if top_sim < 0.20:
            return (
                "Your notes do not contain enough information to answer this question "
                f"with confidence (highest match: {top_sim:.2f})."
            )

        lines = []
        for source in sources[:3]:
            lines.append(
                f"{source.snippet} [{source.index}]"
            )
        return "\n\n".join(lines)
