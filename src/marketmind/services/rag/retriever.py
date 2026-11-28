"""
Hybrid Retrieval Engine (Dense Vector + BM25 Sparse Search + Reciprocal Rank Fusion)
Includes query expansion, context compression, and source attribution.
"""

import time
from typing import List, Dict, Any, Optional
from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.logging import logger
from marketmind.models.knowledge import KnowledgeChunk, RagRetrievalLog
from marketmind.services.rag.embeddings import get_embedding_provider
from marketmind.services.rag.vector_store import VectorStore, VectorSearchResult


class RetrievedEvidence:
    def __init__(
        self,
        chunk_id: str,
        content: str,
        score: float,
        topic: str,
        section: str,
        page_number: Optional[int],
        category: str,
        retrieval_method: str = "HYBRID_RRF",
    ):
        self.chunk_id = chunk_id
        self.content = content
        self.score = float(score)
        self.topic = topic
        self.section = section
        self.page_number = page_number
        self.category = category
        self.retrieval_method = retrieval_method

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "content": self.content,
            "score": round(self.score, 4),
            "topic": self.topic,
            "section": self.section,
            "page_number": self.page_number,
            "category": self.category,
            "retrieval_method": self.retrieval_method,
        }


class HybridRetriever:
    """
    State-of-the-art financial RAG hybrid retriever.
    Fuses dense semantic embeddings with BM25 lexical keyword search using Reciprocal Rank Fusion.
    """

    QUERY_EXPANSIONS = {
        "rsi": "relative strength index momentum oversold overbought divergence",
        "macd": "moving average convergence divergence signal line histogram crossover",
        "support": "support resistance pivot points swing low bounce demand zone",
        "breakout": "volatility breakout bollinger band expansion volume confirmation",
        "risk": "risk management stop-loss capital preservation position sizing drawdown",
        "regime": "market regime trend following mean reversion sideways high volatility",
    }

    @classmethod
    def rewrite_query(cls, raw_query: str) -> str:
        """Expand user or scenario queries with relevant financial terminology."""
        tokens = raw_query.lower().split()
        expanded_terms = []
        for token in tokens:
            if token in cls.QUERY_EXPANSIONS:
                expanded_terms.append(cls.QUERY_EXPANSIONS[token])
        if expanded_terms:
            return f"{raw_query} {' '.join(expanded_terms)}"
        return raw_query

    @classmethod
    async def hybrid_retrieve(
        cls,
        session: AsyncSession,
        query: str,
        top_k: int = 5,
        category: Optional[str] = None,
    ) -> List[RetrievedEvidence]:
        start_time = time.time()
        rewritten = cls.rewrite_query(query)

        # 1. Dense Vector Retrieval
        emb_prov = get_embedding_provider()
        q_vec = await emb_prov.embed_query(rewritten)
        dense_results = await VectorStore.search_vectors(
            session=session,
            query_vector=q_vec,
            top_k=top_k * 2,
            category=category,
            min_similarity=0.10,
        )

        # 2. Sparse Lexical BM25 Retrieval
        stmt = select(KnowledgeChunk)
        if category:
            stmt = stmt.where(KnowledgeChunk.knowledge_category == category)
        res = await session.execute(stmt)
        all_chunks = res.scalars().all()

        bm25_ranked: List[KnowledgeChunk] = []
        if all_chunks:
            tokenized_corpus = [chunk.content.lower().split() for chunk in all_chunks]
            bm25 = BM25Okapi(tokenized_corpus)
            tokenized_query = rewritten.lower().split()
            bm25_scores = bm25.get_scores(tokenized_query)
            scored_chunks = sorted(zip(bm25_scores, all_chunks), key=lambda x: x[0], reverse=True)
            bm25_ranked = [c for s, c in scored_chunks if s > 0][:top_k * 2]

        # 3. Reciprocal Rank Fusion (RRF)
        # RRF Score = 1 / (60 + rank_dense) + 1 / (60 + rank_bm25)
        k_const = 60
        rrf_scores: Dict[str, float] = {}
        chunk_map: Dict[str, Any] = {}

        for rank, item in enumerate(dense_results):
            cid = item.chunk_id
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (k_const + rank + 1))
            chunk_map[cid] = item

        for rank, chunk in enumerate(bm25_ranked):
            cid = chunk.id
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (k_const + rank + 1))
            if cid not in chunk_map:
                chunk_map[cid] = chunk

        # Sort by fused score
        sorted_cids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)

        evidences: List[RetrievedEvidence] = []
        for cid in sorted_cids[:top_k]:
            item = chunk_map[cid]
            if isinstance(item, VectorSearchResult):
                evidences.append(RetrievedEvidence(
                    chunk_id=item.chunk_id,
                    content=item.content,
                    score=rrf_scores[cid],
                    topic=item.topic,
                    section=item.section,
                    page_number=item.page_number,
                    category=item.category,
                    retrieval_method="HYBRID_RRF",
                ))
            else:
                evidences.append(RetrievedEvidence(
                    chunk_id=item.id,
                    content=item.content,
                    score=rrf_scores[cid],
                    topic=item.topic or "Knowledge Base",
                    section=item.section or "Section",
                    page_number=item.page_number,
                    category=item.knowledge_category,
                    retrieval_method="HYBRID_RRF",
                ))

        # Log retrieval for observability
        elapsed_ms = (time.time() - start_time) * 1000.0
        log_entry = RagRetrievalLog(
            query=query,
            rewritten_query=rewritten,
            retrieved_chunk_ids=[e.chunk_id for e in evidences],
            similarity_scores=[e.score for e in evidences],
            execution_time_ms=elapsed_ms,
        )
        session.add(log_entry)

        return evidences
