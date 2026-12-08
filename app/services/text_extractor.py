"""Text extraction for .md, .txt, and .pdf files preserving organized sections."""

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


def _normalize_extracted_lines(raw_text: str) -> str:
    """Reflow wrapped PDF prose lines while preserving headings, bullets, and paragraphs."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"-\n([a-z])", r"\1", normalized)
    blocks = re.split(r"\n{2,}", normalized)
    cleaned_blocks: list[str] = []

    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue

        rebuilt: list[str] = []
        buffer: list[str] = []

        def flush_buffer() -> None:
            if buffer:
                rebuilt.append(" ".join(buffer))
                buffer.clear()

        for line in lines:
            is_heading = (
                line.startswith("#")
                or line.startswith("§")
                or bool(re.match(r"^(?:Section|SECTION)\s+\d+", line))
            )
            is_bullet = bool(re.match(r"^([-*+•]|\d+[.)])\s+", line))
            if is_heading or is_bullet:
                flush_buffer()
                rebuilt.append(line)
            else:
                buffer.append(line)

        flush_buffer()
        cleaned_blocks.append("\n".join(rebuilt))

    return "\n\n".join(cleaned_blocks).strip()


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
        pages = [_normalize_extracted_lines(page.extract_text() or "") for page in reader.pages]
        content = "\n\n".join(p for p in pages if p).strip()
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
