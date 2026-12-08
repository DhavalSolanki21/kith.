# SPEC.md — kith. Personal AI Knowledge Management & Semantic RAG

> **Status**: `FINALIZED`
> **Project**: `kith.`
> **Architecture**: 3-Tier Modular Python (Routes → Services → Repositories/Storage)
> **Last Updated**: 2026-12-08

---

## 1. Vision
**kith.** is a calm, warm-editorial personal AI Knowledge Management and Semantic RAG web application built with Python 3.12+, FastAPI, SQLite/SQLAlchemy, local `sentence-transformers` (`all-MiniLM-L6-v2`), persistent `chromadb`, and configurable LLM providers (Groq / Google Gemini). It provides effortless note ingestion (`.md`, `.txt`, `.pdf`, or direct Markdown authoring), automatic LLM-driven structured classification and category consolidation, symmetric folder-tree organization, semantic & keyword search, and a strictly grounded RAG assistant with inline numbered citations (`[1]`, `[2]`) and scope filtering—served from a single `uvicorn` process with zero frontend build steps.

---

## 2. Goals & Success Criteria
- [ ] **Clean 3-Tier Backend Architecture**: Strict separation across `app/api/` (FastAPI routes), `app/services/` (domain & AI orchestration), and `app/repositories/` + `app/db/` (SQLite & ChromaDB persistence).
- [ ] **Environment & Secret Isolation**: All configuration managed via Pydantic `BaseSettings` reading `.env`, with `.env.example` committed and `.env` ignored by git.
- [ ] **Automated Note Ingestion & Classification**: Upload `.md`, `.txt`, `.pdf` or create Markdown notes; extract text preserving section headings (`§ N`, `#` headers); classify with `NoteMetadataExtraction` Pydantic schema (`category`, `topic_tag`, `summary`, `keywords`) while consolidating semantically equivalent categories in SQLite.
- [ ] **Local Embeddings & Vector Store**: Chunk notes (`~400` tokens, `50` token overlap respecting section boundaries), embed locally using `sentence-transformers/all-MiniLM-L6-v2`, and persist chunks + metadata (`note_id`, `category`, `title`, `section`, `chunk_index`) in `chromadb`.
- [ ] **Symmetric Note Tree & Hybrid Search**: Serve category-grouped tree sorted by recency with folder counts (`GET /api/notes/tree`), full note inspection/deletion/re-indexing (`GET/DELETE /api/notes/{id}`, `POST /api/notes/{id}/reindex`), and semantic + keyword search (`GET /api/search`).
- [ ] **Strictly Grounded RAG Chat**: `POST /api/chat` with optional `category_filter` and `note_id_filter`, top-5 chunk retrieval with cosine similarity scores (`0.00`–`1.00`), strict anti-hallucination system prompt, inline `[N]` citations, and clickable source metadata.
- [ ] **Warm Paper Editorial UI**: Single-screen fixed viewport (`100vh`), `52px` top bar, `64% / 36%` Library split, symmetric 4-column note explorer (`Name`, `Topic`, `Updated`, `Status`), pinned Bottom Metadata Strip, slide-over Reader/Editor Drawer, Grounded RAG pane, and dedicated Ingest view with live step progress.
- [ ] **Seed Data & Test Coverage**: Pre-populated `seed_notes/` loaded automatically when the database is empty; comprehensive `pytest` suite passing with real embeddings/ChromaDB and deterministic LLM mocks/fallbacks.

---

## 3. Non-Goals (Out of Scope)
- Multi-user authentication, OAuth, or cloud multi-tenancy (single-user local personal workspace).
- Heavy SPA toolchains (React, Vite, Webpack, Node build pipelines).
- Unbounded agentic web browsing or external internet search inside the RAG assistant (answers must come strictly from the user's indexed notes).
- AI marketing clichés, sparkle (`✨`) icons, purple/lavender gradients, or drop-shadow card clutter.

---

## 4. Technical Architecture

### 4.1 Directory Structure
```text
kith/
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI app, lifespan (DB init + seed), CORS, static/templates
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py               # Pydantic BaseSettings (.env), Chroma (persistent/http/cloud), DB URL
│   │   └── prompts.py              # Centralized LLM system prompts (metadata & grounded RAG)
│   ├── db/
│   │   ├── __init__.py
│   │   └── database.py             # SQLAlchemy engine (SQLite & PostgreSQL), SessionLocal, Base, get_db
│   ├── models/
│   │   ├── __init__.py
│   │   ├── domain.py               # SQLAlchemy ORM models (Category, Note)
│   │   └── schemas.py              # Pydantic v2 schemas with UTC ISO timestamp serialization
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── note_repository.py      # SQLite/Postgres CRUD, category consolidation, tree & keyword queries
│   │   └── vector_repository.py    # ChromaDB PersistentClient / HttpClient / CloudClient
│   ├── services/
│   │   ├── __init__.py
│   │   ├── ai/
│   │   │   ├── __init__.py
│   │   │   ├── llm_client.py       # Groq & Gemini configurable client + structured JSON + fallback
│   │   │   ├── metadata_service.py # NoteMetadataExtraction + category consolidation + rich fallback
│   │   │   ├── chunking_service.py # Section-aware ~400-token chunker with 50-token overlap
│   │   │   └── embedding_service.py# Local all-MiniLM-L6-v2 singleton encoder
│   │   ├── text_extractor.py       # .md, .txt, .pdf (pypdf) normalized extraction + section detection
│   │   ├── ingestion_service.py    # End-to-end extract -> classify -> chunk -> embed -> store
│   │   ├── search_service.py       # Relevance-filtered Semantic (ChromaDB) & keyword search
│   │   ├── chat_service.py         # Scoped ChromaDB retrieval + grounded RAG prompt + citations
│   │   └── seed_service.py         # Startup seeding from seed_notes/ when DB is empty
│   └── api/
│       ├── __init__.py
│       ├── deps.py
│       ├── pages.py                # GET / (serves frontend/templates/index.html)
│       ├── notes.py                # /api/notes/upload, /create, /tree, /{id}, /{id}/reindex
│       ├── search.py               # /api/search
│       └── chat.py                 # /api/chat
├── frontend/
│   ├── templates/
│   │   └── index.html              # Single-screen minimalist kith. workspace shell
│   └── static/
│       ├── css/
│       │   └── styles.css          # Warm Paper design tokens, maximize-chat layout, responsive rules
│       └── js/
│           └── app.js              # Tree explorer, ⌘K search, reader drawer, maximize chat, references, ingest
├── seed_notes/                     # Pre-populated Markdown knowledge notes
├── tests/
│   ├── conftest.py                 # Isolated temp SQLite + ChromaDB fixtures & fake LLM client
│   ├── test_metadata_and_categories.py
│   ├── test_chunking_and_vectors.py
│   └── test_api_integration.py
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
├── SPEC.md
├── PRD.md
└── progress.txt
```

### 4.2 Data Models (SQLite / SQLAlchemy)
- **`categories` table**:
  - `id`: String UUID PK
  - `name`: String(120), unique, indexed (e.g., `"AI & Machine Learning"`)
  - `normalized_name`: String(120), unique, indexed (lowercase trimmed canonical key for consolidation)
  - `created_at`: DateTime (UTC)
- **`notes` table**:
  - `id`: String UUID PK
  - `title`: String(255), not null
  - `filename`: String(255), not null (e.g., `"Retrieval-augmented generation.md"`)
  - `file_type`: String(16), not null (`"md"`, `"txt"`, `"pdf"`)
  - `content`: Text, not null
  - `category_id`: String FK → `categories.id`, not null
  - `topic_tag`: String(64), not null
  - `summary`: Text, not null
  - `keywords_json`: Text, not null (JSON array of 3–6 strings)
  - `chunk_count`: Integer, default 0
  - `status`: String(32), default `"Indexed"`
  - `created_at`: DateTime (UTC)
  - `updated_at`: DateTime (UTC)

### 4.3 Vector Store Schema (ChromaDB)
- **Collection**: `kith_notes` with metadata `{"hnsw:space": "cosine"}`
- **Chunk ID**: `{note_id}::chunk::{chunk_index}`
- **Document**: Chunk text content
- **Metadata**:
  - `note_id`: str
  - `category`: str
  - `title`: str
  - `section`: str (e.g., `"§ 2 Grounded Generation"`, `"## Architecture"`, or `"Overview"`)
  - `chunk_index`: int
- **Cosine Similarity Calculation**: `similarity = max(0.0, min(1.0, 1.0 - distance))` rounded to 2–4 decimal places (`0.91` displayed in UI).

### 4.4 API Contracts
| Endpoint | Method | Purpose | Request / Query | Response |
|---|---|---|---|---|
| `/` | `GET` | Render `kith.` workspace | — | `text/html` |
| `/api/health` | `GET` | Health & readiness check | — | `{status, indexed_notes, llm_provider}` |
| `/api/notes/upload` | `POST` | Ingest `.md`, `.txt`, `.pdf` file | `multipart/form-data` (`file`) | `201 NoteDetailResponse` |
| `/api/notes/create` | `POST` | Ingest raw Markdown note | `{title, content, category?}` | `201 NoteDetailResponse` |
| `/api/notes/tree` | `GET` | Symmetric category tree | `?sort=updated_desc\|updated_asc\|title_asc` | `NoteTreeResponse` |
| `/api/notes/{note_id}` | `GET` | Full note + extracted metadata | — | `NoteDetailResponse` |
| `/api/notes/{note_id}` | `DELETE` | Remove note from SQLite & Chroma | — | `{deleted: true, id}` |
| `/api/notes/{note_id}/reindex` | `POST` | Re-extract metadata & re-embed | — | `NoteDetailResponse` |
| `/api/search` | `GET` | Semantic or keyword note search | `?q=...&mode=semantic\|keyword&limit=10` | `SearchResponse` |
| `/api/chat` | `POST` | Grounded RAG query | `{query, category_filter?, note_id_filter?}` | `ChatResponse` |

---

## 5. UI & Visual Specification (`kith.`)
- **Theme**: Warm Paper (`#F7F6F2` canvas, `#FDFCFA` surface cards, `1px solid #E6E4DD` hairlines, `#EFECE6` hover/active row, `#1C1B18` ink, `#78756D` muted stone, `#3D6B59` forest sage accent). Zero drop shadows, zero gradients, zero sparkle emojis.
- **Typography**: `Inter` (`14px`, line-height `1.6`) + `JetBrains Mono` (`12px` for extensions, counts, timestamps, chunks, similarity scores).
- **Icons**: Crisp `1.5px` monochrome stroke Lucide-style inline SVGs.
- **Shell**: `100vh` locked viewport with internal scrollable panes:
  1. **Top Navigation (`52px`)**: `kith.` wordmark (sage period) + `Library` | `Ingest` segmented switcher + wide `⌘K` search bar with interactive `Semantic` pill toggle.
  2. **Library View (`64%` / `36%`, with full-screen Chat Maximize mode)**:
     - Left: Subheader (`Notes`, mono count, sort select, category filter, `+ New`), symmetric 4-column tree (`Name`, `Topic`, `Updated`, `Status`), collapsible category folders, minimal pinned Bottom Metadata Strip (`<N> chunks · <summary>`).
     - Right: Scope dropdown (`All notes` + categories + notes), `● <N> indexed` pill, **Maximize / Restore** chat toggle button, scrollable chat thread with clickable `[1]` citation badges, an explicit **References** block after every response (`01 Section · File — 0.91 ↗`), `Copy answer` button, and pinned bottom composer (`Ask your notes...`, attachment shortcut, sage `↑` send button).
  3. **Reader / Editor Drawer**: Slide-over modal triggered by double-click or inspect icon showing full rendered/raw note content, extracted metadata badges & keywords, and `Re-index` / `Delete` actions.
  4. **Ingest View**: Drag-and-drop uploader (`.md`, `.txt`, `.pdf`) + Markdown note editor + 4-stage ingestion status pipeline (`Extracting text → Classifying metadata → Chunking & embedding → Indexed`).

---

## 6. Testing & Verification Criteria
- All `pytest` unit and integration tests in `tests/` must pass without skipped assertions.
- Live `uvicorn app.main:app` server must start cleanly, seed `seed_notes/` on empty DB, respond `200` on `/`, `/api/notes/tree`, `/api/search`, `/api/chat`, and `201` on note creation/upload.
- Browser verification must capture screenshots of Library view, Reader drawer, RAG chat with citations, and Ingest view, confirming zero console errors, zero overflow, and faithful adherence to the Warm Paper specification.
