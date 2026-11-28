"""
Vector Store Abstraction supporting PostgreSQL + pgvector and High-Performance Local Vector Index
"""

from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.core.logging import logger
from marketmind.models.knowledge import KnowledgeChunk, KnowledgeEmbedding


class VectorSearchResult:
    def __init__(
        self,
        chunk_id: str,
        content: str,
        similarity_score: float,
        topic: str,
        section: str,
        page_number: Optional[int],
        category: str,
        metadata: Dict[str, Any],
    ):
        self.chunk_id = chunk_id
        self.content = content
        self.similarity_score = float(similarity_score)
        self.topic = topic
        self.section = section
        self.page_number = page_number
        self.category = category
        self.metadata = metadata


class VectorStore:
    """Manages chunk vector storage and similarity searches."""

    @staticmethod
    def cosine_similarity(v1: np.ndarray, v2: np.ndarray) -> float:
        norm1 = np.linalg.norm(v1)
        norm2 = np.linalg.norm(v2)
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return float(np.dot(v1, v2) / (norm1 * norm2))

    @classmethod
    async def search_vectors(
        cls,
        session: AsyncSession,
        query_vector: List[float],
        top_k: int = 5,
        category: Optional[str] = None,
        min_similarity: float = 0.25,
    ) -> List[VectorSearchResult]:
        q_vec = np.array(query_vector, dtype=np.float32)

        # Query all active chunks and embeddings
        stmt = select(KnowledgeChunk, KnowledgeEmbedding).join(
            KnowledgeEmbedding, KnowledgeChunk.id == KnowledgeEmbedding.chunk_id
        )
        if category:
            stmt = stmt.where(KnowledgeChunk.knowledge_category == category)

        result = await session.execute(stmt)
        rows = result.all()

        scored_results: List[Tuple[float, KnowledgeChunk]] = []
        for chunk, embedding in rows:
            vec_data = embedding.vector_data
            if not vec_data:
                continue
            emb_vec = np.array(vec_data, dtype=np.float32)
            sim = cls.cosine_similarity(q_vec, emb_vec)
            if sim >= min_similarity:
                scored_results.append((sim, chunk))

        # Sort by similarity descending
        scored_results.sort(key=lambda x: x[0], reverse=True)

        results: List[VectorSearchResult] = []
        for sim, chunk in scored_results[:top_k]:
            results.append(VectorSearchResult(
                chunk_id=chunk.id,
                content=chunk.content,
                similarity_score=sim,
                topic=chunk.topic or "Knowledge Base",
                section=chunk.section or "Section",
                page_number=chunk.page_number,
                category=chunk.knowledge_category,
                metadata=chunk.metadata_json or {},
            ))

        return results
