"""Text extraction for .md, .txt, and .pdf files preserving section headings."""

from dataclasses import dataclass
import io
from pathlib import Path
import re

from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf"}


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


def _clean_pdf_text(pages_text: list[str]) -> str:
    """Normalize PDF page text while preserving paragraph and section structure."""
    cleaned_pages: list[str] = []
    for page in pages_text:
        normalized = page.replace("\r\n", "\n").replace("\r", "\n")
        # Collapse excessive blank lines while keeping paragraph boundaries
        normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
        if normalized:
            cleaned_pages.append(normalized)
    return "\n\n".join(cleaned_pages).strip()


def extract_text_from_bytes(filename: str, data: bytes) -> ExtractedDocument:
    """Extract UTF-8 text from .md, .txt, or .pdf bytes."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext or 'unknown'}'. Supported types: .md, .txt, .pdf."
        )
    if not data:
        raise ValueError("Uploaded file is empty.")

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        content = _clean_pdf_text(pages)
        if not content:
            raise ValueError("No extractable text found in the uploaded PDF.")
        return ExtractedDocument(
            title=_infer_title(filename, content),
            content=content,
            file_type="pdf",
        )

    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = data.decode("latin-1")

    content = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not content:
        raise ValueError("Uploaded note has no text content.")

    return ExtractedDocument(
        title=_infer_title(filename, content),
        content=content,
        file_type=ext.lstrip("."),
    )
