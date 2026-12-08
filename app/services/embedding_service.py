"""Local sentence-transformers embedding service (all-MiniLM-L6-v2)."""

import logging
import threading

from sentence_transformers import SentenceTransformer

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Thread-safe lazy singleton wrapper around SentenceTransformer."""

    _lock = threading.Lock()
    _models: dict[str, SentenceTransformer] = {}

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or get_settings().embedding_model

    def _get_model(self) -> SentenceTransformer:
        if self.model_name in self._models:
            return self._models[self.model_name]

        with self._lock:
            if self.model_name not in self._models:
                try:
                    # Prefer local HuggingFace cache first so offline/sandbox runs are instant.
                    model = SentenceTransformer(self.model_name, local_files_only=True)
                except Exception:
                    logger.info("Model '%s' not found in local cache; downloading.", self.model_name)
                    model = SentenceTransformer(self.model_name)
                self._models[self.model_name] = model
        return self._models[self.model_name]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Encode a list of texts into L2-normalized dense embeddings."""
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [vec.tolist() for vec in vectors]

    def embed_query(self, query: str) -> list[float]:
        """Encode a single search or RAG query into a normalized embedding."""
        vectors = self.embed_texts([query])
        return vectors[0]
