"""Configurable embedding service supporting low-RAM Gemini API and local SentenceTransformers."""

import logging
import math
import threading
from typing import Literal

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


def _l2_normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        return vector
    return [v / norm for v in vector]


class EmbeddingService:
    """Encodes text via Google Gemini API (gemini-embedding-001) or local all-MiniLM-L6-v2."""

    _lock = threading.Lock()
    _models: dict[str, object] = {}

    def __init__(
        self,
        model_name: str | None = None,
        *,
        provider: Literal["api", "local"] | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or self.settings.embedding_provider
        if self.provider == "api":
            self.model_name = model_name or self.settings.gemini_embedding_model
        else:
            self.model_name = model_name or self.settings.embedding_model

    def _get_local_model(self):
        if self.model_name in self._models:
            return self._models[self.model_name]

        from sentence_transformers import SentenceTransformer

        with self._lock:
            if self.model_name not in self._models:
                try:
                    model = SentenceTransformer(self.model_name, local_files_only=True)
                except Exception:
                    logger.info("Model '%s' not found in local cache; downloading.", self.model_name)
                    model = SentenceTransformer(self.model_name)
                self._models[self.model_name] = model
        return self._models[self.model_name]

    def _embed_via_gemini_api(self, texts: list[str]) -> list[list[float]]:
        if not self.settings.gemini_api_key or not self.settings.gemini_api_key.strip():
            raise RuntimeError(
                "EMBEDDING_PROVIDER=api requires GEMINI_API_KEY to be set."
            )
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.settings.gemini_api_key)
        response = client.models.embed_content(
            model=self.model_name,
            contents=texts,
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        embeddings = getattr(response, "embeddings", None) or []
        return [_l2_normalize(list(item.values)) for item in embeddings]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Encode a list of texts into L2-normalized dense embeddings."""
        if not texts:
            return []
        if self.provider == "api":
            return self._embed_via_gemini_api(texts)

        model = self._get_local_model()
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [vec.tolist() for vec in vectors]

    def embed_query(self, query: str) -> list[float]:
        """Encode a single search or RAG query into a normalized embedding."""
        vectors = self.embed_texts([query])
        return vectors[0]
