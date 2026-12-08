"""Startup seeding service for pre-populating kith. from seed_notes/ when empty."""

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
) -> int:
    """Seed sample Markdown notes on first run if the SQLite database has zero notes."""
    if note_repo.count_notes() > 0:
        return 0

    directory = Path(seed_dir)
    if not directory.exists() or not directory.is_dir():
        logger.info("Seed directory '%s' does not exist; skipping startup seeding.", directory)
        return 0

    seed_files = sorted(
        [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".txt"}],
        key=lambda p: p.name.lower(),
    )
    seeded_count = 0
    for path in seed_files:
        try:
            ingestion_service.ingest_file(filename=path.name, data=path.read_bytes())
            seeded_count += 1
        except Exception as exc:
            logger.warning("Failed to seed note '%s': %s", path.name, exc)

    logger.info("Seeded %d starter notes into kith. workspace.", seeded_count)
    return seeded_count
