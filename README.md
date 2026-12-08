# kith.

A personal AI Knowledge Management and Grounded Semantic RAG web application built with Python 3.12, FastAPI, SQLAlchemy, local `sentence-transformers` (`all-MiniLM-L6-v2`), configurable `chromadb` (local persistent or HTTP server), and Groq / Google Gemini inference.

---

## System Architecture

`kith.` separates the **Frontend** (`frontend/`) from the **3-Tier Python Backend** (`app/`):

```text
frontend/
  ├── templates/index.html         # Single-screen minimalist workspace shell
  └── static/
      ├── css/styles.css           # Warm Paper palette, split/maximized chat, responsive rules
      └── js/app.js                # Symmetric tree, ⌘K search, reader drawer, references, ingest

app/ (3-Tier FastAPI Backend)
  ├── core/
  │   ├── config.py                # Pydantic BaseSettings (.env, DB, Chroma persistent/http/cloud)
  │   └── prompts.py               # Centralized LLM system prompts (metadata & grounded RAG)
  ├── db/
  │   └── database.py              # SQLAlchemy engine (SQLite & PostgreSQL) & session lifecycle
  ├── models/
  │   ├── domain.py                # SQLAlchemy ORM models (Category, Note)
  │   └── schemas.py               # Pydantic v2 schemas with UTC ISO timestamp serialization
  ├── api/                         # Tier 1 — HTTP Routes & DI
  │   ├── pages.py                 # GET /
  │   ├── notes.py                 # /api/notes/{upload, create, tree, {id}, {id}/reindex}
  │   ├── search.py                # GET /api/search (semantic cosine & keyword fallback)
  │   └── chat.py                  # POST /api/chat (scoped grounded RAG)
  ├── services/                    # Tier 2 — Business Logic & AI Orchestration
  │   ├── ai/
  │   │   ├── llm_client.py        # Groq / Gemini client with graceful offline fallback
  │   │   ├── metadata_service.py  # NoteMetadataExtraction + category consolidation
  │   │   ├── chunking_service.py  # ~400-token chunks, 50-token overlap, section-aware
  │   │   └── embedding_service.py # local sentence-transformers/all-MiniLM-L6-v2
  │   ├── ingestion_service.py     # extract -> classify -> chunk -> embed -> persist
  │   ├── text_extractor.py        # .md, .txt, .pdf (pypdf) normalized extraction
  │   ├── search_service.py        # Relevance-filtered ChromaDB & keyword search
  │   ├── chat_service.py          # Scoped ChromaDB retrieval + [N] references
  │   └── seed_service.py          # seeds seed_notes/ on first boot when DB is empty
  └── repositories/                # Tier 3 — Persistence
      ├── note_repository.py       # SQLite/PostgreSQL CRUD & category consolidation
      └── vector_repository.py     # ChromaDB PersistentClient / HttpClient / CloudClient
```

---

## Quick Start (Local)

### 1. Install Dependencies
```bash
python -m pip install -r requirements.txt
```

### 2. Configure `.env`
```bash
cp .env.example .env
```
Key configuration variables:
- `LLM_PROVIDER`: `groq` or `gemini`
- `GROQ_API_KEY` / `GROQ_MODEL`: defaults to `llama-3.3-70b-versatile`
- `GEMINI_API_KEY` / `GEMINI_MODEL`: defaults to `gemini-2.0-flash`
- `DATABASE_URL`: SQLite (`sqlite:///./data/kith.db`) or PostgreSQL (`postgresql+psycopg://...`)
- `CHROMA_MODE`: `persistent` (embedded local `./data/chroma`), `http` (standalone Chroma server), or `cloud` (`chromadb.CloudClient` via `CHROMA_API_KEY`, `CHROMA_TENANT`, `CHROMA_DATABASE`)
- `CHROMA_HOST` / `CHROMA_PORT` / `CHROMA_COLLECTION` / `CHROMA_DISTANCE_METRIC`
- `EMBEDDING_MODEL`: defaults to `all-MiniLM-L6-v2`
- `SEED_ON_STARTUP`: `true`

### 3. Run
```bash
uvicorn app.main:app --reload
```
Open `http://127.0.0.1:8000` and verify connections at `http://127.0.0.1:8000/api/health`.

---

## Docker & ChromaDB Server Mode

To run `kith.` backed by a standalone ChromaDB container:
```bash
docker compose up --build
```
This starts `chromadb` (`8001 -> 8000`) and `kith` (`8000`) with persistent named volumes (`chroma_data`, `app_data`) and `CHROMA_MODE=http`.

---

## Running Tests

```bash
python -m pytest -v
```

---

## Production & Scalability Checklist (Making It Live)
To take `kith.` from a single-user local workspace to a multi-user production deployment:
1. **Relational Database**: Swap `DATABASE_URL` from SQLite to PostgreSQL (`postgresql+psycopg://...`) with Alembic migrations and `tenant_id`/`user_id` scoping.
2. **Authentication & Authorization**: Add JWT / OAuth2 or reverse-proxy SSO (`user_id` isolation on both SQLite/Postgres queries and ChromaDB `where` metadata filters).
3. **Async Background Ingestion**: Offload large PDF parsing and embedding batches to a task queue (Celery / Dramatiq / ARQ + Redis) instead of blocking HTTP upload requests.
4. **Vector Scale & Reranking**: Run ChromaDB in `http` server mode (or Qdrant/pgvector) behind persistent SSD storage, and optionally add a cross-encoder reranker (`ms-marco-MiniLM`) before LLM synthesis.
5. **Security & Rate Limiting**: Enforce per-IP/user rate limits (`slowapi` + Redis), upload MIME magic-byte inspection, reverse-proxy TLS (Caddy/Nginx/Cloudflare), and strict `CORS_ORIGINS`.
6. **Observability & CI/CD**: Add structured JSON logging, OpenTelemetry traces, `/api/health` readiness probes, and GitHub Actions running `ruff` + `pytest` on every PR.
