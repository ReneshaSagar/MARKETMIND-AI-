"""
Agentic RAG Knowledge Base Management Endpoints
"""

import hashlib
import shutil
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.core.database import get_db
from marketmind.core.logging import logger
from marketmind.models.knowledge import KnowledgeDocument, KnowledgeChunk, KnowledgeEmbedding
from marketmind.services.rag import (
    DocumentParser,
    SemanticChunker,
    get_embedding_provider,
    HybridRetriever,
)
from marketmind.schemas.knowledge import (
    DocumentUploadResponse,
    DocumentListItem,
    RAGSearchRequest,
    RAGSearchResponse,
)

router = APIRouter(prefix="/knowledge", tags=["Knowledge Base (RAG)"])


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    """Upload and ingest a financial document (PDF, DOCX, TXT, MD, CSV, JSON)."""
    settings.KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = settings.KNOWLEDGE_DIR / file.filename

    # Save uploaded file
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Compute hash for duplicate detection
    content_bytes = temp_path.read_bytes()
    file_hash = hashlib.sha256(content_bytes).hexdigest()

    # Check duplicate document
    stmt = select(KnowledgeDocument).where(KnowledgeDocument.file_hash == file_hash)
    res = await db.execute(stmt)
    existing = res.scalars().first()
    if existing:
        return DocumentUploadResponse(
            document_id=existing.id,
            document_name=existing.document_name,
            total_chunks=existing.total_chunks,
            file_type=existing.file_type,
            status="ALREADY_INDEXED",
            message="Document with identical SHA-256 hash already indexed.",
        )

    # 1. Parse Document Structure
    try:
        sections = DocumentParser.parse(temp_path)
    except Exception as e:
        temp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Failed to parse document: {str(e)}")

    # 2. Chunk Hierarchically
    chunker = SemanticChunker(chunk_size=settings.CHUNK_SIZE, chunk_overlap=settings.CHUNK_OVERLAP)
    chunks = chunker.chunk_sections(sections, document_name=file.filename)

    # 3. Create Document Record
    doc = KnowledgeDocument(
        document_name=file.filename,
        file_type=temp_path.suffix.replace(".", "").upper(),
        file_path=str(temp_path),
        file_hash=file_hash,
        total_chunks=len(chunks),
        ingestion_status="INDEXING",
    )
    db.add(doc)
    await db.flush()

    # 4. Generate Embeddings & Store Chunks
    emb_prov = get_embedding_provider()
    chunk_texts = [c.content for c in chunks]
    embeddings = await emb_prov.embed_texts(chunk_texts)

    for i, c in enumerate(chunks):
        k_chunk = KnowledgeChunk(
            document_id=doc.id,
            chunk_index=c.chunk_index,
            content=c.content,
            topic=c.topic,
            section=c.section,
            page_number=c.page_number,
            knowledge_category=c.knowledge_category,
            difficulty_level=c.difficulty_level,
            metadata_json=c.metadata,
        )
        db.add(k_chunk)
        await db.flush()

        k_emb = KnowledgeEmbedding(
            chunk_id=k_chunk.id,
            provider=emb_prov.provider_name,
            model_name=getattr(emb_prov, "model", "default"),
            dimension=emb_prov.dimension,
            vector_data=embeddings[i] if i < len(embeddings) else [0.0] * emb_prov.dimension,
        )
        db.add(k_emb)

    doc.ingestion_status = "INDEXED"
    await db.commit()

    return DocumentUploadResponse(
        document_id=doc.id,
        document_name=doc.document_name,
        total_chunks=len(chunks),
        file_type=doc.file_type,
        status="INDEXED",
        message=f"Successfully parsed, chunked, embedded and indexed {len(chunks)} knowledge chunks.",
    )


@router.get("/documents", response_model=List[DocumentListItem])
async def list_documents(db: AsyncSession = Depends(get_db)):
    """List all indexed knowledge documents."""
    stmt = select(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc())
    res = await db.execute(stmt)
    docs = res.scalars().all()
    return [
        DocumentListItem(
            id=d.id,
            document_name=d.document_name,
            document_version=d.document_version,
            file_type=d.file_type,
            total_chunks=d.total_chunks,
            ingestion_status=d.ingestion_status,
            created_at=d.created_at,
        )
        for d in docs
    ]


@router.delete("/documents/{document_id}")
async def delete_document(document_id: str, db: AsyncSession = Depends(get_db)):
    """Delete a document and its cascading chunks and embeddings."""
    stmt = select(KnowledgeDocument).where(KnowledgeDocument.id == document_id)
    res = await db.execute(stmt)
    doc = res.scalars().first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    await db.delete(doc)
    await db.commit()
    return {"status": "DELETED", "document_id": document_id}


@router.post("/search", response_model=RAGSearchResponse)
async def search_knowledge(request: RAGSearchRequest, db: AsyncSession = Depends(get_db)):
    """Execute hybrid dense + BM25 keyword search across financial knowledge chunks."""
    results = await HybridRetriever.hybrid_retrieve(
        session=db,
        query=request.query,
        top_k=request.top_k,
        category=request.category,
    )
    return RAGSearchResponse(
        query=request.query,
        results_count=len(results),
        results=[r.to_dict() for r in results],
    )


@router.get("/ingestion/status")
async def get_ingestion_status(db: AsyncSession = Depends(get_db)):
    """Check total knowledge documents and chunks in database."""
    d_stmt = select(KnowledgeDocument)
    d_res = await db.execute(d_stmt)
    docs = d_res.scalars().all()

    c_stmt = select(KnowledgeChunk)
    c_res = await db.execute(c_stmt)
    chunks = c_res.scalars().all()

    return {
        "total_documents": len(docs),
        "total_chunks": len(chunks),
        "embedding_provider": settings.EMBEDDING_PROVIDER.value,
        "embedding_dimension": settings.EMBEDDING_DIMENSION,
    }
