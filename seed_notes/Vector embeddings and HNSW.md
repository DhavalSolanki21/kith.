# Vector embeddings and HNSW

## § 1 Dense Semantic Representation
The `sentence-transformers/all-MiniLM-L6-v2` encoder maps variable-length text chunks into L2-normalized 384-dimensional vectors. Because vectors are unit-normalized, cosine similarity reduces to a fast dot product ranging between `0.00` and `1.00`.

## § 2 HNSW Indexing in ChromaDB
ChromaDB persists vector collections locally using Hierarchical Navigable Small World (HNSW) graphs configured with `hnsw:space = cosine`. HNSW constructs multi-layer proximity graphs that achieve sub-linear approximate nearest-neighbor search while supporting metadata `where` filters for scoped retrieval.

## § 3 Chunk Overlap Trade-offs
Using ~400 tokens per chunk with a 50-token overlap prevents definitions or sentences near a paragraph boundary from losing their surrounding context during retrieval.
