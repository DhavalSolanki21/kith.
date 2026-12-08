"""FastAPI application entrypoint for kith."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import chat, notes, pages, search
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
from app.services.ingestion_service import IngestionService
from app.services.metadata_service import MetadataService
from app.services.seed_service import seed_workspace_if_empty

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
STATIC_DIR = ROOT_DIR / "frontend" / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite tables, ensure directories, and seed starter notes if empty."""
    settings = get_settings()
    settings.ensure_data_dirs()
    init_db()

    if settings.seed_on_startup:
        session = get_session_factory()()
        try:
            note_repo = NoteRepository(session)
            if note_repo.count_notes() == 0:
                ingestion = IngestionService(
                    note_repo=note_repo,
                    vector_repo=get_vector_repository(),
                    embedding_service=get_embedding_service(),
                    metadata_service=MetadataService(get_llm_client()),
                    settings=settings,
                )
                seed_workspace_if_empty(
                    ingestion_service=ingestion,
                    note_repo=note_repo,
                    seed_dir=settings.seed_dir,
                )
        finally:
            session.close()

    yield


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        description="Personal AI Knowledge Management and Grounded Semantic RAG workspace.",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    application.include_router(pages.router)
    application.include_router(notes.router)
    application.include_router(search.router)
    application.include_router(chat.router)

    @application.get("/api/health", tags=["health"])
    def health_check(
        note_repo: NoteRepository = Depends(get_note_repository),
        vector_repo: VectorRepository = Depends(get_vector_repository),
    ) -> dict[str, str | int | bool]:
        llm = get_llm_client()
        return {
            "status": "ok",
            "app": settings.app_name,
            "indexed_notes": note_repo.count_notes(),
            "indexed_chunks": vector_repo.count_chunks(),
            "llm_provider": settings.llm_provider,
            "llm_configured": llm.is_configured(),
        }

    return application


app = create_app()
