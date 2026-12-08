# FastAPI dependency injection

## § 1 Three-Tier Separation
Clean FastAPI services isolate HTTP transport concerns from business orchestration and storage access:
- **Routes (`app/api/`)**: Validate request payloads with Pydantic v2, invoke service dependencies via `Depends(...)`, and map domain exceptions to HTTP status codes.
- **Services (`app/services/`)**: Coordinate LLM extraction, chunking, embedding, search deduplication, and RAG prompt construction.
- **Repositories (`app/repositories/`)**: Encapsulate SQLAlchemy queries and ChromaDB collection operations.

## § 2 Testability via Overrides
Defining small dependency factories (`get_db`, `get_ingestion_service`, `get_chat_service`) allows `pytest` suites to override storage backends with isolated temporary SQLite databases and test vector stores via `app.dependency_overrides`.
