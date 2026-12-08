"""Structured note metadata extraction and category consolidation service."""

import logging
import re

from app.repositories.note_repository import normalize_category_key
from app.schemas.note import NoteMetadataExtraction
from app.services.llm_client import LLMClient, LLMError

logger = logging.getLogger(__name__)

_CATEGORY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "AI & Machine Learning": (
        "ai",
        "ml",
        "rag",
        "retrieval",
        "embedding",
        "embeddings",
        "vector",
        "hnsw",
        "llm",
        "transformer",
        "chromadb",
        "cosine",
        "semantic",
    ),
    "Python Engineering": (
        "python",
        "fastapi",
        "pydantic",
        "sqlalchemy",
        "uvicorn",
        "sqlite",
        "async",
        "dependency injection",
        "pytest",
        "typing",
    ),
    "Ideas & Reading": (
        "reading",
        "book",
        "essay",
        "notes",
        "journal",
        "reflection",
        "idea",
        "design",
        "architecture",
        "workflow",
    ),
}

_STOPWORDS = {
    "about", "after", "all", "also", "and", "any", "are", "because", "between",
    "both", "but", "can", "could", "did", "does", "each", "first", "for",
    "from", "get", "had", "has", "have", "her", "here", "his", "how", "into",
    "its", "just", "let", "may", "more", "most", "new", "not", "notes", "now",
    "only", "other", "our", "out", "over", "per", "put", "see", "she",
    "should", "since", "some", "such", "than", "that", "the", "their", "them",
    "then", "there", "these", "they", "this", "through", "too", "two", "under",
    "use", "used", "using", "very", "was", "way", "what", "when", "where",
    "which", "while", "who", "will", "with", "without", "would", "you", "your",
}


def consolidate_category_name(candidate: str, existing_categories: list[str]) -> str:
    """Match a candidate category to an existing folder if semantically equivalent."""
    clean_candidate = " ".join(candidate.strip().split()) or "General"
    candidate_key = normalize_category_key(clean_candidate)
    candidate_tokens = {
        tok for tok in candidate_key.split() if tok not in {"and", "the", "of", "for"}
    }

    for existing in existing_categories:
        existing_key = normalize_category_key(existing)
        if existing_key == candidate_key:
            return existing
        existing_tokens = {
            tok for tok in existing_key.split() if tok not in {"and", "the", "of", "for"}
        }
        if not candidate_tokens or not existing_tokens:
            continue
        overlap = len(candidate_tokens & existing_tokens)
        union = len(candidate_tokens | existing_tokens)
        if candidate_tokens == existing_tokens or (union > 0 and overlap / union >= 0.65):
            return existing

    return clean_candidate


class MetadataService:
    """Extracts structured note metadata via LLM with deterministic offline fallback."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client or LLMClient()

    def extract_metadata(
        self,
        *,
        title: str,
        content: str,
        existing_categories: list[str],
        preferred_category: str | None = None,
    ) -> NoteMetadataExtraction:
        """Extract category, topic_tag, summary, and keywords from note content."""
        if self.llm_client.is_configured():
            try:
                extracted = self._extract_via_llm(
                    title=title,
                    content=content,
                    existing_categories=existing_categories,
                )
                chosen_category = preferred_category or extracted.category
                consolidated = consolidate_category_name(chosen_category, existing_categories)
                return extracted.model_copy(update={"category": consolidated})
            except LLMError as exc:
                logger.warning("LLM metadata extraction failed; using fallback: %s", exc)

        fallback = self._heuristic_extract(
            title=title,
            content=content,
            existing_categories=existing_categories,
        )
        if preferred_category and preferred_category.strip():
            consolidated = consolidate_category_name(preferred_category, existing_categories)
            fallback = fallback.model_copy(update={"category": consolidated})
        return fallback

    def _extract_via_llm(
        self,
        *,
        title: str,
        content: str,
        existing_categories: list[str],
    ) -> NoteMetadataExtraction:
        categories_list = ", ".join(existing_categories) if existing_categories else "None yet"
        system_prompt = (
            "You are a precise knowledge management classifier. "
            "Extract structured metadata from the provided note and return ONLY valid JSON matching:\n"
            '{"category": str, "topic_tag": str, "summary": str, "keywords": [str, ...]}\n'
            "Rules:\n"
            "- Reuse one of the existing categories whenever semantically equivalent so folders stay consolidated.\n"
            "- topic_tag must be 1 to 2 concise words (e.g., 'RAG', 'FastAPI', 'Embeddings', 'Reading').\n"
            "- summary must be 1 to 2 factual sentences based strictly on the note.\n"
            "- keywords must contain 3 to 6 concise technical concepts."
        )
        excerpt = content[:6000]
        user_prompt = (
            f"Existing categories: {categories_list}\n\n"
            f"Note title: {title}\n\n"
            f"Note content:\n{excerpt}"
        )
        return self.llm_client.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=NoteMetadataExtraction,
            temperature=0.1,
        )

    def _heuristic_extract(
        self,
        *,
        title: str,
        content: str,
        existing_categories: list[str],
    ) -> NoteMetadataExtraction:
        """Deterministic metadata extraction when no LLM API key is available."""
        combined = f"{title}\n{content}".lower()
        title_lower = title.lower()

        best_category = "General"
        best_score = 0
        for candidate_cat, triggers in _CATEGORY_SYNONYMS.items():
            score = 0
            for trigger in triggers:
                pattern = rf"\b{re.escape(trigger)}\b"
                if re.search(pattern, title_lower):
                    score += 3
                elif re.search(pattern, combined):
                    score += 1
            if score > best_score:
                best_score = score
                best_category = candidate_cat

        consolidated_category = consolidate_category_name(best_category, existing_categories)

        # Infer concise 1-2 word topic_tag from headings/title/domain keywords
        topic_tag = self._infer_topic_tag(title, combined)

        # Build 1-2 sentence factual summary from clean prose lines
        summary = self._infer_summary(title, content)

        # Extract 3-6 candidate keywords
        keywords = self._infer_keywords(title, content, topic_tag)

        return NoteMetadataExtraction(
            category=consolidated_category,
            topic_tag=topic_tag,
            summary=summary,
            keywords=keywords,
        )

    @staticmethod
    def _infer_topic_tag(title: str, lower_combined: str) -> str:
        title_lower = title.lower()
        priority_tags = [
            ("RAG", ("rag", "retrieval-augmented", "retrieval augmented")),
            ("Embeddings", ("embedding", "embeddings", "sentence-transformers", "minilm")),
            ("Vector DB", ("chromadb", "hnsw", "vector store")),
            ("FastAPI", ("fastapi", "uvicorn", "dependency injection")),
            ("SQLAlchemy", ("sqlalchemy", "sqlite", "session")),
            ("Reading", ("reading", "book", "essay")),
        ]
        best_tag = None
        best_score = 0
        for tag, needles in priority_tags:
            score = 0
            for needle in needles:
                pattern = rf"\b{re.escape(needle)}\b"
                if re.search(pattern, title_lower):
                    score += 3
                elif re.search(pattern, lower_combined):
                    score += 1
            if score > best_score:
                best_score = score
                best_tag = tag
        if best_tag:
            return best_tag

        words = [w for w in re.findall(r"[A-Za-z0-9]+", title) if len(w) > 2]
        return " ".join(words[:2]).title() if words else "Notes"

    @staticmethod
    def _infer_summary(title: str, content: str) -> str:
        lines = []
        for raw_line in content.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            if stripped.startswith("#") or stripped.startswith("```") or stripped.startswith("---"):
                continue
            stripped = re.sub(r"^[-*+]\s+", "", stripped)
            stripped = re.sub(r"`([^`]+)`", r"\1", stripped)
            if len(stripped) >= 15:
                lines.append(stripped)
            if len(lines) >= 2:
                break

        joined = " ".join(lines).strip()
        if len(joined) < 12:
            joined = f"Personal knowledge note covering {title}."
        sentences = re.split(r"(?<=[.!?])\s+", joined)
        summary = " ".join(sentences[:2]).strip()
        if len(summary) < 10:
            summary = f"Structured notes on {title}."
        return summary[:450]

    @staticmethod
    def _infer_keywords(title: str, content: str, topic_tag: str) -> list[str]:
        tokens = re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", f"{title} {content}")
        counts: dict[str, int] = {}
        display_form: dict[str, str] = {}
        for tok in tokens:
            low = tok.lower()
            if low in _STOPWORDS:
                continue
            counts[low] = counts.get(low, 0) + 1
            if low not in display_form:
                display_form[low] = tok

        ranked = sorted(counts.keys(), key=lambda k: (-counts[k], k))
        keywords: list[str] = []
        seen: set[str] = set()

        for candidate in [topic_tag] + [display_form[k] for k in ranked]:
            norm = candidate.strip()
            if norm and norm.lower() not in seen:
                seen.add(norm.lower())
                keywords.append(norm[:40])
            if len(keywords) >= 5:
                break

        defaults = ["Knowledge Base", "Semantic Search", "Notes"]
        for d in defaults:
            if len(keywords) >= 3:
                break
            if d.lower() not in seen:
                seen.add(d.lower())
                keywords.append(d)

        return keywords[:6]
