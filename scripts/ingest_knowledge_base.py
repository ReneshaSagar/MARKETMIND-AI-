"""
CLI Ingestion Script for MARKETMIND AI Knowledge Base
Ingests local financial notes, markdown files, PDFs, and text documents into pgvector/SQLite.
"""

import sys
import asyncio
import hashlib
from pathlib import Path

# Add src to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from sqlalchemy import select
from marketmind.core.config import settings
from marketmind.core.database import AsyncSessionLocal, init_db
from marketmind.core.logging import logger
from marketmind.models.knowledge import KnowledgeDocument, KnowledgeChunk, KnowledgeEmbedding
from marketmind.services.rag import (
    DocumentParser,
    SemanticChunker,
    get_embedding_provider,
)


async def ingest_file(file_path: Path):
    if not file_path.exists():
        print(f"File not found: {file_path}")
        return

    print(f"\n==================================================")
    print(f"Ingesting: {file_path.name} ({file_path.stat().st_size:,} bytes)")
    print(f"==================================================")

    # 1. Compute Hash
    content_bytes = file_path.read_bytes()
    file_hash = hashlib.sha256(content_bytes).hexdigest()

    async with AsyncSessionLocal() as session:
        # Check existing
        stmt = select(KnowledgeDocument).where(KnowledgeDocument.file_hash == file_hash)
        res = await session.execute(stmt)
        existing = res.scalars().first()
        if existing:
            print(f"Document '{file_path.name}' is already indexed with {existing.total_chunks} chunks.")
            return

        # 2. Parse
        print("Parsing structural sections...")
        sections = DocumentParser.parse(file_path)
        print(f"Extracted {len(sections)} sections.")

        # 3. Chunk
        print("Chunking hierarchically...")
        chunker = SemanticChunker(chunk_size=settings.CHUNK_SIZE, chunk_overlap=settings.CHUNK_OVERLAP)
        chunks = chunker.chunk_sections(sections, document_name=file_path.name)
        print(f"Generated {len(chunks)} contextual chunks.")

        # 4. Create Document Record
        doc = KnowledgeDocument(
            document_name=file_path.name,
            file_type=file_path.suffix.replace(".", "").upper(),
            file_path=str(file_path.resolve()),
            file_hash=file_hash,
            total_chunks=len(chunks),
            ingestion_status="INDEXING",
        )
        session.add(doc)
        await session.flush()

        # 5. Embed
        print(f"Generating embeddings using provider '{settings.EMBEDDING_PROVIDER.value}'...")
        emb_prov = get_embedding_provider()
        chunk_texts = [c.content for c in chunks]
        embeddings = await emb_prov.embed_texts(chunk_texts)

        # 6. Store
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
            session.add(k_chunk)
            await session.flush()

            k_emb = KnowledgeEmbedding(
                chunk_id=k_chunk.id,
                provider=emb_prov.provider_name,
                model_name=getattr(emb_prov, "model", "default"),
                dimension=emb_prov.dimension,
                vector_data=embeddings[i] if i < len(embeddings) else [0.0] * emb_prov.dimension,
            )
            session.add(k_emb)

        doc.ingestion_status = "INDEXED"
        await session.commit()
        print(f"SUCCESS: Indexed {len(chunks)} chunks into knowledge base.")


async def main():
    await init_db()
    # Ingest target workspace knowledge documents
    target_files = [
        BASE_DIR / "architecture.md",
        BASE_DIR / "stock_market_intelligence_knowledge_base.md",
        BASE_DIR / "ai_stock_market_trading_complete_notes.txt",
        BASE_DIR / "stock_market_agent_project.txt",
    ]

    for f in target_files:
        if f.exists():
            await ingest_file(f)


if __name__ == "__main__":
    asyncio.run(main())
