"""SQLAlchemy repository for persistent per-user chat sessions and messages."""

from datetime import datetime, timezone
import json

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.domain import ChatMessage, ChatSession


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ChatRepository:
    """Data-access layer for ChatSession and ChatMessage with strict user_id isolation."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_sessions(self, *, user_id: str) -> list[ChatSession]:
        """Return all chat sessions for a user ordered by most recently updated."""
        stmt = (
            select(ChatSession)
            .where(ChatSession.user_id == user_id)
            .order_by(ChatSession.updated_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def create_session(
        self,
        *,
        user_id: str,
        title: str = "New chat",
        scope_category: str | None = None,
        scope_note_id: str | None = None,
    ) -> ChatSession:
        """Create and persist a new chat session."""
        session = ChatSession(
            user_id=user_id,
            title=title.strip()[:100] or "New chat",
            scope_category=scope_category,
            scope_note_id=scope_note_id,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def get_session(self, session_id: str, *, user_id: str, with_messages: bool = False) -> ChatSession | None:
        """Fetch a chat session strictly scoped to user_id."""
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        if with_messages:
            stmt = stmt.options(joinedload(ChatSession.messages))
        return self.db.scalars(stmt).unique().first()

    def rename_session(self, session_id: str, *, user_id: str, title: str) -> ChatSession | None:
        """Rename a user's chat session."""
        session = self.get_session(session_id, user_id=user_id)
        if session is None:
            return None
        session.title = title.strip()[:100]
        session.updated_at = _utc_now()
        self.db.commit()
        self.db.refresh(session)
        return session

    def delete_session(self, session_id: str, *, user_id: str) -> bool:
        """Delete a user's chat session (cascades to messages)."""
        session = self.get_session(session_id, user_id=user_id)
        if session is None:
            return False
        self.db.delete(session)
        self.db.commit()
        return True

    def add_message(
        self,
        *,
        session: ChatSession,
        user_id: str,
        role: str,
        content: str,
        sources: list[dict] | None = None,
    ) -> ChatMessage:
        """Append a message to a session and bump session.updated_at."""
        msg = ChatMessage(
            session_id=session.id,
            user_id=user_id,
            role=role,
            content=content,
            sources_json=json.dumps(sources) if sources else None,
        )
        session.updated_at = _utc_now()
        self.db.add(msg)
        self.db.commit()
        self.db.refresh(msg)
        return msg
