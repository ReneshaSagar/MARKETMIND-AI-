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


class MarketDataProviderRegistry:
    """Central registry and intelligent router for market data feeds."""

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
        clean_sym = symbol.strip().upper()
        # Direct US tickers to Finnhub if configured
        if clean_sym in {"AAPL", "MSFT", "NVDA", "TSLA", "GOOGL", "AMZN", "META", "SPY", "QQQ"} or exchange in {"US", "NASDAQ", "NYSE"}:
            finnhub = self.get_provider("FINNHUB")
            if finnhub and await finnhub.is_configured():
                try:
                    return await finnhub.get_quote(clean_sym, exchange="NASDAQ" if clean_sym in {"AAPL", "MSFT", "NVDA", "TSLA"} else exchange)
                except Exception as e:
                    logger.warning(f"Finnhub quote for {clean_sym} failed: {e}. Falling back.")

        provider = await self.get_active_provider()
        try:
            return await provider.get_quote(symbol, exchange)
        except Exception as e:
            logger.warning(f"Provider {provider.provider_name} failed: {e}. Falling back to simulation.")
            self._circuit_breakers[provider.provider_name] = self._circuit_breakers.get(provider.provider_name, 0) + 1
            sim = self._providers["SIMULATION"]
            quote = await sim.get_quote(symbol, exchange)
            return quote

    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: str = "15m",
        limit: int = 100,
        exchange: str = "NSE",
    ) -> List[MarketCandleDTO]:
        clean_sym = symbol.strip().upper()
        if clean_sym in {"AAPL", "MSFT", "NVDA", "TSLA", "GOOGL", "AMZN", "META", "SPY", "QQQ"} or exchange in {"US", "NASDAQ", "NYSE"}:
            finnhub = self.get_provider("FINNHUB")
            if finnhub and await finnhub.is_configured():
                try:
                    candles = await finnhub.get_historical_candles(clean_sym, timeframe, limit=limit, exchange="NASDAQ" if clean_sym in {"AAPL", "MSFT", "NVDA", "TSLA"} else exchange)
                    if candles:
                        return candles
                except Exception as e:
                    logger.warning(f"Finnhub candle query failed: {e}. Falling back.")

        provider = await self.get_active_provider()
        try:
            candles = await provider.get_historical_candles(symbol, timeframe, limit=limit, exchange=exchange)
            if candles:
                return candles
        except Exception as e:
            logger.warning(f"Error fetching candles from {provider.provider_name}: {e}. Using simulation.")

        sim = self._providers["SIMULATION"]
        return await sim.get_historical_candles(symbol, timeframe, limit=limit, exchange=exchange)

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
