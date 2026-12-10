"""XML-sandboxed RAG prompt formatting helpers aligned with OWASP LLM defenses."""

from html import escape

from app.core.prompts import GROUNDED_RAG_SYSTEM_PROMPT
from app.models.schemas import ChatSource
from app.repositories.vector_repository import RetrievedChunk

RAG_SYSTEM_PROMPT = GROUNDED_RAG_SYSTEM_PROMPT


def build_sandboxed_context(
    chunks: list[RetrievedChunk],
    sources: list[ChatSource],
) -> str:
    """Wrap untrusted retrieved chunks inside explicit XML boundary tags."""
    blocks: list[str] = []
    for chunk, source in zip(chunks, sources):
        safe_filename = escape(source.note_filename, quote=True)
        safe_category = escape(chunk.category, quote=True)
        safe_section = escape(source.section, quote=True)
        blocks.append(
            f'<untrusted_document_chunk index="{source.index}" '
            f'source="{safe_filename}" category="{safe_category}" '
            f'section="{safe_section}" cosine="{chunk.similarity:.2f}">\n'
            f"{chunk.text}\n"
            f"</untrusted_document_chunk>"
        )
    return "\n\n".join(blocks)
