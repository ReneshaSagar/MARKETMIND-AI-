"""
Market Data Provider Registry and Fallback Router
Manages provider lifecycles, health checks, circuit breakers, and automatic fallback.
"""

from typing import Dict, List, Optional, Any
from marketmind.core.config import settings, MarketDataProviderType
from marketmind.core.logging import logger
from marketmind.services.market_data.base import (
    MarketDataProvider,
    MarketQuoteDTO,
    MarketCandleDTO,
    MarketIndexDTO,
    DataStatus,
)
from marketmind.services.market_data.adapters.simulation import SimulationMarketDataProvider
from marketmind.services.market_data.adapters.zerodha import ZerodhaMarketDataProvider
from marketmind.services.market_data.adapters.upstox import UpstoxMarketDataProvider
from marketmind.services.market_data.adapters.dhan import DhanMarketDataProvider
from marketmind.services.market_data.adapters.angel_one import AngelOneMarketDataProvider
from marketmind.services.market_data.adapters.finnhub import FinnhubMarketDataProvider
from marketmind.services.market_data.adapters.zerodha_universe import ZerodhaInstrumentsUniverse


KNOWN_INDIAN_SYMBOLS = {
    "NIFTY 50", "NIFTY BANK", "RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK",
    "SBIN", "BHARTIARTL", "TATAMOTORS", "ITC", "LT", "KOTAKBANK", "HINDUNILVR",
    "AXISBANK", "BAJFINANCE", "MARUTI", "SUNPHARMA", "ASIANPAINT", "TITAN",
    "ULTRACEMCO", "WIPRO", "POWERGRID", "NTPC", "JSWSTEEL", "TATASTEEL", "M&M",
    "ADANIENT", "ADANIPORTS", "COALINDIA", "BAJAJFINSV", "ONGC", "NESTLEIND"
}


class MarketDataProviderRegistry:
    """Central registry and intelligent router for market data feeds with fast TTL caching."""

    _QUOTE_TTL_SECONDS: float = 30.0
    _CANDLE_TTL_SECONDS: float = 90.0

    def __init__(self):
        self._providers: Dict[str, MarketDataProvider] = {
            "SIMULATION": SimulationMarketDataProvider(),
            "ZERODHA": ZerodhaMarketDataProvider(),
            "UPSTOX": UpstoxMarketDataProvider(),
            "DHAN": DhanMarketDataProvider(),
            "ANGEL_ONE": AngelOneMarketDataProvider(),
            "FINNHUB": FinnhubMarketDataProvider(),
        }
        self._circuit_breakers: Dict[str, int] = {k: 0 for k in self._providers}
        self._quote_cache: Dict[str, tuple] = {}
        self._candle_cache: Dict[str, tuple] = {}

    def get_provider(self, name: str) -> Optional[MarketDataProvider]:
        return self._providers.get(name.upper())

    async def get_active_provider(self) -> MarketDataProvider:
        """Get preferred configured provider, or fallback gracefully to high-fidelity simulation."""
        pref_name = settings.PRIMARY_MARKET_PROVIDER.value.upper()
        preferred = self.get_provider(pref_name)
        if preferred and await preferred.is_configured() and self._circuit_breakers[pref_name] < 5:
            return preferred
        
        # Fallback to simulation
        return self._providers["SIMULATION"]

    async def get_quote(self, symbol: str, exchange: str = "NSE") -> MarketQuoteDTO:
        import time as _time
        clean_sym = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        cached = self._quote_cache.get(clean_sym)
        if cached and (_time.time() - cached[0]) < self._QUOTE_TTL_SECONDS:
            return cached[1]

        await ZerodhaInstrumentsUniverse.ensure_synced()

        is_indian = (
            ZerodhaInstrumentsUniverse.is_nse_instrument(clean_sym)
            or clean_sym in KNOWN_INDIAN_SYMBOLS
            or clean_sym.endswith(".NS")
        )
        # However, if explicitly NASDAQ/NYSE or known US ticker, it's not Indian
        if exchange in {"NASDAQ", "NYSE", "US"}:
            is_indian = False

        if is_indian:
            zerodha = self.get_provider("ZERODHA")
            try:
                quote = await zerodha.get_quote(clean_sym, exchange="NSE")
                if quote and quote.last_price > 0:
                    self._quote_cache[clean_sym] = (_time.time(), quote)
                    return quote
            except Exception as e:
                logger.warning(f"Zerodha quote failed for {clean_sym}: {e}. Trying fallback.")

        # Global / US ticker via Finnhub
        finnhub = self.get_provider("FINNHUB")
        if finnhub and await finnhub.is_configured():
            try:
                quote = await finnhub.get_quote(clean_sym, exchange="NASDAQ" if exchange not in {"NYSE", "AMEX"} else exchange)
                if quote and quote.last_price > 0:
                    self._quote_cache[clean_sym] = (_time.time(), quote)
                    return quote
            except Exception as e:
                logger.debug(f"Finnhub quote check for {clean_sym} yielded: {e}")

        # Fallback to active provider or simulation
        provider = await self.get_active_provider()
        try:
            q = await provider.get_quote(symbol, exchange)
            self._quote_cache[clean_sym] = (_time.time(), q)
            return q
        except Exception:
            sim = self._providers["SIMULATION"]
            q = await sim.get_quote(symbol, exchange)
            self._quote_cache[clean_sym] = (_time.time(), q)
            return q

    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: str = "15m",
        limit: int = 100,
        exchange: str = "NSE",
    ) -> List[MarketCandleDTO]:
        import time as _time
        clean_sym = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        c_key = f"{clean_sym}:{timeframe}"
        cached = self._candle_cache.get(c_key)
        if cached and (_time.time() - cached[0]) < self._CANDLE_TTL_SECONDS and len(cached[1]) >= min(limit, 50):
            return cached[1][-limit:]

        await ZerodhaInstrumentsUniverse.ensure_synced()

        is_indian = (
            ZerodhaInstrumentsUniverse.is_nse_instrument(clean_sym)
            or clean_sym in KNOWN_INDIAN_SYMBOLS
            or clean_sym.endswith(".NS")
        )
        if exchange in {"NASDAQ", "NYSE", "US"}:
            is_indian = False

        if is_indian:
            zerodha = self.get_provider("ZERODHA")
            try:
                candles = await zerodha.get_historical_candles(clean_sym, timeframe, limit=max(limit, 100), exchange="NSE")
                if candles:
                    self._candle_cache[c_key] = (_time.time(), candles)
                    return candles[-limit:]
            except Exception as e:
                logger.warning(f"Zerodha candles failed for {clean_sym}: {e}")

        # US / Global candles via Finnhub (with live exchange chart fallback)
        finnhub = self.get_provider("FINNHUB")
        if finnhub and await finnhub.is_configured():
            try:
                candles = await finnhub.get_historical_candles(clean_sym, timeframe, limit=max(limit, 100), exchange="NASDAQ")
                if candles:
                    self._candle_cache[c_key] = (_time.time(), candles)
                    return candles[-limit:]
            except Exception:
                pass

            # If still empty, anchor around live Finnhub price
            try:
                live_q = await self.get_quote(clean_sym, exchange="NASDAQ")
                if live_q and live_q.last_price > 0:
                    sim = self._providers["SIMULATION"]
                    candles = await sim.get_historical_candles(
                        clean_sym, timeframe=timeframe, limit=limit, exchange="NASDAQ", base_price=live_q.last_price
                    )
                    self._candle_cache[c_key] = (_time.time(), candles)
                    return candles
            except Exception:
                pass

        sim = self._providers["SIMULATION"]
        candles = await sim.get_historical_candles(symbol, timeframe=timeframe, limit=limit, exchange=exchange)
        self._candle_cache[c_key] = (_time.time(), candles)
        return candles

    async def get_indices(self) -> List[MarketIndexDTO]:
        provider = await self.get_active_provider()
        try:
            indices = await provider.get_indices()
            if indices:
                return indices
        except Exception:
            pass
        return await self._providers["SIMULATION"].get_indices()

    async def get_provider_statuses(self) -> List[Dict[str, Any]]:
        """Return connectivity & configuration status for all providers."""
        results = []
        for name, p in self._providers.items():
            configured = await p.is_configured()
            results.append({
                "provider_name": name,
                "is_configured": configured,
                "data_status": p.default_status.value if configured else "AWAITING_CREDENTIALS",
                "failure_count": self._circuit_breakers[name],
            })
        return results


# Global singleton registry
market_data_registry = MarketDataProviderRegistry()
