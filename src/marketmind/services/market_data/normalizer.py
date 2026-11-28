"""
Data Normalization, Timezone Handling, Stale Data Detection, and Symbol Mapping
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple
import pytz
from marketmind.core.exceptions import DataQualityException

IST = pytz.timezone("Asia/Kolkata")


class DataNormalizer:
    """Normalizes symbols and validates market data provenance and freshness."""

    SYMBOL_MAP = {
        "RELIANCE": "NSE:RELIANCE-EQ",
        "TCS": "NSE:TCS-EQ",
        "INFY": "NSE:INFY-EQ",
        "HDFCBANK": "NSE:HDFCBANK-EQ",
        "ICICIBANK": "NSE:ICICIBANK-EQ",
        "SBIN": "NSE:SBIN-EQ",
        "NIFTY": "NSE:NIFTY 50",
        "BANKNIFTY": "NSE:NIFTY BANK",
    }

    @classmethod
    def clean_symbol(cls, symbol: str) -> Tuple[str, str]:
        """Normalize raw symbols like 'NSE:RELIANCE' or 'RELIANCE-EQ' into (exchange, clean_symbol)."""
        symbol = symbol.strip().upper()
        exchange = "NSE"
        if ":" in symbol:
            parts = symbol.split(":")
            exchange = parts[0]
            symbol = parts[1]
        if symbol.endswith("-EQ"):
            symbol = symbol.replace("-EQ", "")
        return exchange, symbol

    @classmethod
    def to_ist(cls, dt: datetime) -> datetime:
        """Convert any timezone-aware datetime to Indian Standard Time (IST)."""
        if dt.tzinfo is None:
            return IST.localize(dt)
        return dt.astimezone(IST)

    @classmethod
    def validate_freshness(cls, quote_time: datetime, max_delay_seconds: int = 300) -> bool:
        """Check if quote is stale (older than max_delay_seconds during market hours)."""
        now = datetime.now(timezone.utc)
        if quote_time.tzinfo is None:
            quote_time = quote_time.replace(tzinfo=timezone.utc)
        diff = (now - quote_time).total_seconds()
        return diff <= max_delay_seconds
