"""Persistent ChromaDB repository for semantic chunk storage and filtered cosine search."""

from dataclasses import dataclass
from typing import Any

import chromadb
from chromadb.api import ClientAPI

from app.core.config import get_settings
from app.services.chunking_service import TextChunk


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
    """Manages persistent ChromaDB chunk vectors and metadata filtering."""

    def __init__(
        self,
        persist_directory: str | None = None,
        collection_name: str = "kith_notes",
        client: ClientAPI | None = None,
    ) -> None:
        if client is not None:
            self.client = client
        else:
            settings = get_settings()
            persist_path = persist_directory or settings.chroma_persist_dir
            self.client = chromadb.PersistentClient(path=persist_path)

        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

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

        # When filtering, check matching item count first or cap gracefully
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
