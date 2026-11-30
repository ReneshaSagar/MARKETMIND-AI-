"""
Zerodha Kite Connect v3 Market Data Adapter
Official Documentation: https://kite.trade/docs/connect/v3/
"""

from datetime import datetime, timezone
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


class ZerodhaMarketDataProvider(MarketDataProvider):
    """Zerodha Kite Connect v3 Market Data Provider."""

    BASE_URL = "https://api.kite.trade"

    def __init__(self, api_key: Optional[str] = None, access_token: Optional[str] = None):
        self.api_key = api_key or settings.ZERODHA_API_KEY
        self.access_token = access_token or getattr(settings, "ZERODHA_ACCESS_TOKEN", None) or settings.ZERODHA_API_SECRET

    @property
    def provider_name(self) -> str:
        return "ZERODHA"

    @property
    def default_status(self) -> DataStatus:
        return DataStatus.LIVE

    def _get_active_token(self) -> Optional[str]:
        from marketmind.services.trading.adapters.zerodha_broker import ZerodhaBrokerAdapter
        return self.access_token or ZerodhaBrokerAdapter._shared_access_token or settings.ZERODHA_API_SECRET

    async def is_configured(self) -> bool:
        return bool(self.api_key and self._get_active_token())

    def _get_headers(self) -> Dict[str, str]:
        token = self._get_active_token()
        if not self.api_key or not token:
            raise ProviderMissingCredentialsException("Zerodha", ["ZERODHA_API_KEY", "ZERODHA_API_SECRET"])
        return {
            "X-Kite-Version": "3",
            "Authorization": f"token {self.api_key}:{token}",
        }

    async def get_quote(self, symbol: str, exchange: str = "NSE") -> MarketQuoteDTO:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Zerodha", ["ZERODHA_API_KEY", "ZERODHA_API_SECRET"])

        kite_symbol = f"{exchange}:{symbol}"
        url = f"{self.BASE_URL}/quote?i={kite_symbol}"

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, headers=self._get_headers())
                if response.status_code != 200:
                    raise ProviderException("Zerodha", f"HTTP {response.status_code}: {response.text}", response.status_code)

                data = response.json().get("data", {}).get(kite_symbol, {})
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
                raise ProviderException("Zerodha", f"Network request error: {str(e)}")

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
            raise ProviderMissingCredentialsException("Zerodha", ["ZERODHA_API_KEY", "ZERODHA_API_SECRET"])

        # Mapping timeframes to Kite intervals (minute, 5minute, 15minute, 60minute, day)
        interval_map = {"1m": "minute", "5m": "5minute", "15m": "15minute", "1h": "60minute", "1d": "day"}
        interval = interval_map.get(timeframe, "15minute")

        # In production Kite requires numeric instrument_token.
        # Fallback query or instrument mapping:
        logger.info(f"Querying Zerodha historical data for {symbol} interval={interval}")
        return []

    async def get_indices(self) -> List[MarketIndexDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Zerodha", ["ZERODHA_API_KEY", "ZERODHA_API_SECRET"])
        return []
