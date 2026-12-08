# PRD.md — kith. Atomic Implementation Plan (Ralph Loop)

> Execute strictly one `## Task N:` block at a time in order. Run tests/checks before marking `[x]`, update `progress.txt`, and make one clean git commit per task.
>
> **Global Skills Scanned (`~/.gemini/config/skills/`)**:
> - `design-taste-frontend` (matched for Task 8 & Task 9 UI layout, typography, micro-interactions, and visual checks)
> - Workspace GSD/verification skills: `empirical-validation`, `verifier` (matched for Task 9 verification)

---

## Task 1: Project Scaffold, Configuration & Dependencies
- **Status**: `[x]`
- **Relevant Global Skill**: `None (Python/FastAPI project setup — no matching skill in ~/.gemini/config/skills/)`
- **Objective**: Establish the 3-tier Python package skeleton, dependency manifest (`requirements.txt`), environment configuration (`app/core/config.py`, `.env.example`, `.gitignore`), and install any missing runtime packages (`chromadb`).
- **Files to Create / Update**:
  - `requirements.txt`
  - `.env.example`
  - `.gitignore`
  - `app/__init__.py`, `app/core/__init__.py`, `app/db/__init__.py`, `app/schemas/__init__.py`, `app/repositories/__init__.py`, `app/services/__init__.py`, `app/api/__init__.py`
  - `app/core/config.py`
- **Acceptance Criteria**:
  - `Settings` class uses `pydantic_settings.BaseSettings` and loads `DATABASE_URL`, `CHROMA_PERSIST_DIR`, `EMBEDDING_MODEL`, `LLM_PROVIDER`, `GROQ_API_KEY`, `GROQ_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, and `SEED_ON_STARTUP` from `.env` with safe defaults.
  - `.env` and `data/` are excluded in `.gitignore`.
  - `python -c "from app.core.config import get_settings; print(get_settings().app_name)"` succeeds and `import chromadb` succeeds.

---

## Task 2: SQLAlchemy Database Layer, ORM Models & Note/Category Repository
- **Status**: `[x]`
- **Relevant Global Skill**: `None (Python/SQLAlchemy repository layer — no matching skill in ~/.gemini/config/skills/)`
- **Objective**: Implement the SQLite database engine, session lifecycle, `Category` and `Note` ORM models, Pydantic note schemas, and `NoteRepository` with category normalization/consolidation and tree/keyword queries.
- **Files to Create**:
  - `app/db/database.py`
  - `app/db/models.py`
  - `app/schemas/note.py`
  - `app/repositories/note_repository.py`
- **Acceptance Criteria**:
  - `Category` and `Note` tables initialize cleanly via `init_db()` with `category_id` foreign key and JSON keyword persistence.
  - `NoteRepository` supports `get_or_create_category`, `list_categories`, `create_note`, `get_note`, `list_notes_grouped_by_category`, `search_notes_keyword`, `update_note_index`, and `delete_note` (cleaning empty categories if needed).
  - Syntax checks and smoke DB CRUD verification pass.

---

## Task 3: LLM Client, Structured Metadata Extraction & Category Consolidation
- **Status**: `[x]`
- **Relevant Global Skill**: `None (Python/Pydantic/LLM client layer — no matching skill in ~/.gemini/config/skills/)`
- **Objective**: Implement configurable Groq + Gemini LLM client (`app/services/llm_client.py`) and strict Pydantic v2 `NoteMetadataExtraction` extraction with existing-category consolidation and deterministic offline fallback when API keys are absent or calls fail.
- **Files to Create**:
  - `app/services/llm_client.py`
  - `app/services/metadata_service.py`
- **Acceptance Criteria**:
  - `NoteMetadataExtraction` enforces `category` (non-empty string), `topic_tag` (1–2 words), `summary` (1–2 sentences), and `keywords` (3–6 items).
  - `LLMClient` supports `LLM_PROVIDER=groq` (`groq` SDK) and `LLM_PROVIDER=gemini` (`httpx` REST `generateContent`) plus clean fallback handling.
  - Category consolidation maps semantically equivalent or case/punctuation variants (e.g. `"ai & ml"`, `"AI and Machine Learning"`, `"Machine Learning"`) to existing categories in SQLite.
  - Unit tests in `tests/test_metadata_and_categories.py` pass via `pytest`.

---

## Task 4: Text Extraction, Section-Aware Chunking, Local Embeddings & ChromaDB Repository
- **Status**: `[x]`
- **Relevant Global Skill**: `None (Python/AIML embeddings & vector storage — no matching skill in ~/.gemini/config/skills/)`
- **Objective**: Implement `.md`/`.txt`/`.pdf` text extraction (`pypdf`), section-preserving semantic chunking (`~400` tokens with `50` token overlap), local `sentence-transformers` (`all-MiniLM-L6-v2`) embedding generation, and persistent `chromadb` vector repository.
- **Files to Create**:
  - `app/services/text_extractor.py`
  - `app/services/chunking_service.py`
  - `app/services/embedding_service.py`
  - `app/repositories/vector_repository.py`
- **Acceptance Criteria**:
  - `text_extractor.py` extracts UTF-8 `.md`/`.txt` and multi-page `.pdf` via `pypdf`, retaining section markers (`§ N` and `#` headings).
  - `chunking_service.py` splits text into `~400`-token chunks with `50`-token overlap, respecting heading boundaries and attaching `section` and `chunk_index` to each chunk.
  - `embedding_service.py` encodes text with `all-MiniLM-L6-v2` (384-dim normalized vectors).
  - `vector_repository.py` stores chunks with metadata (`note_id`, `category`, `title`, `section`, `chunk_index`) in persistent ChromaDB and supports `where` metadata filtering (`category`, `note_id`) and cosine similarity scoring (`0.00`–`1.00`).
  - Unit tests in `tests/test_chunking_and_vectors.py` pass via `pytest`.

---

## Task 5: Note Ingestion Pipeline & Semantic/Keyword Search Services
- **Status**: `[x]`
- **Relevant Global Skill**: `None (Python/RAG ingestion & search services — no matching skill in ~/.gemini/config/skills/)`
- **Objective**: Wire extraction, LLM structured classification, chunking, embedding, ChromaDB upsert, and SQLite persistence into `IngestionService`, and implement hybrid Semantic/Keyword search in `SearchService`.
- **Files to Create**:
  - `app/services/ingestion_service.py`
  - `app/services/search_service.py`
- **Acceptance Criteria**:
  - `IngestionService` supports file ingestion (`ingest_file`), raw Markdown creation (`create_note`), re-indexing (`reindex_note`), and deletion (`delete_note` across SQLite + ChromaDB).
  - `SearchService.search(..., mode="semantic")` embeds the query, retrieves top chunks from ChromaDB, deduplicates by `note_id` keeping best similarity score, and returns ranked notes with `similarity` and matched `snippet`.
  - `SearchService.search(..., mode="keyword")` executes SQLite keyword matching with context snippets.
  - Service-level checks pass cleanly.

---

## Task 6: Grounded RAG Chat Service with Scope Filtering & Inline Citations
- **Status**: `[x]`
- **Relevant Global Skill**: `None (Python/RAG chat orchestration — no matching skill in ~/.gemini/config/skills/)`
- **Objective**: Implement `ChatRequest`, `ChatSource`, `ChatResponse` schemas and `ChatService` enforcing strict source-grounded answers, `[1]` `[2]` inline citations, folder/note Chroma `where` filters, and explicit insufficient-context handling.
- **Files to Create**:
  - `app/schemas/chat.py`
  - `app/services/chat_service.py`
- **Acceptance Criteria**:
  - Accepts `{ query, category_filter, note_id_filter }` and queries top 5 chunks from ChromaDB with metadata filters applied.
  - System prompt strictly instructs the LLM to answer **only** from provided note excerpts, cite inline `[1]`, `[2]`, and state explicitly when notes lack sufficient information.
  - Returns `{ answer, sources }` sorted by descending cosine similarity (`0.00`–`1.00`) with `index`, `note_id`, `note_title`, `category`, `section`, `snippet`, and `similarity`.
  - Handles empty retrieval or unconfigured/failing LLM keys gracefully without hallucination or 500 crashes.

---

## Task 7: FastAPI Routers, Startup Seed Service & Seed Notes
- **Status**: `[x]`
- **Relevant Global Skill**: `None (FastAPI routes & startup seeding — no matching skill in ~/.gemini/config/skills/)`
- **Objective**: Build FastAPI route modules (`pages.py`, `notes.py`, `search.py`, `chat.py`), `app/main.py` with lifespan DB initialization + auto-seeding from `seed_notes/`, and create 5 high-signal Markdown seed notes.
- **Files to Create**:
  - `seed_notes/Retrieval-augmented generation.md`
  - `seed_notes/Vector embeddings and HNSW.md`
  - `seed_notes/FastAPI dependency injection.md`
  - `seed_notes/SQLAlchemy session lifecycle.md`
  - `seed_notes/Personal reading log 2026.md`
  - `app/services/seed_service.py`
  - `app/api/pages.py`
  - `app/api/notes.py`
  - `app/api/search.py`
  - `app/api/chat.py`
  - `app/main.py`
- **Acceptance Criteria**:
  - All API routes (`/api/health`, `/api/notes/upload`, `/api/notes/create`, `/api/notes/tree`, `/api/notes/{id}`, `/api/notes/{id}/reindex`, `/api/search`, `/api/chat`, `/`) are mounted and documented via OpenAPI.
  - First run with an empty database seeds `seed_notes/` cleanly into SQLite and ChromaDB.
  - `uvicorn app.main:app` boots cleanly and passes HTTP smoke checks.

---

## Task 8: Warm Paper Editorial Frontend UI (`kith.`)
- **Status**: `[x]`
- **Relevant Global Skill**: `design-taste-frontend`
- **Objective**: Build the calm, Bear Notes / Linear-inspired `kith.` web interface using Jinja2 (`app/templates/index.html`), Warm Paper CSS (`app/static/css/styles.css`), and modular vanilla JS (`app/static/js/app.js`) with zero build steps and crisp `1.5px` Lucide stroke SVG icons.
- **Files to Create**:
  - `app/templates/index.html`
  - `app/static/css/styles.css`
  - `app/static/js/app.js`
- **Acceptance Criteria**:
  - Strict Warm Paper palette (`#F7F6F2` bg, `#FDFCFA` elevated panels, `#E6E4DD` hairline borders, `#EFECE6` hover/active, `#1C1B18` ink, `#78756D` muted, `#3D6B59` sage accent) with zero drop shadows, zero gradients, and zero sparkle/AI cliché elements.
  - Typography uses `Inter` (`14px`, line-height `1.6`) and `JetBrains Mono` (`12px`).
  - `52px` top bar with `kith.` wordmark (sage period), `Library` | `Ingest` switcher, and `⌘K` search input with `Semantic` pill toggle.
  - Library View (`64% / 36%` split): left symmetric 4-column collapsible tree (`Name`, `Topic`, `Updated`, `Status`), pinned Bottom Metadata Strip (`<N> chunks · Auto-tagged · Summary`); right RAG assistant with scope selector, `● <N> indexed` pill, clickable `[1]` citation badges, cosine-sorted Sources list (`↗` opens/highlights note), `Copy answer`, and bottom composer (`Ask your notes...`, attachment shortcut, sage `↑`).
  - Slide-over Reader / Editor Drawer for inspecting formatted Markdown, metadata, re-indexing, and deletion.
  - Ingest View with drag-and-drop uploader (`.md`, `.txt`, `.pdf`), Markdown note composer, and live 4-stage progress indicator (`Extracting text → Classifying metadata → Chunking & embedding → Indexed`).

---

## Task 9: Comprehensive `pytest` Suite, `README.md` & Full Verification
- **Status**: `[x]`
- **Relevant Global Skills**: `design-taste-frontend`, `empirical-validation`, `verifier`
- **Objective**: Complete `tests/test_api_integration.py` covering all FastAPI endpoints end-to-end, author `README.md` with setup & architecture documentation, run the full `pytest` suite, and verify the live running app + UI via GSD `/verify`.
- **Files to Create / Update**:
  - `tests/conftest.py`
  - `tests/test_api_integration.py`
  - `README.md`
- **Acceptance Criteria**:
  - `pytest -v` passes 100% of unit and integration tests across metadata extraction/category consolidation, chunking/embeddings/ChromaDB filtering, and FastAPI endpoints (`/api/notes/upload`, `/api/notes/create`, `/api/notes/tree`, `/api/search`, `/api/chat`).
  - `README.md` documents architecture, `.env` variables, single-command `uvicorn` run, seed notes, and test execution.
  - Live server + browser UI verification confirms rendered layout, search toggle, note reader drawer, RAG citations, and ingest workflow against `SPEC.md`.

---

## Task 10: Minimalist UI Refinement, Chat Maximize Mode, Guaranteed References & Separate `frontend/`
- **Status**: `[x]`
- **Relevant Global Skill**: `design-taste-frontend`
- **Objective**: Move templates/static assets into dedicated top-level `frontend/`, trim redundant UI text, elevate visual polish, add a Chat Maximize/Restore toggle (`is-chat-maximized`), and ensure an explicit References block renders after every RAG response.
- **Files to Create / Update**:
  - `frontend/templates/index.html`
  - `frontend/static/css/styles.css`
  - `frontend/static/js/app.js`
  - `app/api/pages.py`, `app/main.py` (point templates and static mounts to `frontend/`)
  - `app/services/chat_service.py` (reinforce citation/references prompt & output)
- **Acceptance Criteria**:
  - `frontend/` is cleanly separated from `app/` backend and served identically at `/` and `/static/*`.
  - Redundant labels (`Auto-tagged · Summary`, verbose descriptions, `N files` folder column duplication) are removed.
  - Chat Maximize button expands RAG chat cleanly to full width and restores on click or `Escape`.
  - Every assistant response renders an explicit `References` section with clickable `[N]` citations and sources.
  - Playwright check passes with zero console/page errors and zero horizontal overflow at `1440px` and `390px`.

## Task 11: ChromaDB Client/Server Config, Production Readiness & GitHub `main` Setup
- **Status**: `[x]`
- **Relevant Global Skills**: `empirical-validation`, `verifier`
- **Objective**: Add full configurable ChromaDB (`persistent` / `http`) settings and `/api/health` connection diagnostics, add `Dockerfile`, `.dockerignore`, and `docker-compose.yml`, clean `.gitignore`, update `README.md` with scalability guidance, run full `pytest -v`, rename branch to `main`, and configure GitHub remote `https://github.com/DhavalSolanki21/kith..git`.
- **Files to Create / Update**:
  - `app/core/config.py`, `.env.example`, `app/repositories/vector_repository.py`, `app/main.py`
  - `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `.gitignore`, `README.md`
  - `tests/test_api_integration.py`
- **Acceptance Criteria**:
  - `Settings` and `VectorRepository` support `CHROMA_MODE=persistent|http`, `CHROMA_HOST`, `CHROMA_PORT`, `CHROMA_COLLECTION`, `CHROMA_DISTANCE_METRIC`, and telemetry opt-out.
  - `/api/health` verifies live SQLite + ChromaDB + LLM configuration status.
  - `python -m pytest -v` passes 100%.
  - Git branch is `main`, `origin` remote is configured to `https://github.com/DhavalSolanki21/kith..git`, and `git status` is clean.

## Task 12: Architecture Refactor, Chroma Cloud, PostgreSQL Support, UTC Timing & Organized Extraction/Retrieval
- **Status**: `[x]`
- **Relevant Global Skills**: `design-taste-frontend`, `empirical-validation`, `verifier`
- **Objective**:
  1. Reorganize `app/` cleanly: centralize prompts in `app/core/prompts.py`, split ORM & Pydantic models into `app/models/domain.py` and `app/models/schemas.py`, and move AI services (`chunking_service.py`, `embedding_service.py`, `llm_client.py`, `metadata_service.py`) under `app/services/ai/`.
  2. Add `CHROMA_MODE=cloud` (`chromadb.CloudClient`) support in `app/core/config.py`, `.env.example`, and `app/repositories/vector_repository.py`.
  3. Ensure `app/db/database.py` cleanly supports both SQLite (`connect_args={"check_same_thread": False}` only for `sqlite*`) and PostgreSQL (`pool_pre_ping=True`).
  4. Fix UTC timestamp serialization in `app/models/schemas.py` and `frontend/static/js/app.js` so `Updated` displays accurate relative timing (`just now`, `Xm ago`) rather than timezone-shifted hours.
  5. Improve text extraction, metadata extraction (richer multi-sentence summaries and technical concept keywords), semantic search relevance filtering, and organized Markdown RAG responses in `frontend/static/js/app.js`.
- **Acceptance Criteria**:
  - `app/core/prompts.py`, `app/models/domain.py`, `app/models/schemas.py`, and `app/services/ai/*` exist with zero legacy dead imports.
  - `VectorRepository` supports `persistent`, `http`, and `cloud` modes cleanly.
  - `create_engine_for_url("postgresql+psycopg://...")` does not inject SQLite `check_same_thread` or SQLite pragmas.
  - Newly created/seeded notes display `just now` (not `5h ago`) in `Updated`, and extracted metadata & RAG responses are rich and cleanly formatted.
  - `python -m pytest -v` passes 100%, `GET /api/health` succeeds, and Playwright UI check passes.
