"""FastAPI application entrypoint for kith."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api import auth, chat, metrics, notes, pages, search
from app.api.deps import (
    get_embedding_service,
    get_llm_client,
    get_note_repository,
    get_vector_repository,
)
from app.core.config import get_settings
from app.db.database import get_session_factory, init_db
from app.repositories.note_repository import NoteRepository
from app.repositories.vector_repository import VectorRepository
from app.services.ai.llm_client import LLMClient
from app.services.ai.metadata_service import MetadataService
from app.services.ingestion_service import IngestionService
from app.services.seed_service import seed_workspace_if_empty

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
STATIC_DIR = ROOT_DIR / "frontend" / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize relational tables, pre-warm ChromaDB, and optionally seed dev user."""
    settings = get_settings()
    settings.ensure_data_dirs()
    init_db()
    get_vector_repository()

    if settings.seed_on_startup and settings.dev_auth_bypass:
        session = get_session_factory()()
        try:
            note_repo = NoteRepository(session)
            if note_repo.count_notes(user_id="dev-local-user") == 0:
                ingestion = IngestionService(
                    note_repo=note_repo,
                    vector_repo=get_vector_repository(),
                    embedding_service=get_embedding_service(),
                    metadata_service=MetadataService(LLMClient(settings)),
                    settings=settings,
                )
                seed_workspace_if_empty(
                    ingestion_service=ingestion,
                    note_repo=note_repo,
                    seed_dir=settings.seed_dir,
                    user_id="dev-local-user",
                )
        finally:
            session.close()

    yield


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        description="Multi-user AI Knowledge Management and Grounded Semantic RAG workspace.",
        version="2.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @application.exception_handler(Exception)
    async def safe_unhandled_exception_handler(_request: Request, exc: Exception):
        if settings.app_env == "production":
            return JSONResponse(status_code=500, content={"detail": "Internal server error."})
        raise exc

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    application.include_router(pages.router)
    application.include_router(auth.router)
    application.include_router(notes.router)
    application.include_router(search.router)
    application.include_router(chat.router)
    application.include_router(metrics.router)

    @application.get("/api/health", tags=["health"])
    def health_check(
        note_repo: NoteRepository = Depends(get_note_repository),
        vector_repo: VectorRepository = Depends(get_vector_repository),
    ) -> dict[str, Any]:
        llm = get_llm_client()
        emb = get_embedding_service()
        db_ok = True
        try:
            note_repo.db.execute(text("SELECT 1"))
        except Exception:
            db_ok = False

        chroma_ok = vector_repo.ping()
        overall_ok = db_ok and chroma_ok
        chunks_count = vector_repo.count_chunks() if chroma_ok else 0

        return {
            "status": "ok" if overall_ok else "degraded",
            "app": settings.app_name,
            "environment": settings.app_env,
            "auth_enabled": settings.auth_enabled,
            "database": "ok" if db_ok else "error",
            "vector_backend": {
                "backend": settings.resolved_vector_backend,
                "status": "ok" if chroma_ok else "error",
                "collection": vector_repo.collection_name,
                "metric": vector_repo.distance_metric,
                "chunks": chunks_count,
            },
            "chromadb": {
                "status": "ok" if chroma_ok else "error",
                "mode": vector_repo.mode,
                "collection": vector_repo.collection_name,
                "metric": vector_repo.distance_metric,
                "chunks": chunks_count,
            },
            "embedding": {
                "provider": emb.provider,
                "model": emb.model_name,
            },
            "indexed_notes": note_repo.count_notes() if db_ok else 0,
            "indexed_chunks": chunks_count,
            "llm_provider": settings.llm_provider,
            "llm_configured": llm.is_configured(),
        }

    return application


app = create_app()
