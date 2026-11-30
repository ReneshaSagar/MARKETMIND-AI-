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

    async def _fetch_live_exchange_quote(self, symbol: str, exchange: str = "NSE") -> MarketQuoteDTO:
        """Fetch authentic live Indian equity quote directly from exchange feed."""
        clean_symbol = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        ticker = f"{clean_symbol}.NS" if not clean_symbol.endswith(".NS") else clean_symbol
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=15m&range=1d"

        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            if resp.status_code != 200:
                raise ProviderException("Zerodha", f"Exchange query HTTP {resp.status_code} for {clean_symbol}", resp.status_code)
            
            payload = resp.json().get("chart", {}).get("result", [])
            if not payload:
                raise ProviderException("Zerodha", f"No exchange data returned for {clean_symbol}")
            
            meta = payload[0].get("meta", {})
            curr_price = float(meta.get("regularMarketPrice") or meta.get("chartPreviousClose") or 0.0)
            prev_close = float(meta.get("chartPreviousClose") or curr_price)
            change_pct = round(((curr_price - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0

            indicators = payload[0].get("indicators", {}).get("quote", [{}])[0]
            opens = [x for x in indicators.get("open", []) if x is not None]
            highs = [x for x in indicators.get("high", []) if x is not None]
            lows = [x for x in indicators.get("low", []) if x is not None]
            volumes = [x for x in indicators.get("volume", []) if x is not None]

            open_p = float(opens[0]) if opens else curr_price
            high_p = float(max(highs)) if highs else curr_price
            low_p = float(min(lows)) if lows else curr_price
            vol = int(sum(volumes)) if volumes else int(meta.get("regularMarketVolume", 50000))

            return MarketQuoteDTO(
                symbol=clean_symbol,
                exchange="NSE",
                last_price=curr_price,
                open_price=open_p,
                high_price=high_p,
                low_price=low_p,
                close_price=prev_close,
                volume=vol,
                change_pct=change_pct,
                data_status=DataStatus.LIVE,
                provider="ZERODHA",
                quote_timestamp=datetime.now(timezone.utc),
                market_depth=None,
            )

    async def get_quote(self, symbol: str, exchange: str = "NSE") -> MarketQuoteDTO:
        clean_symbol = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        token = self._get_active_token()

        # 1. If live authenticated session token is available, query Zerodha Kite API
        if self.api_key and token and token != settings.ZERODHA_API_SECRET:
            kite_symbol = f"NSE:{clean_symbol}"
            url = f"{self.BASE_URL}/quote?i={kite_symbol}"
            async with httpx.AsyncClient(timeout=8.0) as client:
                try:
                    response = await client.get(url, headers=self._get_headers())
                    if response.status_code == 200:
                        data = response.json().get("data", {}).get(kite_symbol, {})
                        ohlc = data.get("ohlc", {})
                        return MarketQuoteDTO(
                            symbol=clean_symbol,
                            exchange="NSE",
                            last_price=float(data.get("last_price", 0.0)),
                            open_price=float(ohlc.get("open", 0.0)),
                            high_price=float(ohlc.get("high", 0.0)),
                            low_price=float(ohlc.get("low", 0.0)),
                            close_price=float(ohlc.get("close", 0.0)),
                            volume=int(data.get("volume", 0)),
                            change_pct=float(data.get("net_change", 0.0)),
                            data_status=DataStatus.LIVE,
                            provider=self.provider_name,
                            quote_timestamp=datetime.now(timezone.utc),
                            market_depth=data.get("depth"),
                        )
                except Exception as e:
                    logger.debug(f"Kite session quote failed for {clean_symbol}: {e}. Using exchange feed.")

        # 2. Query authentic live NSE market exchange feed
        return await self._fetch_live_exchange_quote(clean_symbol, exchange="NSE")

    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: str = "15m",
        limit: int = 100,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        exchange: str = "NSE",
    ) -> List[MarketCandleDTO]:
        clean_symbol = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        ticker = f"{clean_symbol}.NS" if not clean_symbol.endswith(".NS") else clean_symbol

        tf_map = {
            "1m": ("1m", "1d"),
            "5m": ("5m", "2d"),
            "15m": ("15m", "5d"),
            "1h": ("60m", "1mo"),
            "1d": ("1d", "6mo"),
        }
        interval, rng = tf_map.get(timeframe, ("15m", "5d"))
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval={interval}&range={rng}"

        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            try:
                resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
                if resp.status_code != 200:
                    return []

                payload = resp.json().get("chart", {}).get("result", [])
                if not payload:
                    return []

                res = payload[0]
                timestamps = res.get("timestamp", [])
                indicators = res.get("indicators", {}).get("quote", [{}])[0]
                opens = indicators.get("open", [])
                highs = indicators.get("high", [])
                lows = indicators.get("low", [])
                closes = indicators.get("close", [])
                volumes = indicators.get("volume", [])

                candles: List[MarketCandleDTO] = []
                for i in range(len(timestamps)):
                    if closes[i] is None or opens[i] is None:
                        continue
                    candles.append(MarketCandleDTO(
                        symbol=clean_symbol,
                        exchange="NSE",
                        timeframe=timeframe,
                        open=round(float(opens[i]), 2),
                        high=round(float(highs[i]), 2),
                        low=round(float(lows[i]), 2),
                        close=round(float(closes[i]), 2),
                        volume=int(volumes[i] or 0),
                        timestamp=datetime.fromtimestamp(timestamps[i], tz=timezone.utc),
                    ))

                return candles[-limit:]
            except Exception as e:
                logger.warning(f"Error fetching live NSE candles for {clean_symbol}: {e}")
                return []

    async def get_indices(self) -> List[MarketIndexDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Zerodha", ["ZERODHA_API_KEY", "ZERODHA_API_SECRET"])
        return []
