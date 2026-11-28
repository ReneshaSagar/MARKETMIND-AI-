"""
DhanHQ v2 Market Data Adapter
Official Documentation: https://dhanhq.co/docs/v2/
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


class DhanMarketDataProvider(MarketDataProvider):
    """DhanHQ API v2 Market Data Provider."""

    BASE_URL = "https://api.dhan.co/v2"

    def __init__(self, client_id: Optional[str] = None, access_token: Optional[str] = None):
        self.client_id = client_id or settings.DHAN_CLIENT_ID
        self.access_token = access_token or settings.DHAN_ACCESS_TOKEN

    @property
    def provider_name(self) -> str:
        return "DHAN"

    @property
    def default_status(self) -> DataStatus:
        return DataStatus.LIVE

    async def is_configured(self) -> bool:
        return bool(self.client_id and self.access_token)

    def _get_headers(self) -> Dict[str, str]:
        if not self.client_id or not self.access_token:
            raise ProviderMissingCredentialsException("Dhan", ["DHAN_CLIENT_ID", "DHAN_ACCESS_TOKEN"])
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "client-id": self.client_id,
            "access-token": self.access_token,
        }

    async def get_quote(self, symbol: str, exchange: str = "NSE") -> MarketQuoteDTO:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Dhan", ["DHAN_CLIENT_ID", "DHAN_ACCESS_TOKEN"])

        url = f"{self.BASE_URL}/marketfeed/quote"
        payload = {"securityId": symbol, "exchangeSegment": f"{exchange}_EQ"}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.post(url, json=payload, headers=self._get_headers())
                if response.status_code != 200:
                    raise ProviderException("Dhan", f"HTTP {response.status_code}: {response.text}", response.status_code)

                data = response.json().get("data", {})
                ohlc = data.get("ohlc", {})
                return MarketQuoteDTO(
                    symbol=symbol,
                    exchange=exchange,
                    last_price=float(data.get("last_price", 0.0)),
                    open_price=float(ohlc.get("open", 0.0)),
                    high_price=float(ohlc.get("high", 0.0)),
                    low_price=float(ohlc.get("low", 0.0)),
                    close_price=float(ohlc.get("close", 0.0)),
                    volume=int(data.get("volume", 0)),
                    change_pct=float(data.get("net_change", 0.0)),
                    data_status=self.default_status,
                    provider=self.provider_name,
                    quote_timestamp=datetime.now(timezone.utc),
                    market_depth=data.get("depth"),
                )
            except httpx.RequestError as e:
                raise ProviderException("Dhan", f"Network request error: {str(e)}")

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
            raise ProviderMissingCredentialsException("Dhan", ["DHAN_CLIENT_ID", "DHAN_ACCESS_TOKEN"])
        return []

    async def get_indices(self) -> List[MarketIndexDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Dhan", ["DHAN_CLIENT_ID", "DHAN_ACCESS_TOKEN"])
        return []
