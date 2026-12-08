# SQLAlchemy session lifecycle

## § 1 SQLite Concurrency & Integrity
For local single-node deployments, SQLite performs reliably when configured with `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL` (Write-Ahead Logging). Enabling WAL allows concurrent readers while writes commit atomically.

## § 2 Session-Per-Request Pattern
Each FastAPI request receives a dedicated SQLAlchemy `Session` yielded from a `get_db()` generator dependency and closed deterministically in a `finally` block. Setting `expire_on_commit=False` keeps ORM attributes accessible when mapping entities into Pydantic response schemas after commit.
