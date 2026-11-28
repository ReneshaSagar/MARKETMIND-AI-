"""
Architecture Subsystem Persistence Models
Implements persisted records for SEC EDGAR filings, Social Signals, Agent Evidence,
Hypothesis Testing, Deterministic Simulations, Devil's Advocate & Risk Panel,
Knowledge Synthesis, Live Trades Staging, and Final Decision Memos.
"""

from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid, utc_now


class SecFiling(Base, TimestampMixin):
    __tablename__ = "sec_filings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    cik: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    symbol: Mapped[Optional[str]] = mapped_column(String(50), index=True, nullable=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    filing_type: Mapped[str] = mapped_column(String(30), index=True, nullable=False)  # 10-K, 10-Q, 8-K, 4, 13D, 10-K/A
    accession_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    filing_version: Mapped[str] = mapped_column(String(20), default="original")
    is_amendment: Mapped[bool] = mapped_column(Boolean, default=False)
    amendment_of_accession: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    filing_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    structured_facts: Mapped[dict] = mapped_column(JSON, default=dict)
    unstructured_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    material_events: Mapped[list] = mapped_column(JSON, default=list)
    risk_disclosures: Mapped[list] = mapped_column(JSON, default=list)
    data_quality: Mapped[str] = mapped_column(String(30), default="verified")


class SocialSignal(Base, TimestampMixin):
    __tablename__ = "social_signals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    platform: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    external_post_id: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    author: Mapped[str] = mapped_column(String(100), default="public_user")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    symbols: Mapped[list] = mapped_column(JSON, default=list)
    signal_category: Mapped[str] = mapped_column(String(50), default="unverified_claim")  # commentary, opinion, unverified_claim
    trust_level: Mapped[str] = mapped_column(String(30), default="untrusted_signal")


class EvidenceRecord(Base, TimestampMixin):
    __tablename__ = "evidence_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    schema_version: Mapped[str] = mapped_column(String(16), default="1.0", nullable=False)
    run_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    producer: Mapped[str] = mapped_column(String(50), index=True, nullable=False)  # news_agent, quants_tech_agent, simulation_engine, devil_advocate_risk, rag_knowledge
    evidence_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)  # news, filing, market_observation, calculation, simulation, risk_assessment
    evidential_status: Mapped[str] = mapped_column(String(50), default="verified_observation", nullable=False)
    instrument: Mapped[Optional[str]] = mapped_column(String(50), index=True, nullable=True)
    timeframe: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)
    source_name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    facts: Mapped[list] = mapped_column(JSON, default=list)
    claims: Mapped[list] = mapped_column(JSON, default=list)
    limitations: Mapped[list] = mapped_column(JSON, default=list)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    data_quality: Mapped[str] = mapped_column(String(30), default="verified", nullable=False)  # verified, partial, stale, unavailable


class HypothesisRecordModel(Base, TimestampMixin):
    __tablename__ = "hypothesis_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    schema_version: Mapped[str] = mapped_column(String(16), default="1.0", nullable=False)
    run_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    parent_hypothesis_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    iteration: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    instrument: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(20), default="15m", nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    motivating_evidence: Mapped[list] = mapped_column(JSON, default=list)
    supporting_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    supporting_conditions: Mapped[list] = mapped_column(JSON, default=list)
    invalidation_conditions: Mapped[list] = mapped_column(JSON, default=list)
    test_specification: Mapped[dict] = mapped_column(JSON, default=dict)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    limitations: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="proposed", index=True, nullable=False)  # proposed, testing, supported, weakened, inconclusive, rejected
    evaluation_summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class SimulationRun(Base, TimestampMixin):
    __tablename__ = "simulation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    hypothesis_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    run_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    instrument: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(20), nullable=False)
    dataset_descriptor: Mapped[str] = mapped_column(String(255), nullable=False)
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    strategy_version: Mapped[str] = mapped_column(String(50), default="sim-v1.0", nullable=False)
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    cost_slippage_assumptions: Mapped[dict] = mapped_column(JSON, default=dict)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    benchmark_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    walk_forward_results: Mapped[dict] = mapped_column(JSON, default=dict)
    sensitivity_results: Mapped[dict] = mapped_column(JSON, default=dict)


class RiskPanelReview(Base, TimestampMixin):
    __tablename__ = "risk_panel_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    instrument: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(20), default="15m", nullable=False)
    main_thesis: Mapped[str] = mapped_column(Text, nullable=False)
    strongest_counter_thesis: Mapped[str] = mapped_column(Text, nullable=False)
    risk_analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    critical_challenges: Mapped[list] = mapped_column(JSON, default=list)
    opposing_viewpoints: Mapped[list] = mapped_column(JSON, default=list)
    supporting_evidence: Mapped[list] = mapped_column(JSON, default=list)
    contradicting_evidence: Mapped[list] = mapped_column(JSON, default=list)
    key_risks: Mapped[list] = mapped_column(JSON, default=list)
    invalidation_conditions: Mapped[list] = mapped_column(JSON, default=list)
    unresolved_questions: Mapped[list] = mapped_column(JSON, default=list)
    risk_status: Mapped[str] = mapped_column(String(30), default="QUALIFIED", nullable=False)  # APPROVED, QUALIFIED, DEFERRED, REJECTED_BY_RISK
    human_review_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SynthesisRecordModel(Base, TimestampMixin):
    __tablename__ = "synthesis_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    schema_version: Mapped[str] = mapped_column(String(16), default="1.0", nullable=False)
    run_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    instrument: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(20), default="15m", nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False)
    current_situation: Mapped[dict] = mapped_column(JSON, default=dict)
    news_and_filings: Mapped[list] = mapped_column(JSON, default=list)
    quantitative_analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    hypotheses_and_simulations: Mapped[list] = mapped_column(JSON, default=list)
    bullish_case: Mapped[dict] = mapped_column(JSON, default=dict)
    bearish_case: Mapped[dict] = mapped_column(JSON, default=dict)
    neutral_case: Mapped[dict] = mapped_column(JSON, default=dict)
    risk_panel: Mapped[dict] = mapped_column(JSON, default=dict)
    opposing_viewpoints: Mapped[list] = mapped_column(JSON, default=list)
    insights: Mapped[list] = mapped_column(JSON, default=list)
    evidential_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    possible_actions: Mapped[list] = mapped_column(JSON, default=list)
    reassessment_conditions: Mapped[list] = mapped_column(JSON, default=list)
    invalidation_conditions: Mapped[list] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    data_quality_warnings: Mapped[list] = mapped_column(JSON, default=list)
    data_quality: Mapped[str] = mapped_column(String(30), default="verified", nullable=False)
    human_review_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class StagedTrade(Base, TimestampMixin):
    __tablename__ = "staged_trades"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    synthesis_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    portfolio_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    proposal_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    instrument: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)  # BUY, SELL
    order_type: Mapped[str] = mapped_column(String(20), default="LIMIT", nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    proposed_price: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    entry_zone_low: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    entry_zone_high: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    stop_loss: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    targets: Mapped[list] = mapped_column(JSON, default=list)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    risk_checks: Mapped[dict] = mapped_column(JSON, default=dict)
    data_freshness: Mapped[str] = mapped_column(String(30), default="verified", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(30), default="STAGED_AWAITING_APPROVAL", index=True, nullable=False)
    approved_snapshot: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class DecisionMemo(Base, TimestampMixin):
    __tablename__ = "decision_memos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    trace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    run_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    synthesis_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    staged_trade_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    previous_memo_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    instrument: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False)
    timeframe: Mapped[str] = mapped_column(String(20), default="15m", nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)  # BUY_CANDIDATE, SELL_CANDIDATE, HOLD, WAIT, NO_TRADE, REJECTED_BY_RISK, HUMAN_REVIEW_REQUIRED
    market_situation_summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_considered: Mapped[list] = mapped_column(JSON, default=list)
    hypothesis_and_simulation: Mapped[list] = mapped_column(JSON, default=list)
    risk_panel_challenge: Mapped[dict] = mapped_column(JSON, default=dict)
    opposing_viewpoints: Mapped[list] = mapped_column(JSON, default=list)
    proposed_action: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    entry_zone: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    stop_loss: Mapped[Optional[float]] = mapped_column(Numeric(14, 4), nullable=True)
    targets: Mapped[list] = mapped_column(JSON, default=list)
    invalidation_conditions: Mapped[list] = mapped_column(JSON, default=list)
    limitations: Mapped[list] = mapped_column(JSON, default=list)
    changes_since_previous_memo: Mapped[list] = mapped_column(JSON, default=list)
    human_approval_status: Mapped[str] = mapped_column(String(40), default="HUMAN_APPROVAL_REQUIRED", nullable=False)
    markdown_memo: Mapped[str] = mapped_column(Text, nullable=False)
