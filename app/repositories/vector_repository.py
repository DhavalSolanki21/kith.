"""ChromaDB repository supporting PersistentClient, HttpClient, and CloudClient."""

from dataclasses import dataclass
from typing import Any, Literal

import chromadb
from chromadb.api import ClientAPI
from chromadb.config import Settings as ChromaSettings

from app.core.config import Settings, get_settings
from app.services.ai.chunking_service import TextChunk


@dataclass(frozen=True)
class RetrievedChunk:
    """Chunk hit returned from ChromaDB with cosine similarity score."""

    chunk_id: str
    note_id: str
    category: str
    title: str
    section: str
    chunk_index: int
    text: str
    similarity: float


class VectorRepository:
    """Manages ChromaDB chunk vectors and metadata filtering across persistent, HTTP, and cloud modes."""

    def __init__(
        self,
        persist_directory: str | None = None,
        collection_name: str | None = None,
        client: ClientAPI | None = None,
        *,
        mode: Literal["persistent", "http", "cloud"] = "persistent",
        host: str = "localhost",
        port: int = 8001,
        ssl: bool = False,
        api_key: str | None = None,
        tenant: str | None = None,
        database: str | None = None,
        distance_metric: Literal["cosine", "l2", "ip"] = "cosine",
        anonymized_telemetry: bool = False,
    ) -> None:
        settings = get_settings()
        self.mode = mode
        self.collection_name = collection_name or settings.chroma_collection
        self.distance_metric = distance_metric

        chroma_cfg = ChromaSettings(anonymized_telemetry=anonymized_telemetry)

        if client is not None:
            self.client = client
        elif mode == "cloud":
            if not api_key or not tenant or not database:
                raise ValueError(
                    "CHROMA_MODE=cloud requires CHROMA_API_KEY, CHROMA_TENANT, and CHROMA_DATABASE."
                )
            self.client = chromadb.CloudClient(
                tenant=tenant,
                database=database,
                api_key=api_key,
                settings=chroma_cfg,
            )
        elif mode == "http":
            self.client = chromadb.HttpClient(
                host=host,
                port=port,
                ssl=ssl,
                settings=chroma_cfg,
            )
        else:
            persist_path = persist_directory or settings.chroma_persist_dir
            self.client = chromadb.PersistentClient(
                path=persist_path,
                settings=chroma_cfg,
            )

        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": distance_metric},
        )

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "VectorRepository":
        """Construct a VectorRepository configured from application Settings."""
        cfg = settings or get_settings()
        cfg.ensure_data_dirs()
        return cls(
            persist_directory=cfg.chroma_persist_dir,
            collection_name=cfg.chroma_collection,
            mode=cfg.chroma_mode,
            host=cfg.chroma_host,
            port=cfg.chroma_port,
            ssl=cfg.chroma_ssl,
            api_key=cfg.chroma_api_key,
            tenant=cfg.chroma_tenant,
            database=cfg.chroma_database,
            distance_metric=cfg.chroma_distance_metric,
            anonymized_telemetry=cfg.chroma_anonymized_telemetry,
        )

    def ping(self) -> bool:
        """Verify ChromaDB connectivity via heartbeat or count."""
        try:
            self.client.heartbeat()
            return True
        except Exception:
            try:
                _ = self.collection.count()
                return True
            except Exception:
                return False

    def upsert_note_chunks(
        self,
        *,
        note_id: str,
        category: str,
        title: str,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
    ) -> int:
        """Replace all stored vectors for note_id with fresh chunk embeddings."""
        self.delete_note_chunks(note_id)
        if not chunks:
            return 0

        ids = [f"{note_id}::chunk::{chunk.chunk_index}" for chunk in chunks]
        documents = [chunk.text for chunk in chunks]
        metadatas: list[dict[str, Any]] = [
            {
                "note_id": note_id,
                "category": category,
                "title": title,
                "section": chunk.section,
                "chunk_index": chunk.chunk_index,
            }
            for chunk in chunks
        ]
        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return len(chunks)

    def delete_note_chunks(self, note_id: str) -> None:
        """Delete all vector chunks belonging to note_id."""
        self.collection.delete(where={"note_id": note_id})

    def count_chunks(self) -> int:
        """Return total vector chunk count in the collection."""
        return int(self.collection.count())

    def query_similar(
        self,
        query_embedding: list[float],
        *,
        top_k: int = 5,
        category_filter: str | None = None,
        note_id_filter: str | None = None,
    ) -> list[RetrievedChunk]:
        """Query top-k similar chunks with optional Chroma metadata filtering."""
        total = self.count_chunks()
        if total == 0:
            return []

        where_filter: dict[str, Any] | None = None
        if note_id_filter and category_filter:
            where_filter = {
                "$and": [
                    {"note_id": note_id_filter},
                    {"category": category_filter},
                ]
            }
        elif note_id_filter:
            where_filter = {"note_id": note_id_filter}
        elif category_filter:
            where_filter = {"category": category_filter}

        n_results = min(max(1, top_k), total)
        query_kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where_filter is not None:
            query_kwargs["where"] = where_filter

        raw = self.collection.query(**query_kwargs)
        ids = (raw.get("ids") or [[]])[0]
        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        results: list[RetrievedChunk] = []
        for chunk_id, doc, meta, dist in zip(ids, docs, metas, distances):
            similarity = round(max(0.0, min(1.0, 1.0 - float(dist))), 4)
            results.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    note_id=str(meta.get("note_id", "")),
                    category=str(meta.get("category", "")),
                    title=str(meta.get("title", "")),
                    section=str(meta.get("section", "Overview")),
                    chunk_index=int(meta.get("chunk_index", 0)),
                    text=doc,
                    similarity=similarity,
                )
            )

        results.sort(key=lambda item: item.similarity, reverse=True)
        return results
