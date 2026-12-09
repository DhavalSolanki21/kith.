# kith.

A multi-user personal AI Knowledge Management and Grounded Semantic RAG web application built with **FastAPI**, **Supabase (Auth + PostgreSQL + `pgvector`)**, **Groq / Google Gemini**, and a zero-build Warm Paper editorial interface.

> **Live App**: `https://<your-render-service>.onrender.com` *(update with your Render URL after deployment)*

---

## How It Works

1. **Multi-User Auth & Isolation**: Users sign in via **Email/Password** or **Google OAuth** (Supabase Auth). FastAPI validates `ES256`/`RS256` (JWKS) and `HS256` JWTs and scopes all relational rows and vector queries by `user_id`.
2. **Ingestion & Auto-Classification**: Upload `.md`, `.txt`, or `.pdf` files or author raw Markdown. Text is cleaned while preserving `#`, `§`, and section headings, then classified via structured Pydantic output (`NoteMetadataExtraction`) into consolidated per-user folders.
3. **Chunking & Low-RAM Embeddings**: Notes are split into overlapping ~400-token section-aware chunks and embedded via `gemini-embedding-001` (`768` dims, `<150 MB` RAM) in production or `all-MiniLM-L6-v2` locally.
4. **Vector Retrieval & Grounded RAG**: Queries run cosine similarity search in PostgreSQL `pgvector` (or local ChromaDB) with strict `user_id`, folder, or note filters. Multi-turn conversation history contextualizes follow-up questions, and responses include clickable `[1]`/`[2]` inline references.

---

## Project Structure

```text
kith/
├── app/
│   ├── api/                 # FastAPI routes (auth, notes, search, chat, pages) + JWT deps
│   ├── core/                # Pydantic BaseSettings (.env) & centralized prompts
│   ├── db/                  # SQLAlchemy engine (PostgreSQL & SQLite) + pgvector init
│   ├── models/              # ORM models (Category, Note, NoteChunk) & Pydantic schemas
│   ├── repositories/        # NoteRepository & PgVectorRepository / VectorRepository
│   └── services/            # Ingestion, search, chat, seeding, text extraction & ai/
├── frontend/
│   ├── templates/           # Single-screen Warm Paper workspace shell
│   └── static/              # Modular CSS & vanilla JS (Supabase Auth, Tree, Reader, RAG)
├── seed_notes/              # Optional starter Markdown notes
├── tests/                   # Pytest unit, tenant-isolation, and API integration suite
├── .github/workflows/ci.yml # GitHub Actions CI (pytest)
├── render.yaml              # Render 512 MB free-tier deployment spec
├── Dockerfile               # Containerized Uvicorn build
├── requirements.txt         # Lightweight cloud dependencies
└── requirements-local.txt   # Local dev dependencies (includes sentence-transformers)
```

---

## Setup & Deployment

### Option A: Local Development (SQLite + Local Embeddings)
```bash
python -m pip install -r requirements-local.txt
cp .env.example .env
# Set DEV_AUTH_BYPASS=true, DATABASE_URL=sqlite:///./data/kith.db,
# VECTOR_BACKEND=chroma, EMBEDDING_PROVIDER=local, and your GROQ_API_KEY
uvicorn app.main:app --reload
```
Open `http://127.0.0.1:8000` (health check at `/api/health`).

### Option B: Live Cloud Deployment (Supabase + Render Free Tier)
1. **Supabase**: Create a project, enable **Email** and **Google** providers under *Authentication → Providers*, and copy `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`, and `DATABASE_URL` (`postgresql+psycopg://...`).
2. **Render**: Connect this GitHub repository (Render reads `render.yaml` automatically), add your secret env vars (`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`, `GROQ_API_KEY`, `GEMINI_API_KEY`), and deploy.
3. Add your Render URL to Supabase *Authentication → URL Configuration → Redirect URLs*.

---

## Running Tests

```bash
python -m pytest -v
```
