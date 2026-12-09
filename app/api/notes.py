"""User-scoped note ingestion, symmetric tree, reader detail, re-index, and delete routes."""

from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.api.deps import get_current_user, get_ingestion_service, get_note_repository
from app.core.config import Settings, get_settings
from app.models.schemas import CurrentUser, NoteCreateRequest, NoteDetailResponse, NoteTreeResponse
from app.repositories.note_repository import NoteRepository
from app.services.ingestion_service import IngestionService, note_to_detail
from app.services.seed_service import seed_workspace_if_empty

router = APIRouter(prefix="/api/notes", tags=["notes"])


@router.post("/upload", response_model=NoteDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_note(
    file: UploadFile = File(...),
    current_user: CurrentUser = Depends(get_current_user),
    ingestion_service: IngestionService = Depends(get_ingestion_service),
    settings: Settings = Depends(get_settings),
) -> NoteDetailResponse:
    """Upload and index a .md, .txt, or .pdf note file for the current user."""
    filename = file.filename or "untitled.md"
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size ({settings.max_upload_bytes // (1024 * 1024)} MB).",
        )
    try:
        return ingestion_service.ingest_file(
            user_id=current_user.id,
            filename=filename,
            data=data,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/create", response_model=NoteDetailResponse, status_code=status.HTTP_201_CREATED)
def create_note(
    payload: NoteCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    ingestion_service: IngestionService = Depends(get_ingestion_service),
) -> NoteDetailResponse:
    """Create and index a raw Markdown note for the current user."""
    try:
        return ingestion_service.create_note(
            user_id=current_user.id,
            title=payload.title,
            content=payload.content,
            category=payload.category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/seed-samples")
def seed_sample_notes(
    current_user: CurrentUser = Depends(get_current_user),
    note_repo: NoteRepository = Depends(get_note_repository),
    ingestion_service: IngestionService = Depends(get_ingestion_service),
    settings: Settings = Depends(get_settings),
) -> dict[str, int]:
    """Load starter sample notes into the current user's empty workspace."""
    seeded = seed_workspace_if_empty(
        ingestion_service=ingestion_service,
        note_repo=note_repo,
        seed_dir=settings.seed_dir,
        user_id=current_user.id,
    )
    return {"seeded": seeded}


@router.get("/tree", response_model=NoteTreeResponse)
def get_notes_tree(
    sort: Literal["updated_desc", "updated_asc", "title_asc"] = Query(default="updated_desc"),
    current_user: CurrentUser = Depends(get_current_user),
    ingestion_service: IngestionService = Depends(get_ingestion_service),
) -> NoteTreeResponse:
    """Return the current user's notes grouped symmetrically under their category folders."""
    return ingestion_service.get_tree(user_id=current_user.id, sort=sort)


@router.get("/{note_id}", response_model=NoteDetailResponse)
def get_note_detail(
    note_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    note_repo: NoteRepository = Depends(get_note_repository),
) -> NoteDetailResponse:
    """Return full content and extracted metadata for a user's note."""
    note = note_repo.get_note(note_id, user_id=current_user.id)
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")
    return note_to_detail(note)


@router.post("/{note_id}/reindex", response_model=NoteDetailResponse)
def reindex_note(
    note_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    ingestion_service: IngestionService = Depends(get_ingestion_service),
) -> NoteDetailResponse:
    """Re-classify metadata and rebuild vector chunks for a user's note."""
    updated = ingestion_service.reindex_note(note_id, user_id=current_user.id)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")
    return updated


@router.delete("/{note_id}")
def delete_note(
    note_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    ingestion_service: IngestionService = Depends(get_ingestion_service),
) -> dict[str, str | bool]:
    """Delete a user's note from relational storage and remove its chunks from ChromaDB."""
    deleted = ingestion_service.delete_note(note_id, user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")
    return {"deleted": True, "id": note_id}
