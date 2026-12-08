"""Note ingestion, symmetric tree, reader detail, re-index, and delete routes."""

from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.api.deps import get_ingestion_service, get_note_repository
from app.core.config import Settings, get_settings
from app.repositories.note_repository import NoteRepository
from app.models.schemas import NoteCreateRequest, NoteDetailResponse, NoteTreeResponse
from app.services.ingestion_service import IngestionService, note_to_detail

router = APIRouter(prefix="/api/notes", tags=["notes"])


@router.post("/upload", response_model=NoteDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_note(
    file: UploadFile = File(...),
    ingestion_service: IngestionService = Depends(get_ingestion_service),
    settings: Settings = Depends(get_settings),
) -> NoteDetailResponse:
    """Upload and index a .md, .txt, or .pdf note file."""
    filename = file.filename or "untitled.md"
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size ({settings.max_upload_bytes // (1024 * 1024)} MB).",
        )
    try:
        return ingestion_service.ingest_file(filename=filename, data=data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/create", response_model=NoteDetailResponse, status_code=status.HTTP_201_CREATED)
def create_note(
    payload: NoteCreateRequest,
    ingestion_service: IngestionService = Depends(get_ingestion_service),
) -> NoteDetailResponse:
    """Create and index a raw Markdown note."""
    try:
        return ingestion_service.create_note(
            title=payload.title,
            content=payload.content,
            category=payload.category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/tree", response_model=NoteTreeResponse)
def get_notes_tree(
    sort: Literal["updated_desc", "updated_asc", "title_asc"] = Query(default="updated_desc"),
    ingestion_service: IngestionService = Depends(get_ingestion_service),
) -> NoteTreeResponse:
    """Return all notes grouped symmetrically under their category folders."""
    return ingestion_service.get_tree(sort=sort)


@router.get("/{note_id}", response_model=NoteDetailResponse)
def get_note_detail(
    note_id: str,
    note_repo: NoteRepository = Depends(get_note_repository),
) -> NoteDetailResponse:
    """Return full content and extracted metadata for a single note."""
    note = note_repo.get_note(note_id)
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")
    return note_to_detail(note)


@router.post("/{note_id}/reindex", response_model=NoteDetailResponse)
def reindex_note(
    note_id: str,
    ingestion_service: IngestionService = Depends(get_ingestion_service),
) -> NoteDetailResponse:
    """Re-classify metadata and rebuild vector chunks for a note."""
    updated = ingestion_service.reindex_note(note_id)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")
    return updated


@router.delete("/{note_id}")
def delete_note(
    note_id: str,
    ingestion_service: IngestionService = Depends(get_ingestion_service),
) -> dict[str, str | bool]:
    """Delete a note from SQLite and remove its chunks from ChromaDB."""
    deleted = ingestion_service.delete_note(note_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")
    return {"deleted": True, "id": note_id}
