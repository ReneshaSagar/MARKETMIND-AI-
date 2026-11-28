"""
Risk Management, Alerts, and Notification Models
"""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, Numeric, DateTime, JSON, ForeignKey, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid, utc_now


class RiskLimit(Base, TimestampMixin):
    __tablename__ = "risk_limits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    portfolio_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)  # Global or per portfolio
    max_capital_allocation: Mapped[float] = mapped_column(Numeric(14, 2), default=1000000.0)
    max_risk_per_trade_pct: Mapped[float] = mapped_column(Numeric(6, 4), default=1.0)
    max_daily_loss_pct: Mapped[float] = mapped_column(Numeric(6, 4), default=3.0)
    max_portfolio_drawdown_pct: Mapped[float] = mapped_column(Numeric(6, 4), default=10.0)
    max_open_positions: Mapped[int] = mapped_column(default=5)
    max_sector_exposure_pct: Mapped[float] = mapped_column(Numeric(6, 4), default=25.0)
    min_risk_reward_ratio: Mapped[float] = mapped_column(Numeric(6, 2), default=1.5)
    kill_switch_active: Mapped[bool] = mapped_column(Boolean, default=False)


class RiskEvent(Base, TimestampMixin):
    __tablename__ = "risk_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)  # DRAWDOWN_BREACH, DAILY_LOSS_BREACH, CONSECUTIVE_LOSSES, SLIPPAGE_ANOMALY
    severity: Mapped[str] = mapped_column(String(20), default="HIGH")  # WARNING, HIGH, CRITICAL
    description: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    action_taken: Mapped[str] = mapped_column(String(100), default="TRADING_HALTED")


class Alert(Base, TimestampMixin):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    symbol: Mapped[Optional[str]] = mapped_column(String(50), index=True, nullable=True)
    alert_type: Mapped[str] = mapped_column(String(50), nullable=False)  # PRICE_BREAKOUT, HYPOTHESIS_COMPLETED, THESIS_INVALIDATED, STAGED_TRADE_PENDING, etc.
    severity: Mapped[str] = mapped_column(String(20), default="MEDIUM")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    dedup_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    is_dismissed: Mapped[bool] = mapped_column(Boolean, default=False)
    memo_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    synthesis_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    trigger_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    channel: Mapped[str] = mapped_column(String(50), default="WEBSOCKET")  # WEBSOCKET, TELEGRAM, EMAIL
    destination: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="SENT")  # PENDING, SENT, FAILED
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
