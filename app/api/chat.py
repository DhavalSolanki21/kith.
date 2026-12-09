"""User-scoped grounded RAG chat API route."""

from fastapi import APIRouter, Depends

from app.api.deps import get_chat_service, get_current_user
from app.models.schemas import ChatRequest, ChatResponse, CurrentUser
from app.services.chat_service import ChatService

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat_with_notes(
    payload: ChatRequest,
    current_user: CurrentUser = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    """Answer a question strictly grounded in the current user's retrieved note chunks."""
    return chat_service.answer_question(payload, user_id=current_user.id)
