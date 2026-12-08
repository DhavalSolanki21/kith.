# ROADMAP.md — kith.

## Phase 1: Full MVP Implementation
- **Status**: Complete (Tasks 1–9 implemented)
- **Goal**: Deliver the complete `kith.` personal AI Knowledge Management and Semantic RAG web application per `SPEC.md` and `PRD.md`.
- **Must-Haves**:
  1. 3-tier Python backend (`app/api/`, `app/services/`, `app/repositories/`, `app/db/`) with `.env.example` and `Settings` config isolation.
  2. SQLite (`categories`, `notes`) + persistent ChromaDB (`kith_notes`) with local `all-MiniLM-L6-v2` embeddings and `~400`-token / `50`-token overlapping section-aware chunking.
  3. Configurable Groq/Gemini `LLMClient`, `NoteMetadataExtraction` schema validation, category consolidation, and graceful fallback.
  4. All FastAPI routes (`/`, `/api/health`, `/api/notes/upload`, `/api/notes/create`, `/api/notes/tree`, `/api/notes/{id}`, `/api/notes/{id}/reindex`, `/api/search`, `/api/chat`) plus `seed_notes/` auto-seeding.
  5. Warm Paper editorial UI (`index.html`, `styles.css`, `app.js`) with zero AI clichés, zero gradients/drop shadows, symmetric 4-column tree, reader drawer, scoped RAG citations, and 4-stage Ingest view.
  6. `README.md` and full `pytest` suite (`tests/`) passing cleanly.
