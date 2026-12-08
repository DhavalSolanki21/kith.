"""FastAPI dependency providers for repositories and domain services."""

from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.repositories.note_repository import NoteRepository
from app.repositories.vector_repository import VectorRepository
from app.services.chat_service import ChatService
from app.services.embedding_service import EmbeddingService
from app.services.ingestion_service import IngestionService
from app.services.llm_client import LLMClient
from app.services.metadata_service import MetadataService
from app.services.search_service import SearchService


@lru_cache(maxsize=1)
def get_vector_repository() -> VectorRepository:
    """Return cached persistent ChromaDB repository."""
    settings = get_settings()
    settings.ensure_data_dirs()
    return VectorRepository(persist_directory=settings.chroma_persist_dir)


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    """Return cached local sentence-transformers embedding service."""
    return EmbeddingService(model_name=get_settings().embedding_model)


@lru_cache(maxsize=1)
def get_llm_client() -> LLMClient:
    """Return cached configurable LLM client."""
    return LLMClient(settings=get_settings())


def get_note_repository(db: Session = Depends(get_db)) -> NoteRepository:
    """Provide per-request SQLAlchemy NoteRepository."""
    return NoteRepository(db)


def get_metadata_service(
    llm_client: LLMClient = Depends(get_llm_client),
) -> MetadataService:
    """Provide MetadataService using configured LLM client."""
    return MetadataService(llm_client=llm_client)


def get_ingestion_service(
    note_repo: NoteRepository = Depends(get_note_repository),
    vector_repo: VectorRepository = Depends(get_vector_repository),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    metadata_service: MetadataService = Depends(get_metadata_service),
    settings: Settings = Depends(get_settings),
) -> IngestionService:
    """Provide IngestionService wired with SQLite, ChromaDB, embeddings, and metadata."""
    return IngestionService(
        note_repo=note_repo,
        vector_repo=vector_repo,
        embedding_service=embedding_service,
        metadata_service=metadata_service,
        settings=settings,
    )


def get_search_service(
    note_repo: NoteRepository = Depends(get_note_repository),
    vector_repo: VectorRepository = Depends(get_vector_repository),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> SearchService:
    """Provide SearchService for semantic and keyword search."""
    return SearchService(
        note_repo=note_repo,
        vector_repo=vector_repo,
        embedding_service=embedding_service,
    )


def get_chat_service(
    note_repo: NoteRepository = Depends(get_note_repository),
    vector_repo: VectorRepository = Depends(get_vector_repository),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    llm_client: LLMClient = Depends(get_llm_client),
) -> ChatService:
    """Provide ChatService for scoped, grounded RAG conversations."""
    return ChatService(
        note_repo=note_repo,
        vector_repo=vector_repo,
        embedding_service=embedding_service,
        llm_client=llm_client,
    )
