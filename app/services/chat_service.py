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


def _format_snippet(text: str, *, section: str = "", max_chars: int = 320) -> str:
    cleaned = re.sub(r"(?m)^#{1,6}\s+", "", text)
    if section:
        cleaned = re.sub(rf"^\s*{re.escape(section)}\s*", "", cleaned, count=1)
    collapsed = re.sub(r"\s+", " ", cleaned).strip()
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1].rstrip() + "…"


def _format_full_section_text(text: str, *, section: str = "", max_chars: int = 1800) -> str:
    """Clean Markdown heading noise while preserving full readable lines for fallback answers."""
    cleaned = re.sub(r"(?m)^#{1,6}\s+", "", text).strip()
    if section:
        cleaned = re.sub(rf"^\s*{re.escape(section)}\s*", "", cleaned, count=1).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 1].rstrip() + "…"


def _is_holistic_or_count_query(query: str) -> bool:
    lower = query.lower()
    triggers = (
        "how many",
        "how much",
        "list all",
        "summarize",
        "summary",
        "overview",
        "this resume",
        "my resume",
        "this note",
        "this document",
        "all projects",
    )
    return any(t in lower for t in triggers)


def _lexical_boost_score(query: str, chunk: RetrievedChunk) -> float:
    """Small lexical match boost for section titles and exact keywords."""
    terms = [t.lower() for t in re.findall(r"[A-Za-z0-9]{3,}", query)]
    if not terms:
        return chunk.similarity
    haystack = f"{chunk.title} {chunk.section} {chunk.text}".lower()
    hits = sum(1 for t in terms if t in haystack)
    section_hits = sum(1 for t in terms if t in chunk.section.lower())
    boost = min(0.45, hits * 0.03 + section_hits * 0.28)
    return min(1.0, round(chunk.similarity + boost, 4))


class ChatService:
    """Retrieves scoped chunks from ChromaDB and generates strictly cited RAG answers."""

    def __init__(
        self,
        *,
        note_repo: NoteRepository,
        vector_repo: VectorRepository,
        embedding_service: EmbeddingService,
        llm_client: LLMClient | None = None,
        top_k: int = 6,
    ) -> None:
        self.note_repo = note_repo
        self.vector_repo = vector_repo
        self.embedding_service = embedding_service
        self.llm_client = llm_client or LLMClient()
        self.top_k = top_k

    @staticmethod
    def _contextualize_retrieval_query(query: str, history: list) -> str:
        """Expand short/ambiguous follow-up queries with recent user context for ChromaDB retrieval."""
        if not history:
            return query
        word_count = len(query.split())
        follow_up_cues = (
            "them", "those", "these", "that", "it", "short", "describe",
            "descriptions", "elaborate", "explain", "more", "second", "first",
            "third", "details", "compare", "list",
        )
        lower = query.lower()
        is_follow_up = word_count <= 9 or any(cue in lower for cue in follow_up_cues)
        if not is_follow_up:
            return query

        prior_user_msgs = [
            turn.content.strip()
            for turn in history[-6:]
            if turn.role == "user" and turn.content.strip()
        ]
        if not prior_user_msgs:
            return query
        return f"{prior_user_msgs[-1]} {query}"

    def answer_question(self, request: ChatRequest, *, user_id: str) -> ChatResponse:
        """Retrieve user-scoped chunks and produce a conversational, grounded, inline-cited answer."""
        scope_label = self._resolve_scope_label(
            user_id=user_id,
            category_filter=request.category_filter,
            note_id_filter=request.note_id_filter,
        )

        retrieval_query = self._contextualize_retrieval_query(request.query, request.history)
        query_embedding = self.embedding_service.embed_query(retrieval_query)
        raw_chunks = self.vector_repo.query_similar(
            query_embedding,
            user_id=user_id,
            top_k=max(self.top_k + 4, 12),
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

        reranked = sorted(
            raw_chunks,
            key=lambda c: _lexical_boost_score(retrieval_query, c),
            reverse=True,
        )
        # Deduplicate identical chunks (e.g. if the same note was uploaded more than once)
        seen_content: set[tuple[str, str, str]] = set()
        deduped: list[RetrievedChunk] = []
        for chunk in reranked:
            sig = (chunk.title, chunk.section, chunk.text.strip()[:200])
            if sig not in seen_content:
                seen_content.add(sig)
                deduped.append(chunk)

        # When scoped to a single note or holistic/counting query, retain all retrieved sections of top match
        if request.note_id_filter or _is_holistic_or_count_query(retrieval_query):
            ordered_chunks = deduped[: max(self.top_k, 8)]
        else:
            relevant = [c for c in deduped if _lexical_boost_score(retrieval_query, c) >= 0.14]
            ordered_chunks = (relevant or deduped[:3])[: self.top_k]

        notes_map = self.note_repo.get_notes_by_ids([c.note_id for c in ordered_chunks], user_id=user_id)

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

        history_payload = [
            {"role": turn.role, "content": turn.content}
            for turn in request.history[-8:]
        ]

        if self.llm_client.is_configured():
            try:
                answer = self.llm_client.generate_text(
                    system_prompt=GROUNDED_RAG_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    history=history_payload,
                    temperature=0.2,
                    json_mode=False,
                )
                return ChatResponse(
                    answer=answer,
                    sources=sources,
                    scope_label=scope_label,
                    grounded=True,
                )
            except LLMError as exc:
                logger.error("LLM chat generation failed: %s", exc)
                return ChatResponse(
                    answer=(
                        f"Unable to generate a conversational response from `{self.llm_client.settings.llm_provider}` "
                        f"({exc}). Please verify your API key in `.env` and restart the server."
                    ),
                    sources=sources,
                    scope_label=scope_label,
                    grounded=False,
                )

        fallback_answer = self._extractive_fallback(
            query=retrieval_query,
            chunks=ordered_chunks,
            sources=sources,
            is_scoped=bool(request.note_id_filter),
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
        user_id: str,
        category_filter: str | None,
        note_id_filter: str | None,
    ) -> str:
        if note_id_filter:
            note = self.note_repo.get_note(note_id_filter, user_id=user_id)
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
        is_scoped: bool = False,
    ) -> str:
        top_sim = chunks[0].similarity if chunks else 0.0
        if not is_scoped and top_sim < 0.08:
            return (
                "Your notes do not contain enough information to answer this question "
                f"with confidence (highest match: {top_sim:.2f})."
            )

        query_terms = {t.lower() for t in re.findall(r"[A-Za-z0-9]{3,}", query)}
        section_matched = [
            (chunk, src)
            for chunk, src in zip(chunks, sources)
            if any(t in src.section.lower() for t in query_terms)
        ]

        selected_pairs = section_matched if section_matched else list(zip(chunks, sources))[:3]
        lines = []
        for chunk, source in selected_pairs:
            body = _format_full_section_text(chunk.text, section=source.section)
            lines.append(f"### {source.section} [{source.index}]\n{body}")
        return "\n\n".join(lines)
