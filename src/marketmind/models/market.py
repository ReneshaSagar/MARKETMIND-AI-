"""
Market Data Models: Symbols, Quotes, Candles, Indices, Events, Indicators, Regimes
"""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, Boolean, Numeric, DateTime, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid, utc_now


class MarketSymbol(Base, TimestampMixin):
    __tablename__ = "market_symbols"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    symbol: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)  # e.g., RELIANCE
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", index=True, nullable=False)  # NSE, BSE
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    sector: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    industry: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_tradable: Mapped[bool] = mapped_column(Boolean, default=True)
    lot_size: Mapped[int] = mapped_column(default=1)
    tick_size: Mapped[float] = mapped_column(Numeric(10, 4), default=0.05)


class MarketQuote(Base, TimestampMixin):
    __tablename__ = "market_quotes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    symbol: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    last_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    open_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    high_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    low_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    close_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    volume: Mapped[int] = mapped_column(nullable=False)
    change_pct: Mapped[float] = mapped_column(Numeric(8, 4), default=0.0)
    data_status: Mapped[str] = mapped_column(String(30), default="LIVE")  # LIVE, DELAYED, SIMULATED
    quote_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)

    __table_args__ = (
        Index("ix_quotes_symbol_timestamp", "symbol", "quote_timestamp"),
    )


class MarketCandle(Base):
    __tablename__ = "market_candles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    symbol: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), index=True, nullable=False)  # 1m, 5m, 15m, 1h, 1d
    open: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    high: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    low: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    close: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    volume: Mapped[int] = mapped_column(nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)

    __table_args__ = (
        Index("ix_candles_symbol_tf_ts", "symbol", "timeframe", "timestamp", unique=True),
    )


class MarketIndex(Base, TimestampMixin):
    __tablename__ = "market_indices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    index_name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)  # NIFTY 50, NIFTY BANK
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    last_value: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    change_pct: Mapped[float] = mapped_column(Numeric(8, 4), default=0.0)
    advances: Mapped[int] = mapped_column(default=0)
    declines: Mapped[int] = mapped_column(default=0)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class MarketEvent(Base, TimestampMixin):
    __tablename__ = "market_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    event_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)  # EARNINGS, RBI_POLICY, DIVIDEND
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    symbol: Mapped[Optional[str]] = mapped_column(String(50), index=True, nullable=True)
    event_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    impact_level: Mapped[str] = mapped_column(String(20), default="MEDIUM")  # LOW, MEDIUM, HIGH, CRITICAL


class TechnicalIndicator(Base, TimestampMixin):
    __tablename__ = "technical_indicators"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    symbol: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    indicator_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class MarketRegime(Base, TimestampMixin):
    __tablename__ = "market_regimes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    symbol_or_index: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    regime_type: Mapped[str] = mapped_column(String(50), nullable=False)  # STRONG_BULLISH, WEAK_BULLISH, SIDEWAYS, etc.
    confidence: Mapped[float] = mapped_column(Numeric(5, 4), default=0.0)
    trend_strength: Mapped[float] = mapped_column(Numeric(6, 4), default=0.0)
    volatility_state: Mapped[str] = mapped_column(String(30), default="NORMAL")
    evidence: Mapped[dict] = mapped_column(JSON, nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
