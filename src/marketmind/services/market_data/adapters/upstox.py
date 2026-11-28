"""
Upstox v2 Market Data Adapter
Official Documentation: https://upstox.com/developer/api-documentation/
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


class UpstoxMarketDataProvider(MarketDataProvider):
    """Upstox API v2 Market Data Provider."""

    BASE_URL = "https://api.upstox.com/v2"

    def __init__(self, api_key: Optional[str] = None, access_token: Optional[str] = None):
        self.api_key = api_key or settings.UPSTOX_API_KEY
        self.access_token = access_token or settings.UPSTOX_API_SECRET

    @property
    def provider_name(self) -> str:
        return "UPSTOX"

    @property
    def default_status(self) -> DataStatus:
        return DataStatus.LIVE

    async def is_configured(self) -> bool:
        return bool(self.api_key and self.access_token)

    def _get_headers(self) -> Dict[str, str]:
        if not self.access_token:
            raise ProviderMissingCredentialsException("Upstox", ["UPSTOX_API_KEY", "UPSTOX_API_SECRET"])
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.access_token}",
        }

    async def get_quote(self, symbol: str, exchange: str = "NSE") -> MarketQuoteDTO:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Upstox", ["UPSTOX_API_KEY", "UPSTOX_API_SECRET"])

        instrument_key = f"{exchange}_EQ|{symbol}"
        url = f"{self.BASE_URL}/market-quote/quotes?instrument_key={instrument_key}"

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, headers=self._get_headers())
                if response.status_code != 200:
                    raise ProviderException("Upstox", f"HTTP {response.status_code}: {response.text}", response.status_code)

                data = response.json().get("data", {}).get(instrument_key.replace("|", ":"), {})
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
                raise ProviderException("Upstox", f"Network request error: {str(e)}")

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
            raise ProviderMissingCredentialsException("Upstox", ["UPSTOX_API_KEY", "UPSTOX_API_SECRET"])
        return []

    async def get_indices(self) -> List[MarketIndexDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Upstox", ["UPSTOX_API_KEY", "UPSTOX_API_SECRET"])
        return []
