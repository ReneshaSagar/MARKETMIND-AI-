"""
Exchange Market Feed Service (Architecture Section 3.3)
Normalizes symbols, exchanges, timestamps, currencies, and intervals;
validates freshness and completeness; never labels simulated or delayed data as live.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List
from marketmind.schemas.contracts import DataQualityStatus
from marketmind.services.market_data import DataNormalizer, DataStatus, market_data_registry


class ExchangeFeedService:
    """Authorized exchange & market data normalization and quality verification."""

    CURRENCY_BY_EXCHANGE = {
        "NSE": "INR",
        "BSE": "INR",
        "NASDAQ": "USD",
        "NYSE": "USD",
    }

    async def fetch_verified_market_bundle(
        self,
        symbol: str,
        exchange: str = "NSE",
        timeframe: str = "15m",
        limit: int = 120,
    ) -> Dict[str, Any]:
        norm_exchange, clean_symbol = DataNormalizer.clean_symbol(f"{exchange}:{symbol}" if ":" not in symbol else symbol)
        quote = await market_data_registry.get_quote(clean_symbol, norm_exchange)
        resolved_exchange = (quote.exchange or norm_exchange).upper()
        candles = await market_data_registry.get_historical_candles(
            clean_symbol, timeframe=timeframe, limit=limit, exchange=resolved_exchange
        )
        indices = await market_data_registry.get_indices()

        is_fresh = DataNormalizer.validate_freshness(quote.quote_timestamp, max_delay_seconds=300)
        missing_candles = max(0, 50 - len(candles))

        # Determine strict data quality status without ever misrepresenting SIMULATED/DELAYED as LIVE
        warnings: List[str] = []
        if quote.data_status == DataStatus.UNAVAILABLE or len(candles) == 0:
            quality = DataQualityStatus.UNAVAILABLE
            warnings.append("Market feed unavailable or returned zero candles.")
        elif not is_fresh or quote.data_status == DataStatus.DELAYED:
            quality = DataQualityStatus.STALE
            warnings.append(f"Market observation is delayed or stale (status={quote.data_status.value}).")
        elif len(candles) < 50:
            quality = DataQualityStatus.PARTIAL
            warnings.append(f"Only {len(candles)} candles available (<50 needed for full indicator convergence).")
        elif quote.data_status == DataStatus.SIMULATED:
            quality = DataQualityStatus.PARTIAL
            warnings.append("Market feed is operating in SIMULATED mode (not live exchange data).")
        else:
            quality = DataQualityStatus.VERIFIED

        return {
            "symbol": clean_symbol,
            "exchange": resolved_exchange,
            "currency": self.CURRENCY_BY_EXCHANGE.get(resolved_exchange, "INR"),
            "timeframe": timeframe,
            "quote": quote,
            "candles": candles,
            "indices": indices,
            "data_status": quote.data_status.value,
            "data_quality": quality,
            "is_fresh": is_fresh,
            "missing_bar_deficit": missing_candles,
            "warnings": warnings,
            "retrieved_at": datetime.now(timezone.utc),
        }


exchange_feed_service = ExchangeFeedService()
