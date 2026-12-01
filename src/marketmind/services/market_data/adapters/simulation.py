"""
High-Fidelity Simulated Market Data Provider
Provides deterministic, realistic Indian market quotes and historical OHLCV data.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any
import numpy as np
from marketmind.services.market_data.base import (
    MarketDataProvider,
    MarketQuoteDTO,
    MarketCandleDTO,
    MarketIndexDTO,
    DataStatus,
)
from marketmind.services.market_data.normalizer import DataNormalizer

# Realistic baseline prices for major Indian market symbols
INDIAN_EQUITY_BASELINES = {
    "NIFTY 50": {"price": 24250.0, "tick": 0.05, "sector": "INDEX"},
    "NIFTY BANK": {"price": 52100.0, "tick": 0.05, "sector": "INDEX"},
    "RELIANCE": {"price": 2980.0, "tick": 0.05, "sector": "Energy"},
    "TCS": {"price": 4150.0, "tick": 0.05, "sector": "IT"},
    "INFY": {"price": 1820.0, "tick": 0.05, "sector": "IT"},
    "HDFCBANK": {"price": 1740.0, "tick": 0.05, "sector": "Banking"},
    "ICICIBANK": {"price": 1260.0, "tick": 0.05, "sector": "Banking"},
    "SBIN": {"price": 820.0, "tick": 0.05, "sector": "Banking"},
    "LT": {"price": 3650.0, "tick": 0.05, "sector": "Infrastructure"},
    "BHARTIARTL": {"price": 1560.0, "tick": 0.05, "sector": "Telecom"},
}


class SimulationMarketDataProvider(MarketDataProvider):
    """
    Simulation provider for testing, offline evaluation, and paper trading without broker API keys.
    """

    @property
    def provider_name(self) -> str:
        return "SIMULATION"

    @property
    def default_status(self) -> DataStatus:
        return DataStatus.SIMULATED

    async def is_configured(self) -> bool:
        return True

    def _get_base_price(self, symbol: str, base_override: Optional[float] = None) -> float:
        if base_override is not None and base_override > 0:
            return float(base_override)
        clean_sym = symbol.upper()
        if clean_sym in INDIAN_EQUITY_BASELINES:
            return INDIAN_EQUITY_BASELINES[clean_sym]["price"]
        # Hash unknown symbol to deterministic reasonable price
        seed = sum(ord(c) for c in clean_sym) % 1000 + 500
        return float(seed)

    async def get_quote(self, symbol: str, exchange: str = "NSE", base_price: Optional[float] = None) -> MarketQuoteDTO:
        _, clean_sym = DataNormalizer.clean_symbol(symbol)
        base = self._get_base_price(clean_sym, base_override=base_price)
        
        # Add small deterministic variation based on time
        now = datetime.now(timezone.utc)
        minute_factor = (now.minute + now.second / 60.0) / 60.0
        pct_change = 0.005 * np.sin(minute_factor * 2 * np.pi)
        last = round(base * (1 + pct_change), 2)
        open_p = round(base * 0.998, 2)
        high_p = round(max(last, open_p) * 1.004, 2)
        low_p = round(min(last, open_p) * 0.996, 2)
        close_p = round(base * 0.997, 2)
        vol = int(50000 + 10000 * np.sin(minute_factor * np.pi))

        depth = {
            "bids": [{"price": round(last - 0.05, 2), "quantity": 1500}, {"price": round(last - 0.10, 2), "quantity": 3000}],
            "asks": [{"price": round(last + 0.05, 2), "quantity": 1200}, {"price": round(last + 0.10, 2), "quantity": 2800}],
        }

        return MarketQuoteDTO(
            symbol=clean_sym,
            exchange=exchange,
            last_price=last,
            open_price=open_p,
            high_price=high_p,
            low_price=low_p,
            close_price=close_p,
            volume=vol,
            change_pct=round(((last - close_p) / close_p) * 100.0, 2),
            data_status=self.default_status,
            provider=self.provider_name,
            quote_timestamp=now,
            market_depth=depth,
        )

    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: str = "15m",
        limit: int = 100,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        exchange: str = "NSE",
        base_price: Optional[float] = None,
    ) -> List[MarketCandleDTO]:
        _, clean_sym = DataNormalizer.clean_symbol(symbol)
        base = self._get_base_price(clean_sym, base_override=base_price)
        
        end = to_date or datetime.now(timezone.utc)
        candles: List[MarketCandleDTO] = []
        
        # Timeframe delta
        tf_minutes = 15
        if timeframe == "1m":
            tf_minutes = 1
        elif timeframe == "5m":
            tf_minutes = 5
        elif timeframe == "1h":
            tf_minutes = 60
        elif timeframe == "1d":
            tf_minutes = 1440

        # Generate realistic random walk
        np.random.seed(abs(hash(clean_sym)) % (2**32))
        volatility = 0.002
        steps = np.random.normal(loc=0.0001, scale=volatility, size=limit)
        price_path = base * np.cumprod(1 + steps)

        for i in range(limit):
            ts = end - timedelta(minutes=(limit - i) * tf_minutes)
            p_close = float(price_path[i])
            p_open = float(price_path[i - 1]) if i > 0 else base
            p_high = float(max(p_open, p_close) * (1 + abs(np.random.normal(0, 0.001))))
            p_low = float(min(p_open, p_close) * (1 - abs(np.random.normal(0, 0.001))))
            vol = int(np.random.randint(15000, 60000))

            candles.append(MarketCandleDTO(
                symbol=clean_sym,
                exchange=exchange,
                timeframe=timeframe,
                open=round(p_open, 2),
                high=round(p_high, 2),
                low=round(p_low, 2),
                close=round(p_close, 2),
                volume=vol,
                timestamp=ts,
            ))

        return candles

    async def get_indices(self) -> List[MarketIndexDTO]:
        now = datetime.now(timezone.utc)
        return [
            MarketIndexDTO(
                index_name="NIFTY 50",
                exchange="NSE",
                last_value=INDIAN_EQUITY_BASELINES["NIFTY 50"]["price"],
                change_pct=0.45,
                advances=32,
                declines=18,
                data_status=self.default_status,
                timestamp=now,
            ),
            MarketIndexDTO(
                index_name="NIFTY BANK",
                exchange="NSE",
                last_value=INDIAN_EQUITY_BASELINES["NIFTY BANK"]["price"],
                change_pct=0.62,
                advances=9,
                declines=3,
                data_status=self.default_status,
                timestamp=now,
            ),
        ]
