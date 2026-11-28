"""
Trading Strategy and Backtest Models
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Numeric, DateTime, JSON, ForeignKey, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid


class TradingStrategy(Base, TimestampMixin):
    __tablename__ = "trading_strategies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    strategy_type: Mapped[str] = mapped_column(String(50), nullable=False)  # MOMENTUM, MEAN_REVERSION, BREAKOUT, TREND_FOLLOWING
    suitable_regimes: Mapped[list] = mapped_column(JSON, default=list)  # e.g. ["STRONG_BULLISH", "BREAKOUT_ENVIRONMENT"]
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    versions: Mapped[List["StrategyVersion"]] = relationship("StrategyVersion", back_populates="strategy", cascade="all, delete-orphan")
    backtests: Mapped[List["StrategyBacktest"]] = relationship("StrategyBacktest", back_populates="strategy", cascade="all, delete-orphan")


class StrategyVersion(Base, TimestampMixin):
    __tablename__ = "strategy_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    strategy_id: Mapped[str] = mapped_column(String(36), ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(20), nullable=False)
    parameter_overrides: Mapped[dict] = mapped_column(JSON, default=dict)
    change_notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    strategy: Mapped["TradingStrategy"] = relationship("TradingStrategy", back_populates="versions")


class StrategyBacktest(Base, TimestampMixin):
    __tablename__ = "strategy_backtests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    strategy_id: Mapped[str] = mapped_column(String(36), ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    initial_capital: Mapped[float] = mapped_column(Numeric(14, 2), default=100000.0)
    
    # Performance Metrics
    total_return_pct: Mapped[float] = mapped_column(Numeric(8, 4), default=0.0)
    cagr: Mapped[float] = mapped_column(Numeric(8, 4), default=0.0)
    win_rate: Mapped[float] = mapped_column(Numeric(6, 4), default=0.0)
    profit_factor: Mapped[float] = mapped_column(Numeric(6, 3), default=0.0)
    max_drawdown_pct: Mapped[float] = mapped_column(Numeric(6, 4), default=0.0)
    sharpe_ratio: Mapped[float] = mapped_column(Numeric(6, 3), default=0.0)
    sortino_ratio: Mapped[float] = mapped_column(Numeric(6, 3), default=0.0)
    total_trades: Mapped[int] = mapped_column(default=0)
    winning_trades: Mapped[int] = mapped_column(default=0)
    losing_trades: Mapped[int] = mapped_column(default=0)
    metrics_json: Mapped[dict] = mapped_column(JSON, default=dict)
    equity_curve: Mapped[list] = mapped_column(JSON, default=list)

    strategy: Mapped["TradingStrategy"] = relationship("TradingStrategy", back_populates="backtests")
