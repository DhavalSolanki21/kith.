"""Startup / on-demand seeding service for populating starter notes per user."""

import logging
from pathlib import Path

from app.repositories.note_repository import NoteRepository
from app.services.ingestion_service import IngestionService

logger = logging.getLogger(__name__)


def seed_workspace_if_empty(
    *,
    ingestion_service: IngestionService,
    note_repo: NoteRepository,
    seed_dir: str | Path,
    user_id: str,
) -> int:
    """Seed sample Markdown notes for user_id if their personal workspace is empty."""
    if note_repo.count_notes(user_id=user_id) > 0:
        return 0

    directory = Path(seed_dir)
    if not directory.exists() or not directory.is_dir():
        logger.info("Seed directory '%s' does not exist; skipping seeding.", directory)
        return 0

    seed_files = sorted(
        [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".txt"}],
        key=lambda p: p.name.lower(),
    )
    seeded_count = 0
    for path in seed_files:
        try:
            ingestion_service.ingest_file(
                user_id=user_id,
                filename=path.name,
                data=path.read_bytes(),
            )
            seeded_count += 1
        except Exception as exc:
            logger.warning("Failed to seed note '%s': %s", path.name, exc)

    logger.info("Seeded %d starter notes for user '%s'.", seeded_count, user_id)
    return seeded_count
