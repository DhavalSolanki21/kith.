# kith.

A personal AI Knowledge Management and Grounded Semantic RAG web application built with Python 3.12, FastAPI, SQLAlchemy (SQLite), local `sentence-transformers` (`all-MiniLM-L6-v2`), persistent `chromadb`, and configurable LLM inference (Groq / Google Gemini).

---

## Architecture

`kith.` follows a clean 3-tier modular backend paired with a zero-build Warm Paper editorial web workspace:

```text
Routes (app/api/)
  ├── pages.py        -> GET / (Jinja2 workspace shell)
  ├── notes.py        -> /api/notes/{upload, create, tree, {id}, {id}/reindex}
  ├── search.py       -> GET /api/search (semantic cosine & keyword fallback)
  └── chat.py         -> POST /api/chat (scoped grounded RAG)
        │
        ▼
Services (app/services/)
  ├── ingestion_service.py   -> extract -> classify -> chunk -> embed -> persist
  ├── text_extractor.py      -> .md, .txt, .pdf (pypdf) preserving § / # headings
  ├── metadata_service.py    -> Pydantic NoteMetadataExtraction + category consolidation
  ├── chunking_service.py    -> ~400-token chunks, 50-token overlap, section-aware
  ├── embedding_service.py   -> local sentence-transformers/all-MiniLM-L6-v2
  ├── search_service.py      -> ChromaDB cosine deduplication + SQLite keyword fallback
  ├── chat_service.py        -> strictly grounded system prompt + [N] citation mapping
  ├── llm_client.py          -> Groq / Gemini client with graceful offline fallback
  └── seed_service.py        -> populates seed_notes/ on first run when DB is empty
        │
        ▼
Repositories & Storage (app/repositories/, app/db/)
  ├── note_repository.py     -> SQLite ORM (categories, notes) + normalized consolidation
  └── vector_repository.py   -> persistent ChromaDB (hnsw:space=cosine, metadata filters)
```

---

## Quick Start

### 1. Install Dependencies
```bash
python -m pip install -r requirements.txt
```

### 2. Configure Environment (`.env`)
Copy `.env.example` to `.env` and add your preferred LLM API key (`groq` or `gemini`).  
*(If no key is configured, `kith.` still runs locally with deterministic metadata extraction and grounded extractive RAG fallback.)*

```bash
cp .env.example .env
```

Key environment variables:
- `LLM_PROVIDER`: `groq` or `gemini`
- `GROQ_API_KEY` / `GROQ_MODEL`: defaults to `llama-3.3-70b-versatile`
- `GEMINI_API_KEY` / `GEMINI_MODEL`: defaults to `gemini-2.0-flash`
- `DATABASE_URL`: defaults to `sqlite:///./data/kith.db`
- `CHROMA_PERSIST_DIR`: defaults to `./data/chroma`
- `EMBEDDING_MODEL`: defaults to `all-MiniLM-L6-v2`
- `SEED_ON_STARTUP`: `true` (automatically indexes `seed_notes/` when SQLite is empty)

### 3. Run the Application
```bash
uvicorn app.main:app --reload
```
Open `http://127.0.0.1:8000` in your browser.

---

## Running Tests

```bash
python -m pytest -v
```

The `pytest` suite covers:
- `tests/test_metadata_and_categories.py`: Strict `NoteMetadataExtraction` Pydantic validation, semantic category consolidation, and LLM failure fallback.
- `tests/test_chunking_and_vectors.py`: `.md`/`.txt`/`.pdf` extraction, heading-aware overlapping chunking, local `all-MiniLM-L6-v2` embedding generation, and ChromaDB cosine filtering.
- `tests/test_api_integration.py`: End-to-end FastAPI tests for `/api/notes/upload`, `/api/notes/create`, `/api/notes/tree`, `/api/notes/{id}`, `/api/search`, `/api/chat`, and `/`.
