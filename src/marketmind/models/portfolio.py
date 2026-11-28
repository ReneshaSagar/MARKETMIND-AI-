"""
Portfolio, Position, Proposal, Approval, Order, and Execution Models
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Numeric, DateTime, JSON, ForeignKey, Text, Boolean, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid, utc_now


class Portfolio(Base, TimestampMixin):
    __tablename__ = "portfolios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), default="Primary Portfolio")
    cash_balance: Mapped[float] = mapped_column(Numeric(14, 2), default=1000000.0)  # INR 10 Lakhs
    invested_capital: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    realized_pnl: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    unrealized_pnl: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    peak_equity: Mapped[float] = mapped_column(Numeric(14, 2), default=1000000.0)
    max_drawdown_pct: Mapped[float] = mapped_column(Numeric(6, 4), default=0.0)
    is_paper_trading: Mapped[bool] = mapped_column(Boolean, default=True)

    holdings: Mapped[List["PortfolioHolding"]] = relationship("PortfolioHolding", back_populates="portfolio", cascade="all, delete-orphan")
    proposals: Mapped[List["TradeProposal"]] = relationship("TradeProposal", back_populates="portfolio", cascade="all, delete-orphan")
    orders: Mapped[List["Order"]] = relationship("Order", back_populates="portfolio", cascade="all, delete-orphan")


class PortfolioHolding(Base, TimestampMixin):
    __tablename__ = "portfolio_holdings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    portfolio_id: Mapped[str] = mapped_column(String(36), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    average_entry_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    current_market_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    unrealized_pnl: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    unrealized_pnl_pct: Mapped[float] = mapped_column(Numeric(8, 4), default=0.0)
    stop_loss_price: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    target_price: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    sector: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    entry_thesis: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    portfolio: Mapped["Portfolio"] = relationship("Portfolio", back_populates="holdings")


class TradeProposal(Base, TimestampMixin):
    __tablename__ = "trade_proposals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    portfolio_id: Mapped[str] = mapped_column(String(36), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False)
    decision_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(10), nullable=False)  # BUY, SELL
    order_type: Mapped[str] = mapped_column(String(20), default="LIMIT")  # LIMIT, MARKET, STOP_LOSS
    proposed_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    proposed_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    stop_loss: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    targets: Mapped[list] = mapped_column(JSON, default=list)
    risk_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    risk_reward_ratio: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="PENDING_APPROVAL")  # PENDING_APPROVAL, APPROVED, REJECTED, EXPIRED, CANCELLED
    trade_thesis: Mapped[str] = mapped_column(Text, nullable=False)
    invalidation_conditions: Mapped[list] = mapped_column(JSON, default=list)

    portfolio: Mapped["Portfolio"] = relationship("Portfolio", back_populates="proposals")
    approval: Mapped[Optional["TradeApproval"]] = relationship("TradeApproval", back_populates="proposal", uselist=False, cascade="all, delete-orphan")


class TradeApproval(Base, TimestampMixin):
    __tablename__ = "trade_approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    proposal_id: Mapped[str] = mapped_column(String(36), ForeignKey("trade_proposals.id", ondelete="CASCADE"), nullable=False)
    approved_by_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    snapshot_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    is_used: Mapped[bool] = mapped_column(Boolean, default=False)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    user_comment: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    proposal: Mapped["TradeProposal"] = relationship("TradeProposal", back_populates="approval")


class Order(Base, TimestampMixin):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    portfolio_id: Mapped[str] = mapped_column(String(36), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False)
    proposal_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    broker_order_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(10), nullable=False)  # BUY, SELL
    order_type: Mapped[str] = mapped_column(String(20), default="LIMIT")
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    filled_quantity: Mapped[int] = mapped_column(Integer, default=0)
    price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    average_fill_price: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="SUBMITTED")  # SUBMITTED, OPEN, FILLED, REJECTED, CANCELLED
    trading_mode: Mapped[str] = mapped_column(String(30), default="PAPER_TRADING")  # OBSERVATION, PAPER_TRADING, HUMAN_APPROVED_LIVE_TRADING
    broker_name: Mapped[str] = mapped_column(String(50), default="PAPER")
    rejection_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    portfolio: Mapped["Portfolio"] = relationship("Portfolio", back_populates="orders")
    events: Mapped[List["OrderEvent"]] = relationship("OrderEvent", back_populates="order", cascade="all, delete-orphan")
    executions: Mapped[List["Execution"]] = relationship("Execution", back_populates="order", cascade="all, delete-orphan")


class OrderEvent(Base, TimestampMixin):
    __tablename__ = "order_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    order_id: Mapped[str] = mapped_column(String(36), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)  # SUBMITTED, ACKNOWLEDGED, PARTIAL_FILL, FILLED, CANCELLED, REJECTED
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    order: Mapped["Order"] = relationship("Order", back_populates="events")


class Execution(Base, TimestampMixin):
    __tablename__ = "executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    order_id: Mapped[str] = mapped_column(String(36), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    trade_id: Mapped[str] = mapped_column(String(100), default=generate_uuid)
    executed_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    execution_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    brokerage_fee: Mapped[float] = mapped_column(Numeric(10, 2), default=20.0)  # INR 20 flat brokerage
    stt_fee: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0)  # Securities Transaction Tax
    exchange_charges: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    order: Mapped["Order"] = relationship("Order", back_populates="executions")
