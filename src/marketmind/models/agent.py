"""
Agent Models: AgentRun, AgentDecision, AgentEvidence, AgentMemory
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Numeric, DateTime, JSON, ForeignKey, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid, utc_now


class AgentRun(Base, TimestampMixin):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_type: Mapped[str] = mapped_column(String(50), default="ANALYSIS")  # ANALYSIS, SCENARIO_EVAL, PROACTIVE_SCAN
    symbol: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="COMPLETED")  # RUNNING, COMPLETED, FAILED
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    tools_invoked: Mapped[list] = mapped_column(JSON, default=list)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    execution_time_ms: Mapped[float] = mapped_column(default=0.0)

    decisions: Mapped[List["AgentDecision"]] = relationship("AgentDecision", back_populates="run", cascade="all, delete-orphan")


class AgentDecision(Base, TimestampMixin):
    __tablename__ = "agent_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    decision: Mapped[str] = mapped_column(String(50), nullable=False)  # BUY_CANDIDATE, SELL_CANDIDATE, HOLD, WAIT, NO_TRADE, HUMAN_REVIEW_REQUIRED
    market_regime: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), default="15m")
    
    # Levels
    entry_low: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    entry_high: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    stop_loss: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    targets: Mapped[list] = mapped_column(JSON, default=list)
    risk_reward: Mapped[Optional[float]] = mapped_column(Numeric(6, 2), nullable=True)
    confidence: Mapped[float] = mapped_column(Numeric(5, 4), default=0.5)
    
    # Evidence & Audit
    bullish_evidence: Mapped[list] = mapped_column(JSON, default=list)
    bearish_evidence: Mapped[list] = mapped_column(JSON, default=list)
    neutral_evidence: Mapped[list] = mapped_column(JSON, default=list)
    news_context: Mapped[list] = mapped_column(JSON, default=list)
    rag_sources: Mapped[list] = mapped_column(JSON, default=list)
    invalidation_conditions: Mapped[list] = mapped_column(JSON, default=list)
    
    data_quality: Mapped[str] = mapped_column(String(30), default="VERIFIED")
    human_approval_required: Mapped[bool] = mapped_column(Boolean, default=True)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[list] = mapped_column(JSON, default=list)

    run: Mapped["AgentRun"] = relationship("AgentRun", back_populates="decisions")
    evidence: Mapped[List["AgentEvidence"]] = relationship("AgentEvidence", back_populates="decision", cascade="all, delete-orphan")


class AgentEvidence(Base, TimestampMixin):
    __tablename__ = "agent_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    decision_id: Mapped[str] = mapped_column(String(36), ForeignKey("agent_decisions.id", ondelete="CASCADE"), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)  # TECHNICAL, NEWS, FUNDAMENTAL, RAG, REGIME
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    weight: Mapped[float] = mapped_column(Numeric(5, 4), default=1.0)
    polarity: Mapped[str] = mapped_column(String(20), default="NEUTRAL")  # BULLISH, BEARISH, NEUTRAL

    decision: Mapped["AgentDecision"] = relationship("AgentDecision", back_populates="evidence")


class AgentMemory(Base, TimestampMixin):
    __tablename__ = "agent_memory"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    memory_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)  # KNOWLEDGE, MARKET, DECISION, PORTFOLIO, STRATEGY, SESSION
    key: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    value: Mapped[dict] = mapped_column(JSON, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
