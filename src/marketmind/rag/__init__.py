"""
Architecture RAG Package (Section 11: rag/ingestion, retrieval, indexing)
"""

from marketmind.services.rag import (
    ChunkResult,
    DeterministicLocalEmbeddingProvider,
    DocumentParser,
    EmbeddingProvider,
    GeminiEmbeddingProvider,
    HybridRetriever,
    ParsedSection,
    RagEvaluator,
    RetrievedEvidence,
    SemanticChunker,
    VectorSearchResult,
    VectorStore,
    get_embedding_provider,
)

__all__ = [
    "DocumentParser",
    "ParsedSection",
    "SemanticChunker",
    "ChunkResult",
    "EmbeddingProvider",
    "DeterministicLocalEmbeddingProvider",
    "GeminiEmbeddingProvider",
    "get_embedding_provider",
    "VectorStore",
    "VectorSearchResult",
    "HybridRetriever",
    "RetrievedEvidence",
    "RagEvaluator",
]
