"""Structured note metadata extraction and category consolidation service."""

import logging
import re

from app.core.prompts import METADATA_EXTRACTION_SYSTEM_PROMPT
from app.models.schemas import NoteMetadataExtraction
from app.repositories.note_repository import normalize_category_key
from app.services.ai.llm_client import LLMClient, LLMError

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
        "postgresql",
        "async",
        "dependency injection",
        "pytest",
        "typing",
    ),
    "Ideas & Reading": (
        "reading",
        "book",
        "essay",
        "journal",
        "reflection",
        "editorial",
        "typography",
        "design",
        "workflow",
    ),
    "Profile & Resume": (
        "resume",
        "curriculum vitae",
        "professional summary",
        "technical skills",
        "experience",
        "education",
        "certifications",
        "intern",
        "bachelor",
        "diploma",
    ),
}

_STOPWORDS = {
    "about", "achievements", "after", "all", "also", "and", "any", "are",
    "because", "between", "both", "but", "can", "category", "certifications",
    "core", "could", "did", "does", "during", "each", "education", "experience",
    "first", "for", "from", "get", "had", "has", "have", "her", "here", "his",
    "how", "into", "its", "just", "key", "let", "main", "may", "more", "most",
    "new", "not", "note", "notes", "now", "only", "other", "our", "out", "over",
    "overview", "per", "professional", "projects", "put", "section", "see",
    "she", "should", "since", "skills", "some", "such", "summary", "technical",
    "than", "that", "the", "their", "them", "then", "there", "these", "they",
    "this", "through", "title", "too", "two", "under", "use", "used", "using",
    "very", "was", "way", "what", "when", "where", "which", "while", "who",
    "will", "with", "without", "would", "you", "your",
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


def _build_llm_excerpt(content: str, max_chars: int = 12000) -> str:
    """Preserve start, headings outline, and tail for long documents."""
    if len(content) <= max_chars:
        return content
    headings = [
        line.strip()
        for line in content.splitlines()
        if line.strip().startswith("#") or line.strip().startswith("§")
    ]
    outline = "\n".join(headings[:30])
    head = content[:6500].rstrip()
    tail = content[-3500:].lstrip()
    return f"{head}\n\n[Section Outline]\n{outline}\n\n[Ending Excerpt]\n{tail}"


class MetadataService:
    """Extracts structured note metadata via LLM with rich offline fallback."""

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
        excerpt = _build_llm_excerpt(content)
        user_prompt = (
            f"Existing categories: {categories_list}\n\n"
            f"Note title: {title}\n\n"
            f"Note content:\n{excerpt}"
        )
        return self.llm_client.generate_structured(
            system_prompt=METADATA_EXTRACTION_SYSTEM_PROMPT,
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
        topic_tag = self._infer_topic_tag(title, combined)
        summary = self._infer_summary(title, content)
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
            ("SQLAlchemy", ("sqlalchemy", "sqlite", "postgresql", "session")),
            ("Reading", ("reading", "book", "essay")),
            ("Resume", ("resume", "professional summary", "technical skills", "education")),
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
        prose_sentences: list[str] = []
        in_code = False
        for raw_line in content.splitlines():
            stripped = raw_line.strip()
            if stripped.startswith("```"):
                in_code = not in_code
                continue
            if in_code or not stripped:
                continue
            if stripped.startswith("#") or stripped.startswith("§") or stripped.startswith("---"):
                continue
            cleaned = re.sub(r"^([-*+]|\d+\.)\s+", "", stripped)
            cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
            cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
            if len(cleaned) < 20:
                continue
            for sent in re.split(r"(?<=[.!?])\s+", cleaned):
                sent_clean = sent.strip()
                if len(sent_clean) >= 20:
                    prose_sentences.append(sent_clean)
                if len(prose_sentences) >= 2:
                    break
            if len(prose_sentences) >= 2:
                break

        if not prose_sentences:
            return f"Structured knowledge note covering {title}."

        summary = " ".join(prose_sentences[:2]).strip()
        if not summary.endswith((".", "!", "?")):
            summary += "."
        return summary[:520]

    @staticmethod
    def _infer_keywords(title: str, content: str, topic_tag: str) -> list[str]:
        candidates: list[str] = []
        # 1. Backticked inline technical identifiers
        for code_tok in re.findall(r"`([A-Za-z0-9_.:/-]{2,32})`", content):
            if code_tok.lower() not in _STOPWORDS:
                candidates.append(code_tok)

        # 2. Acronyms and CamelCase/PascalCase terms (e.g. RAG, HNSW, ChromaDB, FastAPI, SQLite)
        for tech_tok in re.findall(r"\b(?:[A-Z]{2,}[A-Za-z0-9]*|[A-Z][a-z]+[A-Z][A-Za-z0-9]*)\b", f"{title} {content}"):
            if tech_tok.lower() not in _STOPWORDS:
                candidates.append(tech_tok)

        # 3. High-frequency meaningful non-stopword terms
        tokens = re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", f"{title} {content}")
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
        ordered_pool = [topic_tag] + candidates + [display_form[k] for k in ranked]

        keywords: list[str] = []
        seen: set[str] = set()
        for item in ordered_pool:
            norm = " ".join(item.strip().split())
            if not norm or norm.lower() in _STOPWORDS:
                continue
            if norm.lower() not in seen:
                seen.add(norm.lower())
                keywords.append(norm[:40])
            if len(keywords) >= 5:
                break

        for fallback_kw in ("Knowledge Base", "Semantic Search", "Notes"):
            if len(keywords) >= 3:
                break
            if fallback_kw.lower() not in seen:
                seen.add(fallback_kw.lower())
                keywords.append(fallback_kw)

        return keywords[:6]
