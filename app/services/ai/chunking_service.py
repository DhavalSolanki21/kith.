"""Section-aware overlapping semantic chunker for knowledge notes."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class TextChunk:
    """A single overlapping semantic chunk with section provenance."""

    text: str
    section: str
    chunk_index: int
    token_count: int


_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_SECTION_SIGN_RE = re.compile(r"^(§\s*\d+(?:\.\d+)*[^\n]*?)\s*$")
_ALL_CAPS_HEADING_RE = re.compile(r"^[A-Z][A-Z0-9 &,/()-]{2,60}$")


def count_tokens(text: str) -> int:
    """Estimate token count cleanly using whitespace/word-piece heuristic."""
    words = re.findall(r"\S+", text)
    return len(words)


def _detect_heading(line: str) -> str | None:
    stripped = line.strip()
    md_match = _MD_HEADING_RE.match(stripped)
    if md_match:
        return md_match.group(2).strip()[:120]
    sec_match = _SECTION_SIGN_RE.match(stripped)
    if sec_match:
        return sec_match.group(1).strip()[:120]
    if (
        4 <= len(stripped) <= 64
        and not any(ch.islower() for ch in stripped)
        and not stripped.endswith(".")
        and "|" not in stripped
        and _ALL_CAPS_HEADING_RE.match(stripped)
        and sum(1 for ch in stripped if ch.isalpha()) >= 3
    ):
        return stripped[:120]
    return None


def _split_into_sections(content: str, default_section: str = "Overview") -> list[tuple[str, str]]:
    """Group note text into (section_label, section_body) tuples."""
    sections: list[tuple[str, list[str]]] = []
    current_label = default_section
    current_lines: list[str] = []

    for line in content.splitlines():
        heading = _detect_heading(line)
        if heading:
            if current_lines and "\n".join(current_lines).strip():
                sections.append((current_label, current_lines))
            current_label = heading
            current_lines = [line]
        else:
            current_lines.append(line)

    if current_lines and "\n".join(current_lines).strip():
        sections.append((current_label, current_lines))

    return [(label, "\n".join(lines).strip()) for label, lines in sections if "\n".join(lines).strip()]


def _tail_overlap_words(text: str, overlap_tokens: int) -> str:
    if overlap_tokens <= 0:
        return ""
    words = re.findall(r"\S+", text)
    if not words:
        return ""
    return " ".join(words[-overlap_tokens:])


def _split_oversized_paragraph(
    paragraph: str,
    target_tokens: int,
    overlap_tokens: int,
) -> list[str]:
    words = re.findall(r"\S+", paragraph)
    if len(words) <= target_tokens:
        return [paragraph]

    step = max(1, target_tokens - min(overlap_tokens, target_tokens // 2))
    pieces: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + target_tokens)
        pieces.append(" ".join(words[start:end]))
        if end >= len(words):
            break
        start += step
    return pieces


def chunk_text(
    content: str,
    *,
    target_tokens: int = 400,
    overlap_tokens: int = 50,
    default_section: str = "Overview",
) -> list[TextChunk]:
    """Split note content into ~400-token chunks with 50-token overlap respecting headings."""
    cleaned = content.strip()
    if not cleaned:
        return []

    sections = _split_into_sections(cleaned, default_section=default_section)
    chunks: list[TextChunk] = []
    chunk_idx = 0

    for section_label, section_body in sections:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", section_body) if p.strip()]
        expanded_units: list[str] = []
        for para in paragraphs:
            expanded_units.extend(_split_oversized_paragraph(para, target_tokens, overlap_tokens))

        current_parts: list[str] = []
        current_tokens = 0

        for unit in expanded_units:
            unit_tokens = count_tokens(unit)
            if current_parts and (current_tokens + unit_tokens > target_tokens):
                chunk_body = "\n\n".join(current_parts).strip()
                chunks.append(
                    TextChunk(
                        text=chunk_body,
                        section=section_label,
                        chunk_index=chunk_idx,
                        token_count=count_tokens(chunk_body),
                    )
                )
                chunk_idx += 1

                overlap_prefix = _tail_overlap_words(chunk_body, overlap_tokens)
                if overlap_prefix and (count_tokens(overlap_prefix) + unit_tokens <= target_tokens):
                    current_parts = [overlap_prefix, unit]
                    current_tokens = count_tokens(overlap_prefix) + unit_tokens
                else:
                    current_parts = [unit]
                    current_tokens = unit_tokens
            else:
                current_parts.append(unit)
                current_tokens += unit_tokens

        if current_parts:
            chunk_body = "\n\n".join(current_parts).strip()
            chunks.append(
                TextChunk(
                    text=chunk_body,
                    section=section_label,
                    chunk_index=chunk_idx,
                    token_count=count_tokens(chunk_body),
                )
            )
            chunk_idx += 1

    return chunks
