# kith.

**Personal AI Knowledge Management & Multi-Tenant Grounded RAG Workspace**

![Python 3.12](https://img.shields.io/badge/Python-3.12-1C1B18?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-3D6B59?style=flat-square&logo=fastapi&logoColor=white)
![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-3D6B59?style=flat-square&logo=postgresql&logoColor=white)
![Groq](https://img.shields.io/badge/LLM-Groq-1C1B18?style=flat-square)
![Supabase Auth](https://img.shields.io/badge/Auth-Supabase-3D6B59?style=flat-square&logo=supabase&logoColor=white)

`kith.` is a calm, warm-editorial knowledge workspace that turns raw `.md`, `.txt`, and `.pdf` notes into a structured, semantically searchable library with a strictly grounded, multi-turn RAG assistant. Built on a 3-tier FastAPI backend, Supabase Auth + PostgreSQL (`pgvector`), low-RAM Gemini API embeddings (`gemini-embedding-001`), and Groq inference.

---

## Live Access (Render)

- **Live URL:** `https://kith.onrender.com` *(update once deployed)*
- **Demo Flow:**
  1. Sign in with **Google** or **Email & Password** (Supabase Auth).
  2. Click **Load sample notes** on an empty library, or upload `.md` / `.txt` / `.pdf` files and author Markdown notes in **Ingest**.
  3. Press `⌘K` / `Ctrl+K` to run **Semantic** (`pgvector` cosine) or **Keyword** search across your personal notes.
  4. Ask multi-turn questions in the **Grounded RAG Assistant**, filter by folder or individual note, maximize the chat view, and click inline `[1]` `[2]` citations to inspect the exact source section.

> **Note:** On Render's free tier, the service spins down after inactivity; the first request after sleep takes ~45–60 seconds to wake up.

---

## How It Works (End-to-End Architecture)

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                    Frontend (frontend/ — Zero-Build)                    │
│   Warm Paper UI (HTML/CSS/JS) · Supabase Auth · ⌘K Search · RAG Chat    │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ HTTPS + Authorization: Bearer <JWT>
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                   FastAPI 3-Tier Backend (app/)                         │
│                                                                         │
│  Routes (app/api/)     ──►  get_current_user (JWKS ES256/RS256 & HS256) │
│    │                                                                    │
│    ▼                                                                    │
│  Services (app/services/)                                               │
│    ├── ingestion_service.py  (extract -> classify -> chunk -> embed)    │
│    ├── search_service.py     (cosine deduplication + keyword fallback)  │
│    ├── chat_service.py       (history contextualization + grounded RAG) │
│    └── ai/ (llm_client.py, metadata_service.py, chunking, embedding)    │
│    │                                                                    │
│    ▼                                                                    │
│  Repositories (app/repositories/)                                       │
│    ├── note_repository.py    (user-scoped SQLAlchemy ORM queries)       │
│    └── vector_repository.py  (PgVectorRepository / ChromaDB fallback)   │
└───────────┬───────────────────────────────┬─────────────────────────────┘
            │                               │
            ▼                               ▼
┌───────────────────────────┐   ┌─────────────────────────────────────────┐
│  Supabase PostgreSQL      │   │  External AI Providers                  │
│  · categories & notes     │   │  · Groq (openai/gpt-oss-120b, etc.)     │
│  · note_chunks (pgvector) │   │  · Gemini API (gemini-embedding-001)    │
└───────────────────────────┘   └─────────────────────────────────────────┘
```

### 1. Ingestion & Auto-Classification Pipeline
- **Text Extraction (`text_extractor.py`)**: Parses `.md`, `.txt`, and `.pdf` (`pypdf`), reflowing broken PDF line wraps while preserving `#` headings, `§` markers, and ALL-CAPS section headers.
- **Structured Metadata (`metadata_service.py`)**: Validates LLM output against `NoteMetadataExtraction` (`category`, `topic_tag`, `summary`, `keywords`), consolidating semantically equivalent categories per user (e.g., `"AI and Machine Learning"` → `"AI & Machine Learning"`).
- **Section-Aware Chunking & Indexing (`chunking_service.py`, `embedding_service.py`)**: Splits notes into ~400-token chunks with 50-token overlap respecting section boundaries, encodes via `gemini-embedding-001` (`768`-dim, low-RAM API) or local `all-MiniLM-L6-v2`, and stores vectors in `note_chunks`.

### 2. Hybrid & Semantic Search (`⌘K`)
- **Semantic Mode (default)**: Embeds the query, computes cosine similarity (`1 - (embedding <=> query_vec)`) in `pgvector` (or ChromaDB locally), deduplicates by `note_id`, and filters out low-similarity noise.
- **Keyword Mode**: Multi-term case-insensitive SQL search across titles, filenames, tags, summaries, keywords, and content.

### 3. Multi-Turn Grounded RAG Assistant
- **Query Contextualization**: Short or ambiguous follow-up questions (e.g., *"tell me short descriptions"*) are expanded with recent user turns before vector retrieval.
- **Scoped Retrieval & Grounding**: Filters chunks by `user_id` plus optional `category_filter` or `note_id_filter`, passes recent conversation history to Groq, and enforces inline `[1]`, `[2]` citations mapped to clickable `References` cards.

### 4. Multi-Tenant Data Isolation
- Every `Category`, `Note`, and `NoteChunk` row carries an indexed `user_id` extracted from the verified Supabase JWT (`ES256`/`RS256` via JWKS or `HS256`).
- Category uniqueness is scoped per user (`(user_id, name)`), and all repository and vector queries enforce `user_id` filtering.

---

## Repository Structure

```text
kith/
├── .github/workflows/ci.yml        # GitHub Actions pytest CI
├── app/
│   ├── api/                        # FastAPI routers (auth, chat, deps, notes, pages, search)
│   ├── core/                       # Settings (.env) & centralized LLM prompts
│   ├── db/                         # SQLAlchemy engine (PostgreSQL/SQLite) & pgvector init
│   ├── models/                     # ORM domain models (Category, Note, NoteChunk) & Pydantic schemas
│   ├── repositories/               # NoteRepository & PgVectorRepository / VectorRepository
│   ├── services/                   # Ingestion, search, chat, seed, text extraction & ai/
│   └── main.py                     # FastAPI app, lifespan, CORS, /api/health
├── frontend/
│   ├── templates/index.html        # Single-screen Warm Paper workspace & Auth view
│   └── static/                     # styles.css & app.js
├── seed_notes/                     # Starter Markdown notes for on-demand seeding
├── tests/                          # Unit, vector, and multi-tenant API integration tests
├── .env.example                    # Documented environment variables
├── Dockerfile                      # Production container image
├── render.yaml                     # Render 512 MB free-tier blueprint
├── requirements.txt                # Lightweight cloud dependencies (no PyTorch/CUDA)
└── requirements-local.txt          # Optional local all-MiniLM-L6-v2 dependencies
```

---

## Local & Cloud Setup Guide

### Local Development
```bash
git clone https://github.com/DhavalSolanki21/kith..git
cd kith.
python -m pip install -r requirements-local.txt
cp .env.example .env
```
In `.env`, set `DEV_AUTH_BYPASS=true`, `DATABASE_URL=sqlite:///./data/kith.db`, `VECTOR_BACKEND=chroma`, `EMBEDDING_PROVIDER=local`, and add your `GROQ_API_KEY`. Then run:
```bash
uvicorn app.main:app --reload
```
Open `http://127.0.0.1:8000`.

### Cloud Deployment (Render + Supabase)
1. **Supabase**: Create a project, enable **Email** and **Google** Auth providers, and copy `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`, and `DATABASE_URL` (`postgresql+psycopg://...`).
2. **Render**: Connect this repository (`render.yaml` configures `pip install -r requirements.txt` and `uvicorn app.main:app --host 0.0.0.0 --port $PORT`), set the secret environment variables (`DATABASE_URL`, `SUPABASE_*`, `GROQ_API_KEY`, `GEMINI_API_KEY`), and deploy.

---

## API Reference & Testing

| Endpoint | Method | Description |
|---|---|---|
| `/` | `GET` | Render `kith.` workspace |
| `/api/health` | `GET` | Database, `pgvector`/ChromaDB, embedding & LLM readiness |
| `/api/auth/config` | `GET` | Public Supabase client configuration |
| `/api/notes/upload` | `POST` | Upload & index `.md`, `.txt`, `.pdf` |
| `/api/notes/create` | `POST` | Create & index raw Markdown note |
| `/api/notes/seed-samples` | `POST` | Load starter notes into current user's workspace |
| `/api/notes/tree` | `GET` | Symmetric category folder tree |
| `/api/notes/{id}` | `GET` / `DELETE` | Read full note or delete note + vectors |
| `/api/notes/{id}/reindex` | `POST` | Re-extract metadata & rebuild vector chunks |
| `/api/search` | `GET` | Semantic (`pgvector`/Chroma) or keyword search |
| `/api/chat` | `POST` | Scoped multi-turn grounded RAG chat |

Run the full test suite:
```bash
python -m pytest -v
```
