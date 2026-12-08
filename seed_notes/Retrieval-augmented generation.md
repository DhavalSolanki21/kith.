# Retrieval-augmented generation

## § 1 Core Pipeline
Retrieval-Augmented Generation (RAG) pairs a dense semantic retriever with a language model so responses remain anchored in verified personal or domain documents instead of relying solely on parametric weights.

During ingestion, source documents are cleaned while preserving section headers, split into overlapping ~400-token chunks with 50-token overlap, and encoded into normalized 384-dimensional vectors using `all-MiniLM-L6-v2`.

## § 2 Grounded generation
At query time, the user's question is embedded into the same vector space and matched against ChromaDB using cosine similarity. Only the top 4 to 5 chunks—optionally scoped by folder category or a specific note ID—are passed into the system prompt.

Strict grounding requires three rules:
1. Answer exclusively from the supplied excerpts.
2. Cite every claim inline with numbered brackets such as `[1]` and `[2]`.
3. Explicitly state when the indexed notes lack sufficient evidence instead of fabricating details.

## § 3 Citation verification
Preserving structural metadata (`note_id`, `category`, `title`, `section`, `chunk_index`) on every vector enables the UI to render clickable source badges alongside cosine similarity scores so users can jump straight to the underlying note section.
