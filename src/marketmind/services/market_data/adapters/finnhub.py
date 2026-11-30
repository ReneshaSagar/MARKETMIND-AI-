"""
Finnhub Institutional Market Data Adapter
Official Documentation: https://finnhub.io/docs/api
"""

from datetime import datetime, timezone, timedelta
import time
from typing import Optional, List, Dict, Any
import httpx
from marketmind.core.config import settings
from marketmind.core.exceptions import ProviderMissingCredentialsException, ProviderException
from marketmind.core.logging import logger
from marketmind.services.market_data.base import (
    MarketDataProvider,
    MarketQuoteDTO,
    MarketCandleDTO,
    MarketIndexDTO,
    DataStatus,
)


class FinnhubMarketDataProvider(MarketDataProvider):
    """Finnhub Global Institutional Market Data Provider."""

    BASE_URL = "https://finnhub.io/api/v1"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.FINNHUB_API_KEY

    @property
    def provider_name(self) -> str:
        return "FINNHUB"

    @property
    def default_status(self) -> DataStatus:
        return DataStatus.LIVE

    async def is_configured(self) -> bool:
        return bool(self.api_key)

    def _normalize_symbol(self, symbol: str) -> str:
        sym = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        # US ADRs or global stock symbols map directly
        return sym

    async def get_quote(self, symbol: str, exchange: str = "US") -> MarketQuoteDTO:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Finnhub", ["FINNHUB_API_KEY"])

        clean_symbol = self._normalize_symbol(symbol)
        url = f"{self.BASE_URL}/quote"
        params = {"symbol": clean_symbol, "token": self.api_key}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code != 200:
                    raise ProviderException("Finnhub", f"HTTP {response.status_code}: {response.text}", response.status_code)

                data = response.json()
                curr_price = float(data.get("c", 0.0))
                if curr_price == 0.0:
                    # In case Finnhub doesn't have local Indian ticker without exchange suffix
                    raise ProviderException("Finnhub", f"No quote returned for {clean_symbol}")

                open_p = float(data.get("o", curr_price))
                high_p = float(data.get("h", curr_price))
                low_p = float(data.get("l", curr_price))
                close_p = float(data.get("pc", curr_price))
                change_pct = float(data.get("dp", 0.0))

                return MarketQuoteDTO(
                    symbol=clean_symbol,
                    exchange=exchange,
                    last_price=curr_price,
                    open_price=open_p,
                    high_price=high_p,
                    low_price=low_p,
                    close_price=close_p,
                    volume=100000,
                    change_pct=change_pct,
                    data_status=self.default_status,
                    provider=self.provider_name,
                    quote_timestamp=datetime.now(timezone.utc),
                    market_depth=None,
                )
            except httpx.RequestError as e:
                raise ProviderException("Finnhub", f"Network error: {str(e)}")

    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: str = "15m",
        limit: int = 100,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        exchange: str = "US",
    ) -> List[MarketCandleDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Finnhub", ["FINNHUB_API_KEY"])

        clean_symbol = self._normalize_symbol(symbol)
        res_map = {"1m": "1", "5m": "5", "15m": "15", "1h": "60", "1d": "D"}
        resolution = res_map.get(timeframe, "15")

        now_ts = int(time.time())
        from_ts = now_ts - (limit * (86400 if resolution == "D" else 900))

        url = f"{self.BASE_URL}/stock/candle"
        params = {
            "symbol": clean_symbol,
            "resolution": resolution,
            "from": from_ts,
            "to": now_ts,
            "token": self.api_key,
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code != 200:
                    raise ProviderException("Finnhub", f"HTTP {response.status_code}", response.status_code)

                data = response.json()
                if data.get("s") != "ok":
                    return []

                candles: List[MarketCandleDTO] = []
                closes = data.get("c", [])
                highs = data.get("h", [])
                lows = data.get("l", [])
                opens = data.get("o", [])
                volumes = data.get("v", [])
                timestamps = data.get("t", [])

                for i in range(len(closes)):
                    candles.append(MarketCandleDTO(
                        symbol=clean_symbol,
                        exchange=exchange,
                        timeframe=timeframe,
                        open=float(opens[i]),
                        high=float(highs[i]),
                        low=float(lows[i]),
                        close=float(closes[i]),
                        volume=int(volumes[i]),
                        timestamp=datetime.fromtimestamp(timestamps[i], tz=timezone.utc),
                    ))
                return candles[-limit:]
            except httpx.RequestError as e:
                logger.warning(f"Finnhub candle query failed: {e}")
                return []

    async def get_indices(self) -> List[MarketIndexDTO]:
        return []
