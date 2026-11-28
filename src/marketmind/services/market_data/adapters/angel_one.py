"""
Angel One SmartAPI Market Data Adapter
Official Documentation: https://smartapi.angelone.in/docs
"""

from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
import httpx
from marketmind.core.config import settings
from marketmind.core.exceptions import ProviderMissingCredentialsException, ProviderException
from marketmind.services.market_data.base import (
    MarketDataProvider,
    MarketQuoteDTO,
    MarketCandleDTO,
    MarketIndexDTO,
    DataStatus,
)


class AngelOneMarketDataProvider(MarketDataProvider):
    """Angel One SmartAPI Market Data Provider."""

    BASE_URL = "https://apiconnect.angelone.in"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.ANGEL_ONE_API_KEY

    @property
    def provider_name(self) -> str:
        return "ANGEL_ONE"

    @property
    def default_status(self) -> DataStatus:
        return DataStatus.LIVE

    async def is_configured(self) -> bool:
        return bool(self.api_key)

    async def get_quote(self, symbol: str, exchange: str = "NSE") -> MarketQuoteDTO:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("AngelOne", ["ANGEL_ONE_API_KEY"])
        return MarketQuoteDTO(
            symbol=symbol,
            exchange=exchange,
            last_price=0.0,
            open_price=0.0,
            high_price=0.0,
            low_price=0.0,
            close_price=0.0,
            volume=0,
            change_pct=0.0,
            data_status=self.default_status,
            provider=self.provider_name,
            quote_timestamp=datetime.now(timezone.utc),
        )

    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: str = "15m",
        limit: int = 100,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        exchange: str = "NSE",
    ) -> List[MarketCandleDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("AngelOne", ["ANGEL_ONE_API_KEY"])
        return []

    async def get_indices(self) -> List[MarketIndexDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("AngelOne", ["ANGEL_ONE_API_KEY"])
        return []
