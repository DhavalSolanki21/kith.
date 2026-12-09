"""Text extraction for .md, .txt, and .pdf files preserving organized sections."""

from dataclasses import dataclass
import io
from pathlib import Path
import re

from docx import Document
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".md", ".markdown", ".txt", ".pdf", ".docx", ".csv", ".json", ".rst", ".log"}

_ALL_CAPS_HEADING_RE = re.compile(r"^[A-Z][A-Z0-9 &,/()-]{2,60}$")


@dataclass(frozen=True)
class ExtractedDocument:
    """Clean extracted text and inferred metadata from an uploaded or raw note."""

    title: str
    content: str
    file_type: str


def _infer_title(filename: str, content: str) -> str:
    """Prefer the first Markdown H1 heading, otherwise fall back to filename stem."""
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            heading = stripped[2:].strip()
            if heading:
                return heading[:200]
    stem = Path(filename).stem.strip()
    return stem[:200] or "Untitled Note"


def _clean_pdf_line(line: str) -> str:
    """Normalize common pypdf spacing glitches and bullet characters."""
    cleaned = line.strip()
    # Normalize bullet symbols into clean Markdown list markers
    cleaned = re.sub(r"^[•●▪◦]\s*", "- ", cleaned)
    # Add space after 'Label:Value' (avoiding URLs like http:// or https://)
    cleaned = re.sub(
        r"^([A-Za-z][A-Za-z0-9 &/+()-]{1,32}):(?!//)([A-Za-z0-9])",
        r"\1: \2",
        cleaned,
    )
    # Separate glued trailing years or link labels from PDF span merges
    cleaned = re.sub(r"([a-z])((?:19|20)\d{2})\b", r"\1 \2", cleaned)
    cleaned = re.sub(r"([a-z])(GitHub|LinkedIn)\b", r"\1 — \2", cleaned)
    cleaned = re.sub(r"\b(Limited|Ltd\.|Inc\.|Corp\.)([A-Z][a-z])", r"\1, \2", cleaned)
    return cleaned


def _is_all_caps_heading(line: str) -> bool:
    if len(line) < 4 or len(line) > 64:
        return False
    if any(ch.islower() for ch in line):
        return False
    if line.endswith(".") or "|" in line or "@" in line:
        return False
    if not _ALL_CAPS_HEADING_RE.match(line):
        return False
    alpha_count = sum(1 for ch in line if ch.isalpha())
    return alpha_count >= 3


def _should_join_wrapped_lines(prev_line: str, curr_line: str) -> bool:
    """Join lines only when prev_line clearly wrapped mid-sentence."""
    if not prev_line or not curr_line:
        return False
    if prev_line.startswith(("#", "§", "- ", "* ")) or "|" in prev_line:
        return False
    if curr_line.startswith(("#", "§", "- ", "* ")) or _is_all_caps_heading(curr_line):
        return False
    if prev_line[-1] in ".!?:;)" or prev_line[-1].isdigit():
        return False
    return curr_line[0].islower()


def _normalize_extracted_lines(raw_text: str) -> str:
    """Reflow wrapped PDF prose lines while preserving headings, bullets, and sections."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"-\n([a-z])", r"\1", normalized)

    raw_lines = [_clean_pdf_line(ln) for ln in normalized.splitlines()]
    lines = [ln for ln in raw_lines if ln]
    if not lines:
        return ""

    rebuilt: list[str] = []
    for line in lines:
        if _is_all_caps_heading(line):
            heading = f"## {line}"
            if rebuilt and rebuilt[-1] != "":
                rebuilt.append("")
            rebuilt.append(heading)
            continue

        if rebuilt and _should_join_wrapped_lines(rebuilt[-1], line):
            rebuilt[-1] = f"{rebuilt[-1]} {line}"
        else:
            rebuilt.append(line)

    return "\n".join(rebuilt).strip()


def extract_text_from_bytes(filename: str, data: bytes) -> ExtractedDocument:
    """Extract UTF-8 text from .md, .txt, or .pdf bytes."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        supported_list = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(
            f"Unsupported file type '{ext or 'unknown'}'. Supported types: {supported_list}."
        )
    if not data:
        raise ValueError("Uploaded file is empty.")

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        pages = [_normalize_extracted_lines(page.extract_text() or "") for page in reader.pages]
        content = "\n\n".join(p for p in pages if p).strip()
        if not content:
            raise ValueError("No extractable text found in the uploaded PDF.")
        return ExtractedDocument(
            title=_infer_title(filename, content),
            content=content,
            file_type="pdf",
        )

    if ext == ".docx":
        doc = Document(io.BytesIO(data))
        parts: list[str] = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                parts.append(text)
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        content = _normalize_extracted_lines("\n\n".join(parts))
        if not content:
            raise ValueError("No extractable text found in the uploaded Word document.")
        return ExtractedDocument(
            title=_infer_title(filename, content),
            content=content,
            file_type="docx",
        )

    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = data.decode("latin-1")

    content = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not content:
        raise ValueError("Uploaded note has no text content.")

    if ext == ".txt":
        content = _normalize_extracted_lines(content)

    return ExtractedDocument(
        title=_infer_title(filename, content),
        content=content,
        file_type=ext.lstrip("."),
    )
