"""SQLAlchemy database engine and session management for SQLite and PostgreSQL."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base declarative class for SQLAlchemy ORM models."""


def _configure_sqlite_pragmas(engine: Engine) -> None:
    """Enable SQLite foreign keys and WAL journal mode when using SQLite."""
    if not engine.url.drivername.startswith("sqlite"):
        return

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def create_engine_for_url(database_url: str) -> Engine:
    """Create a SQLAlchemy engine supporting both SQLite and PostgreSQL."""
    is_sqlite = database_url.startswith("sqlite")
    engine_kwargs: dict = {"future": True}
    if is_sqlite:
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        engine_kwargs["pool_pre_ping"] = True

    engine = create_engine(database_url, **engine_kwargs)
    _configure_sqlite_pragmas(engine)
    return engine


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return cached SQLAlchemy engine configured from Settings."""
    settings = get_settings()
    settings.ensure_data_dirs()
    return create_engine_for_url(settings.database_url)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return cached sessionmaker bound to the default engine."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def init_db(engine: Engine | None = None) -> None:
    """Create all database tables (and pgvector extension on PostgreSQL)."""
    from app.models import domain  # noqa: F401 - register ORM models with Base.metadata

    target_engine = engine or get_engine()
    if target_engine.url.drivername.startswith("postgresql"):
        with target_engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=target_engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a clean SQLAlchemy session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
