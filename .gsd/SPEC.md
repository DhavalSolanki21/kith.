# SPEC.md — kith. Personal AI Knowledge Management & Semantic RAG

> **Status**: `FINALIZED`
> **Canonical Root Spec**: `SPEC.md`

See root `SPEC.md` for full specification. Summary of core requirements:
1. Clean 3-tier Python architecture (`app/api/` -> `app/services/` -> `app/repositories/` + `app/db/`) with secrets isolated in `.env` and documented in `.env.example`.
2. SQLite + SQLAlchemy ORM (`categories`, `notes`) with normalized category consolidation.
3. Local `sentence-transformers` (`all-MiniLM-L6-v2`) embeddings + persistent `chromadb` (`kith_notes`, `hnsw:space = cosine`) storing `note_id`, `category`, `title`, `section`, `chunk_index`.
4. Configurable `LLMClient` (`groq` / `gemini`) + strict Pydantic v2 `NoteMetadataExtraction` schema with graceful fallback.
5. Note ingestion (`.md`, `.txt`, `.pdf` via `pypdf`, and raw Markdown creation), `~400`-token section-aware chunking with `50`-token overlap, symmetric tree (`GET /api/notes/tree`), reader/re-index/delete (`GET/POST/DELETE /api/notes/{id}`), hybrid search (`GET /api/search`), and strictly grounded RAG chat (`POST /api/chat`) with `category_filter` / `note_id_filter` and `[N]` citations.
6. Warm Paper editorial web UI (`#F7F6F2`, `#FDFCFA`, `#E6E4DD`, `#EFECE6`, `#1C1B18`, `#78756D`, `#3D6B59`, `Inter` + `JetBrains Mono`, 52px topbar, 64/36 Library split, Reader drawer, Ingest stepper).
7. Startup `seed_notes/` auto-seeding when empty, `README.md`, and passing `pytest` unit + integration suite.
