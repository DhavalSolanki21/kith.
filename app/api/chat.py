"""User-scoped grounded RAG chat and persistent chat history API routes."""

import json

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.deps import get_chat_repository, get_chat_service, get_current_user
from app.models.schemas import (
    ChatMessageRead,
    ChatRequest,
    ChatResponse,
    ChatSessionCreate,
    ChatSessionDetail,
    ChatSessionRename,
    ChatSessionSummary,
    ChatSource,
    CurrentUser,
)
from app.repositories.chat_repository import ChatRepository
from app.services.chat_service import ChatService, PromptInjectionError

router = APIRouter(prefix="/api", tags=["chat"])


def _auto_title(query: str) -> str:
    """Derive a concise 45-character thread title from the first user question."""
    cleaned = " ".join(query.strip().split())
    if len(cleaned) <= 45:
        return cleaned
    return cleaned[:42].rstrip() + "..."


def _session_to_summary(session) -> ChatSessionSummary:
    return ChatSessionSummary(
        id=session.id,
        title=session.title,
        scope_category=session.scope_category,
        scope_note_id=session.scope_note_id,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.get("/chats", response_model=list[ChatSessionSummary])
def list_chat_sessions(
    current_user: CurrentUser = Depends(get_current_user),
    chat_repo: ChatRepository = Depends(get_chat_repository),
) -> list[ChatSessionSummary]:
    """List all persistent chat sessions for the current user."""
    sessions = chat_repo.list_sessions(user_id=current_user.id)
    return [_session_to_summary(s) for s in sessions]


@router.post("/chats", response_model=ChatSessionSummary, status_code=status.HTTP_201_CREATED)
def create_chat_session(
    payload: ChatSessionCreate,
    current_user: CurrentUser = Depends(get_current_user),
    chat_repo: ChatRepository = Depends(get_chat_repository),
) -> ChatSessionSummary:
    """Create a new empty chat session for the current user."""
    session = chat_repo.create_session(
        user_id=current_user.id,
        title=payload.title,
        scope_category=payload.scope_category,
        scope_note_id=payload.scope_note_id,
    )
    return _session_to_summary(session)


@router.get("/chats/{session_id}", response_model=ChatSessionDetail)
def get_chat_session(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    chat_repo: ChatRepository = Depends(get_chat_repository),
) -> ChatSessionDetail:
    """Fetch a single chat session and its ordered messages."""
    session = chat_repo.get_session(session_id, user_id=current_user.id, with_messages=True)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    messages = [
        ChatMessageRead(
            id=msg.id,
            role=msg.role,
            content=msg.content,
            sources=[ChatSource(**src) for src in json.loads(msg.sources_json)] if msg.sources_json else [],
            created_at=msg.created_at,
        )
        for msg in session.messages
    ]
    return ChatSessionDetail(
        id=session.id,
        title=session.title,
        scope_category=session.scope_category,
        scope_note_id=session.scope_note_id,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=messages,
    )


@router.patch("/chats/{session_id}", response_model=ChatSessionSummary)
def rename_chat_session(
    session_id: str,
    payload: ChatSessionRename,
    current_user: CurrentUser = Depends(get_current_user),
    chat_repo: ChatRepository = Depends(get_chat_repository),
) -> ChatSessionSummary:
    """Rename a chat session owned by the current user."""
    session = chat_repo.rename_session(session_id, user_id=current_user.id, title=payload.title)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    return _session_to_summary(session)


@router.delete("/chats/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat_session(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    chat_repo: ChatRepository = Depends(get_chat_repository),
) -> Response:
    """Delete a chat session and cascade-delete its messages."""
    deleted = chat_repo.delete_session(session_id, user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/chat", response_model=ChatResponse)
def chat_with_notes(
    payload: ChatRequest,
    current_user: CurrentUser = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
    chat_repo: ChatRepository = Depends(get_chat_repository),
) -> ChatResponse:
    """Answer a question strictly grounded in the current user's retrieved note chunks."""
    if payload.session_id:
        session = chat_repo.get_session(payload.session_id, user_id=current_user.id)
        if session is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    else:
        session = chat_repo.create_session(
            user_id=current_user.id,
            title=_auto_title(payload.query),
            scope_category=payload.category_filter,
            scope_note_id=payload.note_id_filter,
        )

    if session.title == "New chat":
        chat_repo.rename_session(session.id, user_id=current_user.id, title=_auto_title(payload.query))

    try:
        response = chat_service.answer_question(payload, user_id=current_user.id)
    except PromptInjectionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    chat_repo.add_message(
        session=session,
        user_id=current_user.id,
        role="user",
        content=payload.query,
    )
    chat_repo.add_message(
        session=session,
        user_id=current_user.id,
        role="assistant",
        content=response.answer,
        sources=[src.model_dump() for src in response.sources],
    )

    response.session_id = session.id
    response.session_title = session.title
    return response
