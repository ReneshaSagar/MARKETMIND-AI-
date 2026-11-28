"""
News Intelligence Schemas
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel


class NewsArticleResponse(BaseModel):
    headline: str
    summary: Optional[str] = None
    publisher: str
    url: str
    published_at: datetime
    category: str
    entities: List[str] = []
    symbols: List[str] = []
    sentiment_score: float = 0.0
    sentiment_label: str = "NEUTRAL"
    severity: str = "MEDIUM"
    source_provider: str


class NewsImpactResponse(BaseModel):
    headline: str
    publisher: str
    url: str
    published_at: str
    event_category: str
    severity: str
    time_horizon: str
    affected_symbols: List[str]
    affected_sectors: List[str]
    positive_implications: List[str]
    negative_implications: List[str]
    priced_in_assessment: str
