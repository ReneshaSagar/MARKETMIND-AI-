"""
News Provider Base Interface and Data Models
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class NewsArticleDTO(BaseModel):
    headline: str
    summary: Optional[str] = None
    publisher: str
    url: str
    published_at: datetime
    category: str = "GENERAL"  # MACRO, EARNINGS, REGULATORY, SECTOR, COMPANY
    entities: List[str] = Field(default_factory=list)  # e.g. ["RELIANCE", "RBI", "CRUDE_OIL"]
    symbols: List[str] = Field(default_factory=list)  # Matched NSE/BSE symbols
    sentiment_score: float = 0.0  # -1.0 to +1.0
    sentiment_label: str = "NEUTRAL"  # BULLISH, BEARISH, NEUTRAL
    severity: str = "MEDIUM"  # LOW, MEDIUM, HIGH, CRITICAL
    source_provider: str


class NewsProvider(ABC):
    """Abstract interface for all financial news providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass

    @abstractmethod
    async def is_configured(self) -> bool:
        pass

    @abstractmethod
    async def fetch_latest_news(self, category: Optional[str] = None, limit: int = 20) -> List[NewsArticleDTO]:
        pass

    @abstractmethod
    async def fetch_symbol_news(self, symbol: str, limit: int = 10) -> List[NewsArticleDTO]:
        pass
