"""FastAPI dependency providers for auth, repositories, and domain services."""

import threading

from fastapi import Depends, HTTPException, Request, status
import httpx
import jwt
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.database import get_db, get_session_factory
from app.models.schemas import CurrentUser
from app.repositories.note_repository import NoteRepository
from app.repositories.vector_repository import PgVectorRepository, VectorRepository
from app.repositories.chat_repository import ChatRepository
from app.services.ai.embedding_service import EmbeddingService
from app.services.ai.llm_client import LLMClient
from app.services.ai.metadata_service import MetadataService
from app.services.chat_service import ChatService
from app.services.ingestion_service import IngestionService
from app.services.search_service import SearchService
from app.services.semantic_cache import SemanticCacheService
from app.services.telemetry import ObservabilityTracker, get_observability_tracker

_vector_repo_lock = threading.Lock()
_vector_repo_instance: VectorRepository | PgVectorRepository | None = None

_embedding_lock = threading.Lock()
_embedding_instance: EmbeddingService | None = None

_llm_lock = threading.Lock()
_llm_instance: LLMClient | None = None

_jwks_lock = threading.Lock()
_jwks_client: jwt.PyJWKClient | None = None


def _get_jwks_client(supabase_url: str) -> jwt.PyJWKClient:
    global _jwks_client
    if _jwks_client is not None:
        return _jwks_client
    with _jwks_lock:
        if _jwks_client is None:
            jwks_url = f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
            _jwks_client = jwt.PyJWKClient(jwks_url, cache_keys=True)
    return _jwks_client


def get_vector_repository() -> VectorRepository | PgVectorRepository:
    """Return thread-safe singleton vector repository (pgvector or ChromaDB)."""
    global _vector_repo_instance
    if _vector_repo_instance is not None:
        return _vector_repo_instance
    with _vector_repo_lock:
        if _vector_repo_instance is None:
            settings = get_settings()
            if settings.resolved_vector_backend == "pgvector":
                _vector_repo_instance = PgVectorRepository(session_factory=get_session_factory())
            else:
                _vector_repo_instance = VectorRepository.from_settings(settings)
    return _vector_repo_instance


def get_embedding_service() -> EmbeddingService:
    """Return thread-safe singleton embedding service (API or local)."""
    global _embedding_instance
    if _embedding_instance is not None:
        return _embedding_instance
    with _embedding_lock:
        if _embedding_instance is None:
            _embedding_instance = EmbeddingService(settings=get_settings())
    return _embedding_instance


def get_llm_client() -> LLMClient:
    """Return thread-safe singleton LLM client."""
    global _llm_instance
    if _llm_instance is not None:
        return _llm_instance
    with _llm_lock:
        if _llm_instance is None:
            _llm_instance = LLMClient(settings=get_settings())
    return _llm_instance


def get_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    """Validate Supabase Bearer JWT or allow local DEV_AUTH_BYPASS."""
    if settings.dev_auth_bypass:
        test_uid = request.headers.get("X-Test-User-Id", "").strip()
        return CurrentUser(
            id=test_uid or "dev-local-user",
            email=f"{test_uid or 'dev'}@kith.local",
        )

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization Bearer token.",
        )

    token = auth_header.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty Bearer token.",
        )

    try:
        alg = (jwt.get_unverified_header(token).get("alg") or "HS256").upper()
    except jwt.PyJWTError:
        alg = "HS256"

    if alg == "HS256" and settings.supabase_jwt_secret:
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
            )
            sub = str(payload.get("sub", "")).strip()
            if not sub:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")
            return CurrentUser(id=sub, email=payload.get("email"))
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid or expired token: {exc}",
            ) from exc

    if alg in {"ES256", "RS256"} and settings.supabase_url:
        try:
            signing_key = _get_jwks_client(settings.supabase_url).get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience="authenticated",
            )
            sub = str(payload.get("sub", "")).strip()
            if not sub:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")
            return CurrentUser(id=sub, email=payload.get("email"))
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid or expired token: {exc}",
            ) from exc

    if settings.supabase_url and settings.supabase_anon_key:
        try:
            url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    url,
                    headers={
                        "apikey": settings.supabase_anon_key,
                        "Authorization": f"Bearer {token}",
                    },
                )
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Supabase rejected access token.",
                )
            data = resp.json()
            uid = str(data.get("id", "")).strip()
            if not uid:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user payload.")
            return CurrentUser(id=uid, email=data.get("email"))
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Auth verification failed: {exc}",
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication is enabled but Supabase credentials are not configured.",
    )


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
    """Provide IngestionService wired with relational storage, ChromaDB, embeddings, and metadata."""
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


def get_semantic_cache_service() -> SemanticCacheService:
    """Provide SemanticCacheService instance."""
    return SemanticCacheService()


def get_telemetry_tracker() -> ObservabilityTracker:
    """Provide global ObservabilityTracker singleton."""
    return get_observability_tracker()


def get_chat_service(
    note_repo: NoteRepository = Depends(get_note_repository),
    vector_repo: VectorRepository = Depends(get_vector_repository),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    llm_client: LLMClient = Depends(get_llm_client),
    semantic_cache: SemanticCacheService = Depends(get_semantic_cache_service),
    telemetry: ObservabilityTracker = Depends(get_telemetry_tracker),
    settings: Settings = Depends(get_settings),
) -> ChatService:
    """Provide ChatService for scoped, grounded RAG conversations."""
    return ChatService(
        note_repo=note_repo,
        vector_repo=vector_repo,
        embedding_service=embedding_service,
        llm_client=llm_client,
        semantic_cache=semantic_cache,
        telemetry=telemetry,
        settings=settings,
    )


def get_chat_repository(db: Session = Depends(get_db)) -> ChatRepository:
    """Provide ChatRepository bound to the current request's database session."""
    return ChatRepository(db)
