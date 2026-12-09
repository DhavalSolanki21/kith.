"""End-to-end FastAPI integration tests for ingestion, tree, search, and grounded RAG chat."""

from fastapi.testclient import TestClient


def _build_minimal_pdf(text: str) -> bytes:
    """Construct a valid single-page PDF byte payload containing ASCII text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            f"5 0 obj << /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream endobj\n"
        ),
    ]
    header = b"%PDF-1.4\n"
    offsets = []
    body = bytearray(header)
    for obj in objects:
        offsets.append(len(body))
        body.extend(obj)
    xref_pos = len(body)
    body.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for offset in offsets:
        body.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    body.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(body)


def test_upload_markdown_and_pdf_and_tree_grouping(api_client: TestClient) -> None:
    md_payload = (
        b"# Grounded RAG Architecture\n\n"
        b"## \xc2\xa7 1 Cosine Retrieval\n"
        b"Embed chunks using all-MiniLM-L6-v2 and rank by cosine similarity.\n"
    )
    res_md = api_client.post(
        "/api/notes/upload",
        files={"file": ("rag-architecture.md", md_payload, "text/markdown")},
    )
    assert res_md.status_code == 201
    md_note = res_md.json()
    assert md_note["status"] == "Indexed"
    assert md_note["category"] == "AI and Machine Learning"
    assert md_note["chunk_count"] >= 1

    # Second note in Python Engineering via raw Markdown create endpoint
    res_py = api_client.post(
        "/api/notes/create",
        json={
            "title": "FastAPI Dependency Injection",
            "content": "# FastAPI\n\n§ 1 Routing\nUse Depends(get_db) for clean session lifecycle.",
        },
    )
    assert res_py.status_code == 201
    py_note = res_py.json()
    assert py_note["category"] == "Python Engineering"

    # Upload a PDF file that also classifies into AI/ML and consolidates with existing folder
    pdf_bytes = _build_minimal_pdf("Section 1 RAG Vectors and ChromaDB Cosine Search")
    res_pdf = api_client.post(
        "/api/notes/upload",
        files={"file": ("vector-paper.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_pdf.status_code == 201
    pdf_note = res_pdf.json()
    assert pdf_note["file_type"] == "pdf"
    assert pdf_note["category"] == "AI and Machine Learning"

    # Tree must show 2 consolidated folders, 3 notes total, and UTC 'Z' timestamps
    res_tree = api_client.get("/api/notes/tree")
    assert res_tree.status_code == 200
    tree = res_tree.json()
    assert tree["total_notes"] == 3
    assert tree["total_categories"] == 2
    assert tree["folders"][0]["updated_at"].endswith("Z")
    assert tree["folders"][0]["notes"][0]["updated_at"].endswith("Z")
    folder_counts = {f["name"]: f["note_count"] for f in tree["folders"]}
    assert folder_counts == {
        "AI and Machine Learning": 2,
        "Python Engineering": 1,
    }


def test_semantic_and_keyword_search_endpoints(api_client: TestClient) -> None:
    api_client.post(
        "/api/notes/create",
        json={
            "title": "HNSW Vector Indexes",
            "content": "# Vector Store\n\n§ 1 HNSW\nChromaDB builds HNSW proximity graphs for cosine retrieval.",
        },
    )
    api_client.post(
        "/api/notes/create",
        json={
            "title": "SQLite WAL Mode",
            "content": "# Database\n\n§ 1 WAL\nEnable Write-Ahead Logging in SQLAlchemy for SQLite concurrency.",
        },
    )

    sem_res = api_client.get("/api/search", params={"q": "HNSW proximity graphs", "mode": "semantic"})
    assert sem_res.status_code == 200
    sem_data = sem_res.json()
    assert sem_data["mode"] == "semantic"
    assert sem_data["total"] >= 1
    assert sem_data["results"][0]["note"]["title"] == "HNSW Vector Indexes"
    assert sem_data["results"][0]["similarity"] is not None

    kw_res = api_client.get("/api/search", params={"q": "Write-Ahead", "mode": "keyword"})
    assert kw_res.status_code == 200
    kw_data = kw_res.json()
    assert kw_data["mode"] == "keyword"
    assert kw_data["total"] == 1
    assert kw_data["results"][0]["note"]["title"] == "SQLite WAL Mode"


def test_grounded_rag_chat_with_scope_filtering_and_note_lifecycle(api_client: TestClient) -> None:
    r1 = api_client.post(
        "/api/notes/create",
        json={
            "title": "RAG Grounding Rules",
            "content": "# Grounding\n\n§ 2 Citations\nCite every retrieved chunk using numbered brackets [1].",
        },
    ).json()
    r2 = api_client.post(
        "/api/notes/create",
        json={
            "title": "FastAPI Testing",
            "content": "# Testing\n\n§ 1 Overrides\nUse app.dependency_overrides in pytest integration suites.",
        },
    ).json()

    # Scoped by category
    chat_cat = api_client.post(
        "/api/chat",
        json={
            "query": "How should citations be formatted?",
            "category_filter": r1["category"],
        },
    )
    assert chat_cat.status_code == 200
    cat_data = chat_cat.json()
    assert "[1]" in cat_data["answer"]
    assert len(cat_data["sources"]) >= 1
    assert all(src["category"] == r1["category"] for src in cat_data["sources"])

    # Scoped by specific note_id
    chat_note = api_client.post(
        "/api/chat",
        json={
            "query": "How do pytest integration suites override dependencies?",
            "note_id_filter": r2["id"],
        },
    )
    assert chat_note.status_code == 200
    note_data = chat_note.json()
    assert len(note_data["sources"]) >= 1
    assert all(src["note_id"] == r2["id"] for src in note_data["sources"])

    # Inspect detail, reindex, and delete
    detail_res = api_client.get(f"/api/notes/{r1['id']}")
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == r1["id"]

    reindex_res = api_client.post(f"/api/notes/{r1['id']}/reindex")
    assert reindex_res.status_code == 200
    assert reindex_res.json()["status"] == "Indexed"

    del_res = api_client.delete(f"/api/notes/{r1['id']}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    missing_res = api_client.get(f"/api/notes/{r1['id']}")
    assert missing_res.status_code == 404


def test_resume_section_extraction_and_project_counting_query(api_client: TestClient) -> None:
    resume_txt = (
        b"Dhaval Solanki\n"
        b"PROFESSIONAL SUMMARY\n"
        b"Backend and AI/ML engineer building FastAPI and scikit-learn systems.\n"
        b"TECHNICAL SKILLS\n"
        b"Programming:Python, SQL, JavaScript\n"
        b"PROJECTS\n"
        b"JusticeWatch - Judicial Case Analytics Platform\n"
        b"Python, Django, React, SQLite\n"
        b"Nexora - Predictive Analytics Platform\n"
        b"Python, FastAPI, scikit-learn\n"
        b"InfoManage - Student CRM and Document Vault\n"
        b"Python, Django, SQLite\n"
        b"EDUCATION\n"
        b"B.E. in AI and Data Science2028\n"
    )
    up_res = api_client.post(
        "/api/notes/upload",
        files={"file": ("resume.txt", resume_txt, "text/plain")},
    )
    assert up_res.status_code == 201
    note = up_res.json()
    assert "## PROJECTS" in note["content"]
    assert "Programming: Python" in note["content"]
    assert note["chunk_count"] >= 3

    chat_res = api_client.post(
        "/api/chat",
        json={
            "query": "can you tell how much projects I have in this resume?",
            "note_id_filter": note["id"],
        },
    )
    assert chat_res.status_code == 200
    data = chat_res.json()
    assert len(data["sources"]) >= 1
    assert data["sources"][0]["section"] == "PROJECTS"
    assert "JusticeWatch" in data["sources"][0]["snippet"]
    assert "InfoManage" in data["sources"][0]["snippet"]

    # Turn 2 follow-up: "can you tell me short descriptions" should contextualize via history
    followup_res = api_client.post(
        "/api/chat",
        json={
            "query": "can you tell me short descriptions",
            "note_id_filter": note["id"],
            "history": [
                {"role": "user", "content": "can you tell how much projects I have in this resume?"},
                {"role": "assistant", "content": data["answer"]},
            ],
        },
    )
    assert followup_res.status_code == 200
    f_data = followup_res.json()
    assert f_data["sources"][0]["section"] == "PROJECTS"
    assert "[1]" in f_data["answer"]


def test_multi_tenant_isolation_between_users(api_client: TestClient) -> None:
    headers_a = {"X-Test-User-Id": "user-a"}
    headers_b = {"X-Test-User-Id": "user-b"}

    res_a = api_client.post(
        "/api/notes/create",
        headers=headers_a,
        json={
            "title": "Project Apollo",
            "category": "AI and Machine Learning",
            "content": "# Apollo\nSecret internal architecture for Project Apollo.",
        },
    )
    assert res_a.status_code == 201
    note_a_id = res_a.json()["id"]

    # User B creates a note in the same category name (per-user unique constraint)
    res_b = api_client.post(
        "/api/notes/create",
        headers=headers_b,
        json={
            "title": "Project Zeus",
            "category": "AI and Machine Learning",
            "content": "# Zeus\nPublic notes for Project Zeus.",
        },
    )
    assert res_b.status_code == 201

    # User B tree only contains Project Zeus
    tree_b = api_client.get("/api/notes/tree", headers=headers_b).json()
    assert tree_b["total_notes"] == 1
    assert tree_b["folders"][0]["notes"][0]["title"] == "Project Zeus"

    # User B cannot read or delete User A's note
    assert api_client.get(f"/api/notes/{note_a_id}", headers=headers_b).status_code == 404
    assert api_client.delete(f"/api/notes/{note_a_id}", headers=headers_b).status_code == 404

    # User B search & RAG chat cannot see User A's Apollo note
    search_b = api_client.get("/api/search", params={"q": "Apollo", "mode": "keyword"}, headers=headers_b).json()
    assert search_b["total"] == 0

    chat_b = api_client.post(
        "/api/chat",
        headers=headers_b,
        json={"query": "What is Project Apollo?"},
    ).json()
    assert all(src["note_id"] != note_a_id for src in chat_b["sources"])


def test_workspace_html_and_health_endpoints(api_client: TestClient) -> None:
    auth_cfg = api_client.get("/api/auth/config")
    assert auth_cfg.status_code == 200
    assert "auth_enabled" in auth_cfg.json()

    html_res = api_client.get("/")
    assert html_res.status_code == 200
    assert "kith" in html_res.text
    assert "chat-maximize-btn" in html_res.text

    health_res = api_client.get("/api/health")
    assert health_res.status_code == 200
    health = health_res.json()
    assert health["status"] == "ok"
    assert health["database"] == "ok"
    assert health["chromadb"]["status"] == "ok"
    assert health["chromadb"]["metric"] == "cosine"
