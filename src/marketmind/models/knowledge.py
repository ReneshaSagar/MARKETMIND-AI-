"""
Knowledge Base Models for Agentic RAG: Documents, Chunks, Embeddings, Retrieval Logs
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Integer, DateTime, JSON, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid, utc_now


class KnowledgeDocument(Base, TimestampMixin):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    document_version: Mapped[str] = mapped_column(String(50), default="1.0")
    file_type: Mapped[str] = mapped_column(String(20), nullable=False)  # PDF, DOCX, TXT, MD, CSV, JSON
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)  # SHA-256 for deduplication
    total_chunks: Mapped[int] = mapped_column(default=0)
    ingestion_status: Mapped[str] = mapped_column(String(50), default="PENDING")  # PENDING, INDEXED, FAILED
    error_message: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    chunks: Mapped[List["KnowledgeChunk"]] = relationship(
        "KnowledgeChunk", back_populates="document", cascade="all, delete-orphan"
    )


class KnowledgeChunk(Base, TimestampMixin):
    __tablename__ = "knowledge_chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    document_id: Mapped[str] = mapped_column(String(36), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Hierarchical Metadata
    topic: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    subtopic: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    section: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    knowledge_category: Mapped[str] = mapped_column(String(50), default="GENERAL_TRADING")
    difficulty_level: Mapped[str] = mapped_column(String(30), default="INTERMEDIATE")
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    document: Mapped["KnowledgeDocument"] = relationship("KnowledgeDocument", back_populates="chunks")
    embeddings: Mapped[List["KnowledgeEmbedding"]] = relationship(
        "KnowledgeEmbedding", back_populates="chunk", cascade="all, delete-orphan"
    )


class KnowledgeEmbedding(Base, TimestampMixin):
    __tablename__ = "knowledge_embeddings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    chunk_id: Mapped[str] = mapped_column(String(36), ForeignKey("knowledge_chunks.id", ondelete="CASCADE"), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), default="DETERMINISTIC")
    model_name: Mapped[str] = mapped_column(String(100), default="text-embedding-004")
    dimension: Mapped[int] = mapped_column(default=768)
    vector_data: Mapped[list] = mapped_column(JSON, nullable=False)  # Stored as float list (or pgvector column)

    chunk: Mapped["KnowledgeChunk"] = relationship("KnowledgeChunk", back_populates="embeddings")


class RagRetrievalLog(Base, TimestampMixin):
    __tablename__ = "rag_retrieval_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    query: Mapped[str] = mapped_column(String(1000), nullable=False)
    rewritten_query: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    retrieved_chunk_ids: Mapped[list] = mapped_column(JSON, default=list)
    similarity_scores: Mapped[list] = mapped_column(JSON, default=list)
    execution_time_ms: Mapped[float] = mapped_column(default=0.0)
