"""
Agentic RAG Knowledge Base Schemas
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel


class DocumentUploadResponse(BaseModel):
    document_id: str
    document_name: str
    total_chunks: int
    file_type: str
    status: str
    message: str


class DocumentListItem(BaseModel):
    id: str
    document_name: str
    document_version: str
    file_type: str
    total_chunks: int
    ingestion_status: str
    created_at: datetime


class RAGSearchRequest(BaseModel):
    query: str
    top_k: int = 5
    category: Optional[str] = None


class RAGSearchResponse(BaseModel):
    query: str
    results_count: int
    results: List[Dict[str, Any]]
