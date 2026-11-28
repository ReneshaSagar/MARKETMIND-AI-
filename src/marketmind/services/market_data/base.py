"""
Market Data Provider Abstract Base Class and Data Contracts
"""

from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class DataStatus(str, Enum):
    LIVE = "LIVE"
    DELAYED = "DELAYED"
    HISTORICAL = "HISTORICAL"
    SIMULATED = "SIMULATED"
    UNAVAILABLE = "UNAVAILABLE"


class MarketQuoteDTO(BaseModel):
    symbol: str
    exchange: str = "NSE"
    last_price: float
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: int
    change_pct: float
    data_status: DataStatus = DataStatus.LIVE
    provider: str
    quote_timestamp: datetime
    market_depth: Optional[Dict[str, Any]] = None


class MarketCandleDTO(BaseModel):
    symbol: str
    exchange: str = "NSE"
    timeframe: str  # 1m, 5m, 15m, 1h, 1d
    open: float
    high: float
    low: float
    close: float
    volume: int
    timestamp: datetime


class MarketIndexDTO(BaseModel):
    index_name: str
    exchange: str = "NSE"
    last_value: float
    change_pct: float
    advances: int = 0
    declines: int = 0
    data_status: DataStatus = DataStatus.LIVE
    timestamp: datetime


class MarketDataProvider(ABC):
    """Abstract interface for all financial market data providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass

    @property
    @abstractmethod
    def default_status(self) -> DataStatus:
        pass

    @abstractmethod
    async def is_configured(self) -> bool:
        """Check if necessary API credentials and network connections are valid."""
        pass

    @abstractmethod
    async def get_quote(self, symbol: str, exchange: str = "NSE") -> MarketQuoteDTO:
        """Fetch current quote for a symbol."""
        pass

    @abstractmethod
    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: str = "15m",
        limit: int = 100,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        exchange: str = "NSE",
    ) -> List[MarketCandleDTO]:
        """Fetch historical OHLCV bars."""
        pass

    @abstractmethod
    async def get_indices(self) -> List[MarketIndexDTO]:
        """Fetch key benchmark indices (e.g. NIFTY 50, NIFTY BANK)."""
        pass
