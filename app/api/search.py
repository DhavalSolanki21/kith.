"""User-scoped semantic and keyword search API routes."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user, get_search_service
from app.models.schemas import CurrentUser, SearchResponse
from app.services.search_service import SearchService

router = APIRouter(prefix="/api", tags=["search"])


@router.get("/search", response_model=SearchResponse)
def search_notes(
    q: str = Query(default="", max_length=500),
    mode: Literal["semantic", "keyword"] = Query(default="semantic"),
    limit: int = Query(default=10, ge=1, le=50),
    current_user: CurrentUser = Depends(get_current_user),
    search_service: SearchService = Depends(get_search_service),
) -> SearchResponse:
    """Search the current user's notes using semantic embeddings or keyword fallback."""
    return search_service.search(q, user_id=current_user.id, mode=mode, limit=limit)
