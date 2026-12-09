"""Integration tests for persistent per-user chat history and tenant isolation."""

from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import create_app
from app.models.schemas import CurrentUser


def test_chat_session_crud_auto_title_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'chat_test.db'}")
    monkeypatch.setenv("VECTOR_BACKEND", "chroma")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")

    from app.api import deps
    from app.core.config import get_settings
    from app.db.database import get_engine, get_session_factory

    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    deps._vector_repo_instance = None

    app = create_app()
    active_user = CurrentUser(id="user-a", email="a@example.com")
    app.dependency_overrides[get_current_user] = lambda: active_user

    with TestClient(app) as client:
        # 1. Create empty session
        res = client.post("/api/chats", json={"title": "New chat"})
        assert res.status_code == 201
        session_id = res.json()["id"]

        # 2. Send first message -> auto-titles session & persists messages
        chat_res = client.post(
            "/api/chat",
            json={"query": "Summarize my project milestones", "session_id": session_id},
        )
        assert chat_res.status_code == 200
        chat_data = chat_res.json()
        assert chat_data["session_id"] == session_id
        assert chat_data["session_title"] == "Summarize my project milestones"

        # 3. Fetch session detail -> 2 messages (user + assistant)
        detail_res = client.get(f"/api/chats/{session_id}")
        assert detail_res.status_code == 200
        assert len(detail_res.json()["messages"]) == 2

        # 4. Rename session
        rename_res = client.patch(f"/api/chats/{session_id}", json={"title": "Milestone Review"})
        assert rename_res.status_code == 200
        assert rename_res.json()["title"] == "Milestone Review"

        # 5. Switch to User B -> strict tenant isolation (cannot list, read, rename, or delete)
        active_user = CurrentUser(id="user-b", email="b@example.com")
        assert client.get("/api/chats").json() == []
        assert client.get(f"/api/chats/{session_id}").status_code == 404
        assert client.patch(f"/api/chats/{session_id}", json={"title": "Hacked"}).status_code == 404
        assert client.delete(f"/api/chats/{session_id}").status_code == 404

        # 6. Switch back to User A and delete
        active_user = CurrentUser(id="user-a", email="a@example.com")
        assert client.delete(f"/api/chats/{session_id}").status_code == 204
        assert client.get(f"/api/chats/{session_id}").status_code == 404
